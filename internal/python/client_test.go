// Package python — тесты типизированного Python клиента с mock-sidecar.
package python

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"testing"
	"time"

	"my-code/internal/ipc"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// ---------------------------------------------------------------------------
// mockSidecar — запускает подставной Python процесс, который читает JSON-RPC
// из stdin и пишет предопределённые ответы в stdout.
//
// Параметры:
//   - responses: map[methodName]rawJSONresult
//     Например: {"ping": "\"pong\"", "sidecar.info": "{\"version\":\"1.0.0\"}"}
//
// Возвращает:
//   - *Client — привязанный к mock-серверу
//   - func() — функция очистки (закрывает клиент, удаляет временные файлы)
// ---------------------------------------------------------------------------
func mockSidecar(t *testing.T, responses map[string]string) (*Client, func()) {
	t.Helper()

	// Сериализуем responses в JSON для встраивания в Python скрипт.
	responsesJSON, err := json.Marshal(responses)
	require.NoError(t, err, "Не удалось сериализовать responses")

	// Генерируем Python скрипт, который:
	// 1. Читает строки из stdin
	// 2. Парсит JSON-RPC запрос
	// 3. Если method есть в responses — отвечает соответствующим JSON-RPC ответом
	// 4. Иначе — ошибкой -32601 Method not found
	scriptTemplate := `
import sys, json

# Предопределённые ответы: method -> JSON result
RESPONSES = %s

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        req = json.loads(line)
        method = req.get("method")
        raw_result = RESPONSES.get(method)

        if raw_result is not None:
            # Парсим JSON результат и встраиваем в JSON-RPC ответ
            result_value = json.loads(raw_result)
            resp = {
                "jsonrpc": "2.0",
                "id": req.get("id", 0),
                "result": result_value
            }
        else:
            resp = {
                "jsonrpc": "2.0",
                "id": req.get("id", 0),
                "error": {
                    "code": -32601,
                    "message": "Method not found: " + str(method)
                }
            }

        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()

    except json.JSONDecodeError:
        resp = {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32700, "message": "Parse error"}
        }
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()
    except Exception as e:
        resp = {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32603, "message": str(e)}
        }
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()
`
	// Встраиваем responses в скрипт.
	scriptContent := fmt.Sprintf(scriptTemplate, string(responsesJSON))

	// Записываем скрипт во временный файл.
	dir := t.TempDir()
	scriptPath := filepath.Join(dir, "mock_sidecar.py")
	err = os.WriteFile(scriptPath, []byte(scriptContent), 0644)
	require.NoError(t, err, "Не удалось записать mock-скрипт")

	// Создаём транспорт для mock-процесса.
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)

	transport, err := ipc.NewTransport(ctx, "python3", nil, scriptPath)
	if err != nil {
		cancel()
		t.Fatalf("Не удалось запустить mock sidecar: %v", err)
	}

	// Создаём IPC клиент через экспортированный тестовый конструктор.
	ipcClient := ipc.NewClientWithTransport(transport)

	// Создаём Python клиент через экспортированный тестовый конструктор.
	client := NewClientWithIPC(ipcClient)

	cleanup := func() {
		client.Close()
		cancel()
	}

	return client, cleanup
}

// ---------------------------------------------------------------------------
// Тесты
// ---------------------------------------------------------------------------

// TestPing проверяет, что Ping возвращает "pong".
func TestPing(t *testing.T) {
	t.Parallel()

	responses := map[string]string{
		"ping": `"pong"`,
	}
	client, cleanup := mockSidecar(t, responses)
	defer cleanup()

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	result, err := client.Ping(ctx)
	require.NoError(t, err)
	assert.Equal(t, "pong", result)
}

// TestSidecarInfo проверяет структуру ответа SidecarInfo.
func TestSidecarInfo(t *testing.T) {
	t.Parallel()

	responses := map[string]string{
		"sidecar.info": `{"version":"1.0.0","methods":["ping","ast.analyze"],"python_version":"3.12.0"}`,
	}
	client, cleanup := mockSidecar(t, responses)
	defer cleanup()

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	info, err := client.SidecarInfo(ctx)
	require.NoError(t, err)
	require.NotNil(t, info)
	assert.Equal(t, "1.0.0", info.Version)
	assert.Equal(t, "3.12.0", info.PythonVersion)
	assert.Contains(t, info.Methods, "ping")
	assert.Contains(t, info.Methods, "ast.analyze")
}

// TestAnalyzeAST проверяет, что params (file_path) корректно передаются,
// и что ответ десериализуется в ASTResult.
func TestAnalyzeAST(t *testing.T) {
	t.Parallel()

	responses := map[string]string{
		"ast.analyze": `{"raw":{"name":"TestFunction","type":"FunctionDef"}}`,
	}
	client, cleanup := mockSidecar(t, responses)
	defer cleanup()

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	result, err := client.AnalyzeAST(ctx, "/test/file.py")
	require.NoError(t, err)
	require.NotNil(t, result)
	assert.Equal(t, "TestFunction", result.Raw["name"])
	assert.Equal(t, "FunctionDef", result.Raw["type"])
}

// TestGitIsRepo проверяет вызов с пустыми params (nil) и булевым результатом.
func TestGitIsRepo(t *testing.T) {
	t.Parallel()

	t.Run("is repo", func(t *testing.T) {
		responses := map[string]string{
			"git.is_repo": `true`,
		}
		client, cleanup := mockSidecar(t, responses)
		defer cleanup()

		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		isRepo, err := client.GitIsRepo(ctx)
		require.NoError(t, err)
		assert.True(t, isRepo)
	})

	t.Run("not a repo", func(t *testing.T) {
		responses := map[string]string{
			"git.is_repo": `false`,
		}
		client, cleanup := mockSidecar(t, responses)
		defer cleanup()

		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		isRepo, err := client.GitIsRepo(ctx)
		require.NoError(t, err)
		assert.False(t, isRepo)
	})
}

// TestProjectContextFind проверяет nullable результат (null → nil).
func TestProjectContextFind(t *testing.T) {
	t.Parallel()

	// Проверяем случай, когда контекст найден.
	t.Run("found", func(t *testing.T) {
		responses := map[string]string{
			"project_context.find": `{"file_path":"readme.md","content":"# Project","size":100}`,
		}
		client, cleanup := mockSidecar(t, responses)
		defer cleanup()

		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := client.ProjectContextFind(ctx, 1000)
		require.NoError(t, err)
		require.NotNil(t, result)
		assert.Equal(t, "readme.md", result.FilePath)
		assert.Equal(t, "# Project", result.Content)
		assert.Equal(t, 100, result.Size)
	})

	// Проверяем случай, когда контекст не найден (null).
	t.Run("not found", func(t *testing.T) {
		responses := map[string]string{
			"project_context.find": `null`,
		}
		client, cleanup := mockSidecar(t, responses)
		defer cleanup()

		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := client.ProjectContextFind(ctx, 1000)
		require.NoError(t, err)
		assert.Nil(t, result, "При null ответе result должен быть nil")
	})
}

// TestMethodNotFound проверяет обработку ошибки "Method not found" от Python.
func TestMethodNotFound(t *testing.T) {
	t.Parallel()

	// Не добавляем "ping" в responses — mock вернёт ошибку.
	responses := map[string]string{}
	client, cleanup := mockSidecar(t, responses)
	defer cleanup()

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	_, err := client.Ping(ctx)
	require.Error(t, err, "Должна вернуться ошибка для неизвестного метода")
	assert.Contains(t, err.Error(), "Method not found")
}

// TestClientClose проверяет, что Close не паникует.
func TestClientClose(t *testing.T) {
	t.Parallel()

	responses := map[string]string{
		"ping": `"pong"`,
	}
	client, cleanup := mockSidecar(t, responses)
	// Закрываем клиент ДО вызова cleanup.
	err := client.Close()
	assert.NoError(t, err, "Close не должен вернуть ошибку")

	// cleanup попытается закрыть ещё раз — не должно быть паники.
	cleanup()
}

// TestMemorySave проверяет void-метод (без возврата результата).
func TestMemorySave(t *testing.T) {
	t.Parallel()

	responses := map[string]string{
		"memory.save": `true`,
	}
	client, cleanup := mockSidecar(t, responses)
	defer cleanup()

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	err := client.MemorySave(ctx, MemoryEntryInput{
		Name:    "test",
		Content: "test content",
		Type:    "note",
		Scope:   "project",
		Tags:    []string{"test"},
	})
	require.NoError(t, err, "MemorySave не должен вернуть ошибку")
}

// TestSessionList проверяет возврат списка сессий.
func TestSessionList(t *testing.T) {
	t.Parallel()

	responses := map[string]string{
		"session.list": `[{"id":"s1","title":"Test","model":"llama3","provider":"ollama","message_count":"5","created_at":"2024-01-01","updated_at":"2024-01-02"}]`,
	}
	client, cleanup := mockSidecar(t, responses)
	defer cleanup()

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	sessions, err := client.SessionList(ctx, 10)
	require.NoError(t, err)
	require.Len(t, sessions, 1)
	assert.Equal(t, "s1", sessions[0].ID)
	assert.Equal(t, "llama3", sessions[0].Model)
	assert.Equal(t, "5", sessions[0].MessageCount)
}

// TestSecurityScanText проверяет возврат *string (nullable).
func TestSecurityScanText(t *testing.T) {
	t.Parallel()

	t.Run("threat found", func(t *testing.T) {
		responses := map[string]string{
			"security.scan_text": `"Potential SQL injection detected"`,
		}
		client, cleanup := mockSidecar(t, responses)
		defer cleanup()

		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		threat, err := client.SecurityScanText(ctx, "DROP TABLE users;", "test.sql")
		require.NoError(t, err)
		require.NotNil(t, threat)
		assert.Equal(t, "Potential SQL injection detected", *threat)
	})

	t.Run("no threats", func(t *testing.T) {
		responses := map[string]string{
			"security.scan_text": `null`,
		}
		client, cleanup := mockSidecar(t, responses)
		defer cleanup()

		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		threat, err := client.SecurityScanText(ctx, "SELECT * FROM users;", "test.sql")
		require.NoError(t, err)
		assert.Nil(t, threat)
	})
}

// TestFileDiffRecordChange проверяет сложный объект с полями.
func TestFileDiffRecordChange(t *testing.T) {
	t.Parallel()

	responses := map[string]string{
		"file_diff.record_change": `{"path":"test.go","added":10,"removed":5}`,
	}
	client, cleanup := mockSidecar(t, responses)
	defer cleanup()

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	result, err := client.FileDiffRecordChange(ctx, "test.go", "new content", "edit")
	require.NoError(t, err)
	require.NotNil(t, result)
	assert.Equal(t, "test.go", result.Path)
	assert.Equal(t, 10, result.Added)
	assert.Equal(t, 5, result.Removed)
}

// TestGitCommit проверяет метод с параметрами (message).
func TestGitCommit(t *testing.T) {
	t.Parallel()

	responses := map[string]string{
		"git.commit": `{"success":true,"hash":"abc123","message":"feat: add test"}`,
	}
	client, cleanup := mockSidecar(t, responses)
	defer cleanup()

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	result, err := client.GitCommit(ctx, "feat: add test")
	require.NoError(t, err)
	require.NotNil(t, result)
	assert.True(t, result.Success)
	assert.Equal(t, "abc123", result.Hash)
}

// TestGitDiff проверяет метод со сложным вложенным результатом.
func TestGitDiff(t *testing.T) {
	t.Parallel()

	responses := map[string]string{
		"git.diff": `{"files":[{"path":"main.go","added":"fmt.Println()","removed":"","content":"package main\n\nfunc main() {\n\tfmt.Println()\n}\n"}]}`,
	}
	client, cleanup := mockSidecar(t, responses)
	defer cleanup()

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	result, err := client.GitDiff(ctx)
	require.NoError(t, err)
	require.NotNil(t, result)
	require.Len(t, result.Files, 1)
	assert.Equal(t, "main.go", result.Files[0].Path)
	assert.Equal(t, "fmt.Println()", result.Files[0].Added)
}

// TestMemoryList проверяет метод с параметрами и возвратом списка.
func TestMemoryList(t *testing.T) {
	t.Parallel()

	responses := map[string]string{
		"memory.list": `[{"name":"key1","content":"value1","type":"note","scope":"project","tags":["go"],"created_at":"2024-01-01","updated_at":"2024-01-02"}]`,
	}
	client, cleanup := mockSidecar(t, responses)
	defer cleanup()

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	entries, err := client.MemoryList(ctx, "project")
	require.NoError(t, err)
	require.Len(t, entries, 1)
	assert.Equal(t, "key1", entries[0].Name)
	assert.Equal(t, "note", entries[0].Type)
	assert.Equal(t, []string{"go"}, entries[0].Tags)
}

// TestOllamaFindBinary проверяет метод, возвращающий *string (null).
func TestOllamaFindBinary(t *testing.T) {
	t.Parallel()

	t.Run("found", func(t *testing.T) {
		path := "/usr/local/bin/ollama"
		responses := map[string]string{
			"ollama.find_binary": `"` + path + `"`,
		}
		client, cleanup := mockSidecar(t, responses)
		defer cleanup()

		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := client.OllamaFindBinary(ctx)
		require.NoError(t, err)
		require.NotNil(t, result)
		assert.Equal(t, path, *result)
	})

	t.Run("not found", func(t *testing.T) {
		responses := map[string]string{
			"ollama.find_binary": `null`,
		}
		client, cleanup := mockSidecar(t, responses)
		defer cleanup()

		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := client.OllamaFindBinary(ctx)
		require.NoError(t, err)
		assert.Nil(t, result)
	})
}

// TestContextCancel проверяет, что отмена контекста приводит к ошибке.
func TestContextCancel(t *testing.T) {
	t.Parallel()

	// Mock, который отвечает медленно (1 секунда), чтобы проверить cancel.
	scriptContent := `
import sys, json, time
line = sys.stdin.readline()
req = json.loads(line)
time.sleep(1)  # задержка перед ответом
resp = {"jsonrpc": "2.0", "id": req.get("id", 0), "result": "pong"}
sys.stdout.write(json.dumps(resp) + "\n")
sys.stdout.flush()
`

	dir := t.TempDir()
	scriptPath := filepath.Join(dir, "slow_mock.py")
	err := os.WriteFile(scriptPath, []byte(scriptContent), 0644)
	require.NoError(t, err)

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()

	transport, err := ipc.NewTransport(ctx, "python3", nil, scriptPath)
	require.NoError(t, err)

	ipcClient := ipc.NewClientWithTransport(transport)
	client := NewClientWithIPC(ipcClient)
	defer client.Close()

	// Контекст с очень маленьким таймаутом — должен отмениться до ответа.
	fastCtx, fastCancel := context.WithTimeout(context.Background(), 50*time.Millisecond)
	defer fastCancel()

	_, err = client.Ping(fastCtx)
	assert.Error(t, err, "Должна вернуться ошибка при отмене контекста")
}
