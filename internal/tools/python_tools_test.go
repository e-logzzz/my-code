package tools

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"testing"
	"time"

	"my-code/internal/ipc"
	"my-code/internal/python"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// mockPyClient запускает Python mock-sidecar и возвращает *python.Client.
func mockPyClient(t *testing.T, responses map[string]string) (*python.Client, func()) {
	t.Helper()

	responsesJSON, err := json.Marshal(responses)
	require.NoError(t, err)

	script := fmt.Sprintf(`
import sys, json
RESPONSES = %s
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        req = json.loads(line)
        method = req.get("method")
        raw = RESPONSES.get(method)
        if raw is not None:
            val = json.loads(raw)
            resp = {"jsonrpc": "2.0", "id": req.get("id", 0), "result": val}
        else:
            resp = {"jsonrpc": "2.0", "id": req.get("id", 0), "error": {"code": -32601, "message": "Method not found: " + str(method)}}
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()
    except json.JSONDecodeError:
        resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()
    except Exception as e:
        resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32603, "message": str(e)}}
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()
`, string(responsesJSON))

	dir := t.TempDir()
	scriptPath := filepath.Join(dir, "mock_sidecar.py")
	err = os.WriteFile(scriptPath, []byte(script), 0644)
	require.NoError(t, err)

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)

	transport, err := ipc.NewTransport(ctx, "python3", nil, scriptPath)
	if err != nil {
		cancel()
		t.Fatalf("failed to start mock sidecar: %v", err)
	}

	ipcClient := ipc.NewClientWithTransport(transport)
	client := python.NewClientWithIPC(ipcClient)

	cleanup := func() {
		client.Close()
		cancel()
	}

	return client, cleanup
}

func TestPythonSidecarNotAvailable(t *testing.T) {
	t.Parallel()

	t.Run("GitDiffTool", func(t *testing.T) {
		tool := NewGitDiffTool(nil)
		result, err := tool.Execute(context.Background(), nil)
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Equal(t, "Python sidecar not available", result.Error)
	})

	t.Run("GitCommitTool", func(t *testing.T) {
		tool := NewGitCommitTool(nil)
		result, err := tool.Execute(context.Background(), map[string]any{"message": "test"})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Equal(t, "Python sidecar not available", result.Error)
	})

	t.Run("GitCreatePRTool", func(t *testing.T) {
		tool := NewGitCreatePRTool(nil)
		result, err := tool.Execute(context.Background(), nil)
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Equal(t, "Python sidecar not available", result.Error)
	})

	t.Run("ASTAnalyzeTool", func(t *testing.T) {
		tool := NewASTAnalyzeTool(nil)
		result, err := tool.Execute(context.Background(), map[string]any{"file_path": "test.py"})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Equal(t, "Python sidecar not available", result.Error)
	})

	t.Run("ProjectContextTool", func(t *testing.T) {
		tool := NewProjectContextTool(nil)
		result, err := tool.Execute(context.Background(), nil)
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Equal(t, "Python sidecar not available", result.Error)
	})

	t.Run("SecurityScanTool", func(t *testing.T) {
		tool := NewSecurityScanTool(nil)
		result, err := tool.Execute(context.Background(), map[string]any{"text": "test"})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Equal(t, "Python sidecar not available", result.Error)
	})

	t.Run("OllamaCheckTool", func(t *testing.T) {
		tool := NewOllamaCheckTool(nil)
		result, err := tool.Execute(context.Background(), nil)
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Equal(t, "Python sidecar not available", result.Error)
	})

	t.Run("OllamaModelsTool", func(t *testing.T) {
		tool := NewOllamaModelsTool(nil)
		result, err := tool.Execute(context.Background(), nil)
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Equal(t, "Python sidecar not available", result.Error)
	})
}

func TestGitDiffTool(t *testing.T) {
	t.Parallel()

	t.Run("with changes", func(t *testing.T) {
		responses := map[string]string{
			"git.diff": `{"files":[{"path":"main.go","added":"fmt.Println()","removed":"","content":"--- a/main.go\n+++ b/main.go\n+fmt.Println()\n"}]}`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewGitDiffTool(client)
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := tool.Execute(ctx, nil)
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "main.go")
		assert.Contains(t, result.Data, "fmt.Println()")
	})

	t.Run("no changes", func(t *testing.T) {
		responses := map[string]string{
			"git.diff": `{"files":[]}`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewGitDiffTool(client)
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := tool.Execute(ctx, nil)
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Equal(t, "No changes in working directory", result.Data)
	})

	t.Run("is read only", func(t *testing.T) {
		assert.True(t, NewGitDiffTool(nil).IsReadOnly())
	})
}

func TestGitCommitTool(t *testing.T) {
	t.Parallel()

	t.Run("successful commit", func(t *testing.T) {
		responses := map[string]string{
			"git.commit": `{"success":true,"hash":"abc123","message":"feat: add test"}`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewGitCommitTool(client)
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := tool.Execute(ctx, map[string]any{"message": "feat: add test"})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "abc123")
		assert.Contains(t, result.Data, "feat: add test")
	})

	t.Run("missing message", func(t *testing.T) {
		responses := map[string]string{
			"git.commit": `{"success":false,"hash":"","message":""}`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewGitCommitTool(client)
		result, err := tool.Execute(context.Background(), map[string]any{})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "message is required")
	})

	t.Run("is not read only", func(t *testing.T) {
		assert.False(t, NewGitCommitTool(nil).IsReadOnly())
	})
}

func TestGitCreatePRTool(t *testing.T) {
	t.Parallel()

	t.Run("successful PR", func(t *testing.T) {
		responses := map[string]string{
			"git.create_pr": `{"url":"https://github.com/org/repo/pull/42"}`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewGitCreatePRTool(client)
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := tool.Execute(ctx, nil)
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "https://github.com/org/repo/pull/42")
	})

	t.Run("is not read only", func(t *testing.T) {
		assert.False(t, NewGitCreatePRTool(nil).IsReadOnly())
	})
}

func TestASTAnalyzeTool(t *testing.T) {
	t.Parallel()

	t.Run("analyze file", func(t *testing.T) {
		responses := map[string]string{
			"ast.analyze": `{"raw":{"name":"TestFunction","type":"FunctionDef","lineno":5}}`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewASTAnalyzeTool(client)
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := tool.Execute(ctx, map[string]any{"file_path": "test.py"})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "TestFunction")
		assert.Contains(t, result.Data, "FunctionDef")
	})

	t.Run("missing file_path", func(t *testing.T) {
		responses := map[string]string{
			"ast.analyze": `{"raw":{}}`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewASTAnalyzeTool(client)
		result, err := tool.Execute(context.Background(), map[string]any{})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "file_path is required")
	})

	t.Run("is read only", func(t *testing.T) {
		assert.True(t, NewASTAnalyzeTool(nil).IsReadOnly())
	})
}

func TestProjectContextTool(t *testing.T) {
	t.Parallel()

	t.Run("context found", func(t *testing.T) {
		responses := map[string]string{
			"project_context.find": `{"file_path":"readme.md","content":"# Project","size":100}`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewProjectContextTool(client)
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := tool.Execute(ctx, map[string]any{"max_size": 5000})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "readme.md")
		assert.Contains(t, result.Data, "# Project")
	})

	t.Run("context not found", func(t *testing.T) {
		responses := map[string]string{
			"project_context.find": `null`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewProjectContextTool(client)
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := tool.Execute(ctx, nil)
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Equal(t, "No project context found", result.Data)
	})

	t.Run("default max_size", func(t *testing.T) {
		responses := map[string]string{
			"project_context.find": `{"file_path":"test.go","content":"package test","size":50}`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewProjectContextTool(client)
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := tool.Execute(ctx, nil)
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "test.go")
	})

	t.Run("is read only", func(t *testing.T) {
		assert.True(t, NewProjectContextTool(nil).IsReadOnly())
	})
}

func TestSecurityScanTool(t *testing.T) {
	t.Parallel()

	t.Run("threat found", func(t *testing.T) {
		responses := map[string]string{
			"security.scan_text": `"Potential SQL injection detected"`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewSecurityScanTool(client)
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := tool.Execute(ctx, map[string]any{"text": "DROP TABLE users;", "source_name": "test.sql"})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "Potential SQL injection detected")
	})

	t.Run("no threats", func(t *testing.T) {
		responses := map[string]string{
			"security.scan_text": `null`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewSecurityScanTool(client)
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := tool.Execute(ctx, map[string]any{"text": "hello world"})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Equal(t, "No security threats detected", result.Data)
	})

	t.Run("missing text", func(t *testing.T) {
		responses := map[string]string{
			"security.scan_text": `null`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewSecurityScanTool(client)
		result, err := tool.Execute(context.Background(), map[string]any{})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "text is required")
	})

	t.Run("is read only", func(t *testing.T) {
		assert.True(t, NewSecurityScanTool(nil).IsReadOnly())
	})
}

func TestOllamaCheckTool(t *testing.T) {
	t.Parallel()

	t.Run("ollama running", func(t *testing.T) {
		responses := map[string]string{
			"ollama.check_running": `true`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewOllamaCheckTool(client)
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := tool.Execute(ctx, nil)
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Equal(t, "Ollama is running", result.Data)
	})

	t.Run("ollama not running", func(t *testing.T) {
		responses := map[string]string{
			"ollama.check_running": `false`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewOllamaCheckTool(client)
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := tool.Execute(ctx, nil)
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Equal(t, "Ollama is not running", result.Data)
	})

	t.Run("with custom base_url", func(t *testing.T) {
		responses := map[string]string{
			"ollama.check_running": `true`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewOllamaCheckTool(client)
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := tool.Execute(ctx, map[string]any{"base_url": "http://custom:11434"})
		require.NoError(t, err)
		assert.True(t, result.Success)
	})

	t.Run("is read only", func(t *testing.T) {
		assert.True(t, NewOllamaCheckTool(nil).IsReadOnly())
	})
}

func TestOllamaModelsTool(t *testing.T) {
	t.Parallel()

	t.Run("models found", func(t *testing.T) {
		responses := map[string]string{
			"ollama.get_models": `["llama3:latest","codellama:latest","mistral:latest"]`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewOllamaModelsTool(client)
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := tool.Execute(ctx, nil)
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "llama3:latest")
		assert.Contains(t, result.Data, "codellama:latest")
		assert.Contains(t, result.Data, "mistral:latest")
	})

	t.Run("no models", func(t *testing.T) {
		responses := map[string]string{
			"ollama.get_models": `[]`,
		}
		client, cleanup := mockPyClient(t, responses)
		defer cleanup()

		tool := NewOllamaModelsTool(client)
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		result, err := tool.Execute(ctx, nil)
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Equal(t, "No models found", result.Data)
	})

	t.Run("is read only", func(t *testing.T) {
		assert.True(t, NewOllamaModelsTool(nil).IsReadOnly())
	})
}
