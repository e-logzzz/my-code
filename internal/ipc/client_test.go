// Package ipc — тесты IPC клиента с mock-транспортом.
package ipc

import (
	"context"
	"testing"
	"time"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// TestClientCall проверяет успешный Call через IPC клиент.
// Использует Python3 скрипт как mock-сервер.
func TestClientCall(t *testing.T) {
	t.Parallel()

	script := `
import sys, json
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    resp = {
        "jsonrpc": "2.0",
        "id": req["id"],
        "result": {"version": "1.0.0", "methods": ["ping"], "python_version": "3.12.0"}
    }
    sys.stdout.write(json.dumps(resp) + "\n")
    sys.stdout.flush()
`
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	client, transport := newTestClient(ctx, t, script)
	defer transport.Close()
	defer client.Close()

	type sidecarInfo struct {
		Version       string   `json:"version"`
		Methods       []string `json:"methods"`
		PythonVersion string   `json:"python_version"`
	}

	var result sidecarInfo
	err := client.Call(ctx, "sidecar.info", nil, &result)
	require.NoError(t, err, "Call не должен вернуть ошибку")
	assert.Equal(t, "1.0.0", result.Version)
	assert.Equal(t, "3.12.0", result.PythonVersion)
	assert.Contains(t, result.Methods, "ping")
}

// TestClientCallError проверяет, что RPC-ошибка корректно возвращается.
func TestClientCallError(t *testing.T) {
	t.Parallel()

	script := `
import sys, json
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    resp = {
        "jsonrpc": "2.0",
        "id": req["id"],
        "error": {"code": -32601, "message": "Method not found"}
    }
    sys.stdout.write(json.dumps(resp) + "\n")
    sys.stdout.flush()
`
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	client, transport := newTestClient(ctx, t, script)
	defer transport.Close()
	defer client.Close()

	var result string
	err := client.Call(ctx, "non_existent_method", nil, &result)
	require.Error(t, err, "Должна вернуться ошибка")
	assert.Contains(t, err.Error(), "Method not found", "Ошибка должна содержать сообщение от RPC")
	assert.Contains(t, err.Error(), "-32601", "Ошибка должна содержать код ошибки")
}

// TestClientPing проверяет корректную работу Ping.
func TestClientPing(t *testing.T) {
	t.Parallel()

	script := `
import sys, json
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    resp = {
        "jsonrpc": "2.0",
        "id": req["id"],
        "result": "pong"
    }
    sys.stdout.write(json.dumps(resp) + "\n")
    sys.stdout.flush()
`
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	client, transport := newTestClient(ctx, t, script)
	defer transport.Close()
	defer client.Close()

	result, err := client.Ping(ctx)
	require.NoError(t, err, "Ping не должен вернуть ошибку")
	assert.Equal(t, "pong", result, "Ping должен вернуть 'pong'")
}

// TestClientCallNilResult проверяет, что Call с nil result не паникует.
func TestClientCallNilResult(t *testing.T) {
	t.Parallel()

	script := `
import sys, json
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    resp = {
        "jsonrpc": "2.0",
        "id": req["id"],
        "result": "ok"
    }
    sys.stdout.write(json.dumps(resp) + "\n")
    sys.stdout.flush()
`
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	client, transport := newTestClient(ctx, t, script)
	defer transport.Close()
	defer client.Close()

	// void-метод — result не ожидается.
	err := client.Call(ctx, "file_diff.clear", nil, nil)
	require.NoError(t, err, "Call с nil result не должен вернуть ошибку")
}

// TestClientCallNullResult проверяет обработку null результата.
func TestClientCallNullResult(t *testing.T) {
	t.Parallel()

	script := `
import sys, json
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    resp = {
        "jsonrpc": "2.0",
        "id": req["id"],
        "result": None  # json.dumps(None) -> "null"
    }
    sys.stdout.write(json.dumps(resp) + "\n")
    sys.stdout.flush()
`
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	client, transport := newTestClient(ctx, t, script)
	defer transport.Close()
	defer client.Close()

	var result *string
	err := client.Call(ctx, "ollama.find_binary", nil, &result)
	require.NoError(t, err, "null результат не должен вызывать ошибку")
	assert.Nil(t, result, "result должен быть nil при null в ответе")
}

// TestClientClose проверяет, что Close не паникует при нормальном закрытии.
func TestClientClose(t *testing.T) {
	t.Parallel()

	script := `
import sys, json
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    resp = {"jsonrpc": "2.0", "id": req["id"], "result": "ok"}
    sys.stdout.write(json.dumps(resp) + "\n")
    sys.stdout.flush()
`
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	client, transport := newTestClient(ctx, t, script)
	// Закрываем клиент — транспорт тоже закроется.
	err := client.Close()
	require.NoError(t, err, "Первый Close не должен вернуть ошибку")

	// Второй Close: процесс уже завершён, но не должно быть паники.
	err = client.Close()
	t.Logf("Повторный Close вернул: %v", err)
	_ = transport
}

// TestClientWithParams проверяет передачу параметров в запросе.
func TestClientWithParams(t *testing.T) {
	t.Parallel()

	script := `
import sys, json
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    # Проверяем, что params пришли корректно
    expected_params = {"file_path": "test.py"}
    if req.get("params") == expected_params:
        result = {"raw": {"name": "test"}}
    else:
        result = {"error": "unexpected params: %s" % req.get("params")}
    resp = {
        "jsonrpc": "2.0",
        "id": req["id"],
        "result": result
    }
    sys.stdout.write(json.dumps(resp) + "\n")
    sys.stdout.flush()
`
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	client, transport := newTestClient(ctx, t, script)
	defer transport.Close()
	defer client.Close()

	type astResult struct {
		Raw map[string]interface{} `json:"raw"`
	}
	var result astResult
	err := client.Call(ctx, "ast.analyze", map[string]any{"file_path": "test.py"}, &result)
	require.NoError(t, err, "Call с params не должен вернуть ошибку")
	assert.NotNil(t, result.Raw, "Raw не должен быть nil")
	assert.Equal(t, "test", result.Raw["name"])
}

// Вспомогательная функция: создаёт Client с hand-crafted транспортом.
// Использует Python3 процесс как mock.
func newTestClient(ctx context.Context, t *testing.T, pythonScript string) (*Client, *Transport) {
	t.Helper()
	transport, err := NewTransport(ctx, "python3", nil, "-c", pythonScript)
	require.NoError(t, err, "NewTransport должен успешно создать транспорт")

	return &Client{transport: transport}, transport
}
