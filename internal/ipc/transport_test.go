// Package ipc — тесты транспорта JSON-RPC поверх stdio.
package ipc

import (
	"context"
	"encoding/json"
	"testing"
	"time"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// TestTransportSendReceive проверяет полный цикл Request/Response
// через Python3 скрипт, который эхо-ответом подтверждает JSON-RPC протокол.
func TestTransportSendReceive(t *testing.T) {
	t.Parallel()

	// Python скрипт, который читает JSON-RPC запрос из stdin
	// и отвечает тем же ID с "pong" результатом для метода "ping".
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
        "result": "pong" if req.get("method") == "ping" else "ok"
    }
    sys.stdout.write(json.dumps(resp) + "\n")
    sys.stdout.flush()
`
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	transport, err := NewTransport(ctx, "python3", nil, "-c", script)
	require.NoError(t, err, "NewTransport должен успешно запустить процесс")
	defer transport.Close()

	resp, err := transport.Send(ctx, &Request{
		JSONRPC: JSONRPCVersion,
		Method:  "ping",
		ID:      1,
	})
	require.NoError(t, err, "Send не должен вернуть ошибку")
	require.NotNil(t, resp, "Response не должен быть nil")
	assert.Equal(t, JSONRPCVersion, resp.JSONRPC, "jsonrpc версия должна совпадать")
	assert.Equal(t, int64(1), resp.ID, "ID должен совпадать с запросом")

	var result string
	err = json.Unmarshal(resp.Result, &result)
	require.NoError(t, err, "Результат должен десериализоваться в строку")
	assert.Equal(t, "pong", result, "Результат ping должен быть 'pong'")
}

// TestTransportSendReceiveMultiple проверяет множественные последовательные
// запросы через один транспорт.
func TestTransportSendReceiveMultiple(t *testing.T) {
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
        "result": "echo-%d" % req["id"]
    }
    sys.stdout.write(json.dumps(resp) + "\n")
    sys.stdout.flush()
`
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	transport, err := NewTransport(ctx, "python3", nil, "-c", script)
	require.NoError(t, err)
	defer transport.Close()

	for i := int64(1); i <= 3; i++ {
		resp, err := transport.Send(ctx, &Request{
			JSONRPC: JSONRPCVersion,
			Method:  "echo",
			ID:      i,
		})
		require.NoError(t, err, "Send #%d не должен вернуть ошибку", i)

		var result string
		err = json.Unmarshal(resp.Result, &result)
		require.NoError(t, err)
		assert.Equal(t, "echo-"+string(rune('0'+i)), result, "ID должен совпадать")
		assert.Equal(t, i, resp.ID, "ID ответа должен совпадать с запросом")
	}
}

// TestTransportContextCancel проверяет, что отмена контекста
// прерывает ожидание ответа.
func TestTransportContextCancel(t *testing.T) {
	t.Parallel()

	// Скрипт, который НЕ отвечает (висит), чтобы проверить cancel.
	script := `
import time
time.sleep(60)  # никогда не ответит, если тест отработает корректно
`
	ctx, cancel := context.WithTimeout(context.Background(), 100*time.Millisecond)
	defer cancel()

	transport, err := NewTransport(ctx, "python3", nil, "-c", script)
	require.NoError(t, err)
	defer transport.Close()

	_, err = transport.Send(ctx, &Request{
		JSONRPC: JSONRPCVersion,
		Method:  "ping",
		ID:      1,
	})
	assert.Error(t, err, "Send должен вернуть ошибку при отменённом контексте")
	assert.ErrorIs(t, err, context.DeadlineExceeded, "Ошибка должна быть DeadlineExceeded")
}

// TestTransportClosed проверяет, что отправка через закрытый транспорт
// возвращает ошибку.
func TestTransportClosed(t *testing.T) {
	t.Parallel()

	// Скрипт с циклом обработки запросов — завершится при закрытии stdin.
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

	transport, err := NewTransport(ctx, "python3", nil, "-c", script)
	require.NoError(t, err)

	// Закрываем транспорт — Python цикл завершится при закрытии stdin.
	err = transport.Close()
	require.NoError(t, err, "Close не должен вернуть ошибку")

	// Пытаемся отправить запрос.
	_, err = transport.Send(ctx, &Request{
		JSONRPC: JSONRPCVersion,
		Method:  "ping",
		ID:      1,
	})
	assert.Error(t, err, "Send через закрытый транспорт должен вернуть ошибку")
}
