package mcp

import (
	"context"
	"os"
	"testing"
	"time"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

const mockServerScript = `
import sys, json
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    resp = {"jsonrpc": "2.0", "id": req["id"]}
    method = req.get("method", "")
    if method == "initialize":
        resp["result"] = {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "serverInfo": {"name": "test-server", "version": "1.0.0"}
        }
    elif method == "tools/list":
        resp["result"] = {
            "tools": [
                {
                    "name": "echo",
                    "description": "Echo input back",
                    "input_schema": {
                        "type": "object",
                        "properties": {"message": {"type": "string"}},
                        "required": ["message"]
                    }
                },
                {
                    "name": "uppercase",
                    "description": "Convert text to uppercase",
                    "input_schema": {
                        "type": "object",
                        "properties": {"text": {"type": "string"}},
                        "required": ["text"]
                    }
                }
            ]
        }
    elif method == "tools/call":
        params = req.get("params", {})
        args = params.get("arguments", {})
        name = params.get("name", "")
        if name == "echo":
            text = args.get("message", "")
            resp["result"] = {"content": [{"type": "text", "text": "echo: " + text}]}
        elif name == "uppercase":
            text = args.get("text", "")
            resp["result"] = {"content": [{"type": "text", "text": text.upper()}]}
        else:
            resp["result"] = {"content": [{"type": "text", "text": "unknown: " + name}], "isError": True}
    elif method == "shutdown":
        resp["result"] = None
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()
        sys.exit(0)
    sys.stdout.write(json.dumps(resp) + "\n")
    sys.stdout.flush()
`

func NewTestServer(t *testing.T) Config {
	t.Helper()
	return Config{
		Name:    "test-server",
		Command: "python3",
		Args:    []string{"-c", mockServerScript},
	}
}

func TestInitialize(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	cfg := NewTestServer(t)
	client, err := NewClient(ctx, cfg)
	require.NoError(t, err)
	defer client.Close()

	assert.Equal(t, "test-server", client.name)
}

func TestListTools(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	cfg := NewTestServer(t)
	client, err := NewClient(ctx, cfg)
	require.NoError(t, err)
	defer client.Close()

	tools, err := client.ListTools(ctx)
	require.NoError(t, err)
	require.Len(t, tools, 2)
	assert.Equal(t, "echo", tools[0].Name)
	assert.Equal(t, "uppercase", tools[1].Name)
}

func TestCallTool(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	cfg := NewTestServer(t)
	client, err := NewClient(ctx, cfg)
	require.NoError(t, err)
	defer client.Close()

	result, err := client.CallTool(ctx, "echo", map[string]any{"message": "hello world"})
	require.NoError(t, err)
	require.Len(t, result.Content, 1)
	assert.Equal(t, "text", result.Content[0].Type)
	assert.Equal(t, "echo: hello world", result.Content[0].Text)

	result, err = client.CallTool(ctx, "uppercase", map[string]any{"text": "hello"})
	require.NoError(t, err)
	assert.Equal(t, "HELLO", result.Content[0].Text)
}

func TestManager(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	cfg := NewTestServer(t)
	client, err := NewClient(ctx, cfg)
	require.NoError(t, err)
	defer client.Close()

	manager := NewManager()
	assert.Equal(t, 0, manager.Count())

	manager.AddClient("test", client)
	assert.Equal(t, 1, manager.Count())
	assert.NotNil(t, manager.Get("test"))
	assert.Nil(t, manager.Get("nonexistent"))

	tools, err := manager.ListAllTools(ctx)
	require.NoError(t, err)
	assert.Len(t, tools, 2)

	result, err := manager.CallToolByName(ctx, "echo", map[string]any{"message": "hello"})
	require.NoError(t, err)
	require.NotNil(t, result)
	assert.Equal(t, "echo: hello", result.Content[0].Text)

	result, err = manager.CallToolByName(ctx, "nonexistent", nil)
	require.NoError(t, err)
	assert.Nil(t, result)

	manager.RemoveClient("test")
	assert.Equal(t, 0, manager.Count())
	assert.Nil(t, manager.Get("test"))
}

func TestLoadConfig(t *testing.T) {
	dir := t.TempDir()
	path := dir + "/mcp.json"

	content := `{
		"servers": {
			"local": {
				"command": "python3",
				"args": ["-m", "my_mcp_server"]
			},
			"filesystem": {
				"command": "npx",
				"args": ["-y", "@modelcontextprotocol/server-filesystem"]
			}
		}
	}`
	err := os.WriteFile(path, []byte(content), 0644)
	require.NoError(t, err)

	servers, err := LoadConfig(path)
	require.NoError(t, err)
	require.Len(t, servers, 2)

	local, ok := servers["local"]
	require.True(t, ok)
	assert.Equal(t, "python3", local.Command)
	assert.Equal(t, []string{"-m", "my_mcp_server"}, local.Args)

	fs, ok := servers["filesystem"]
	require.True(t, ok)
	assert.Equal(t, "npx", fs.Command)
	assert.Equal(t, []string{"-y", "@modelcontextprotocol/server-filesystem"}, fs.Args)
}

func TestLoadConfigMissingFile(t *testing.T) {
	_, err := LoadConfig("/tmp/nonexistent-mcp-config-12345.json")
	require.Error(t, err)
}

func TestClientTimeout(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	cancel()

	cfg := NewTestServer(t)
	_, err := NewClient(ctx, cfg)
	require.Error(t, err)
}

func TestConnectionRefused(t *testing.T) {
	ctx := context.Background()
	cfg := Config{
		Name:    "test",
		Command: "non-existent-command-12345",
	}
	_, err := NewClient(ctx, cfg)
	require.Error(t, err)
}
