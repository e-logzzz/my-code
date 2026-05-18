//go:build integration

package tools

import (
	"context"
	"testing"
	"time"

	"my-code/internal/python"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestToolRegistryWithPythonTools(t *testing.T) {
	if testing.Short() {
		t.Skip("integration test requires Python sidecar")
	}

	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()

	pyClient, err := python.NewClient(ctx)
	require.NoError(t, err)
	defer pyClient.Close()

	reg := NewRegistry()

	// Go-native инструменты
	reg.Register(NewReadTool())
	reg.Register(NewWriteTool())
	reg.Register(NewEditTool())
	reg.Register(NewGlobTool())
	reg.Register(NewGrepTool())
	reg.Register(NewThinkTool())
	reg.Register(NewBashTool())
	reg.Register(NewWebFetchTool())
	reg.Register(NewDocsSearchTool())

	// Python-sidecar инструменты
	reg.Register(NewGitDiffTool(pyClient))
	reg.Register(NewGitCommitTool(pyClient))
	reg.Register(NewGitCreatePRTool(pyClient))
	reg.Register(NewASTAnalyzeTool(pyClient))
	reg.Register(NewProjectContextTool(pyClient))
	reg.Register(NewSecurityScanTool(pyClient))
	reg.Register(NewOllamaCheckTool(pyClient))
	reg.Register(NewOllamaModelsTool(pyClient))

	t.Run("count is 17", func(t *testing.T) {
		assert.Equal(t, 17, reg.Count())
	})

	t.Run("definitions contain all expected names", func(t *testing.T) {
		defs := reg.Definitions()
		require.Len(t, defs, 17)

		names := make(map[string]bool)
		for _, d := range defs {
			names[d.Function.Name] = true
		}

		expected := []string{
			"read", "write", "edit", "glob", "grep", "think", "bash",
			"web_fetch", "docs_search",
			"git_diff", "git_commit", "git_create_pr",
			"ast_analyze", "project_context", "security_scan",
			"ollama_check", "ollama_models",
		}
		for _, n := range expected {
			assert.True(t, names[n], "tool %q not found in definitions", n)
		}
	})

	t.Run("get each tool by name", func(t *testing.T) {
		for _, name := range []string{"read", "write", "git_diff", "ast_analyze"} {
			tool, ok := reg.Get(name)
			assert.True(t, ok, "tool %q should be registered", name)
			assert.NotNil(t, tool)
		}
		_, ok := reg.Get("nonexistent")
		assert.False(t, ok)
	})

	t.Run("execute native tool by name", func(t *testing.T) {
		result, err := reg.ExecuteByName(ctx, "think", map[string]any{
			"thought": "integration test",
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
	})

	t.Run("execute python tool by name", func(t *testing.T) {
		result, err := reg.ExecuteByName(ctx, "ast_analyze", map[string]any{
			"file_path": "internal/app/app.go",
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
	})

	t.Run("execute nonexistent tool returns error", func(t *testing.T) {
		_, err := reg.ExecuteByName(ctx, "does_not_exist", nil)
		assert.Error(t, err)
		assert.Contains(t, err.Error(), "не найден")
	})
}

func TestNativeToolRegistryOnly(t *testing.T) {
	reg := NewRegistry()
	reg.Register(NewReadTool())
	reg.Register(NewWriteTool())
	reg.Register(NewEditTool())
	reg.Register(NewGlobTool())
	reg.Register(NewGrepTool())
	reg.Register(NewThinkTool())
	reg.Register(NewBashTool())
	reg.Register(NewWebFetchTool())
	reg.Register(NewDocsSearchTool())

	assert.Equal(t, 9, reg.Count())

	defs := reg.Definitions()
	assert.Len(t, defs, 9)

	names := make(map[string]bool)
	for _, d := range defs {
		names[d.Function.Name] = true
	}
	for _, n := range []string{"read", "write", "edit", "glob", "grep", "think", "bash", "web_fetch", "docs_search"} {
		assert.True(t, names[n], "native tool %q missing", n)
	}
}
