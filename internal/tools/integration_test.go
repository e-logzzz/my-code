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

func TestPythonToolsWithSidecar(t *testing.T) {
	if testing.Short() {
		t.Skip("integration test requires Python sidecar")
	}

	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()

	pyClient, err := python.NewClient(ctx)
	require.NoError(t, err)
	defer pyClient.Close()

	t.Run("GitDiffTool", func(t *testing.T) {
		tool := NewGitDiffTool(pyClient)
		result, err := tool.Execute(ctx, map[string]any{})
		require.NoError(t, err)
		assert.True(t, result.Success)
	})

	t.Run("GitCommitTool missing message", func(t *testing.T) {
		tool := NewGitCommitTool(pyClient)
		result, err := tool.Execute(ctx, map[string]any{})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "message is required")
	})

	t.Run("GitCreatePRTool", func(t *testing.T) {
		tool := NewGitCreatePRTool(pyClient)
		_, err := tool.Execute(ctx, map[string]any{})
		require.NoError(t, err)
	})

	t.Run("ProjectContextTool", func(t *testing.T) {
		tool := NewProjectContextTool(pyClient)
		result, err := tool.Execute(ctx, map[string]any{"max_size": 1000})
		require.NoError(t, err)
		assert.True(t, result.Success)
	})

	t.Run("ASTAnalyzeTool", func(t *testing.T) {
		tool := NewASTAnalyzeTool(pyClient)
		result, err := tool.Execute(ctx, map[string]any{"file_path": "internal/app/app.go"})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "App")
	})

	t.Run("SecurityScanTool", func(t *testing.T) {
		tool := NewSecurityScanTool(pyClient)
		result, err := tool.Execute(ctx, map[string]any{
			"text":        "print('hello')",
			"source_name": "test",
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
	})

	t.Run("OllamaCheckTool", func(t *testing.T) {
		tool := NewOllamaCheckTool(pyClient)
		result, err := tool.Execute(ctx, map[string]any{})
		require.NoError(t, err)
		assert.True(t, result.Success)
	})

	t.Run("OllamaModelsTool", func(t *testing.T) {
		tool := NewOllamaModelsTool(pyClient)
		result, err := tool.Execute(ctx, map[string]any{})
		require.NoError(t, err)
		assert.True(t, result.Success)
	})
}

func TestPythonToolsValidationWithSidecar(t *testing.T) {
	if testing.Short() {
		t.Skip("integration test requires Python sidecar")
	}

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()

	pyClient, err := python.NewClient(ctx)
	require.NoError(t, err)
	defer pyClient.Close()

	t.Run("ASTAnalyzeTool missing file_path", func(t *testing.T) {
		tool := NewASTAnalyzeTool(pyClient)
		result, err := tool.Execute(ctx, map[string]any{})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "file_path is required")
	})

	t.Run("SecurityScanTool missing text", func(t *testing.T) {
		tool := NewSecurityScanTool(pyClient)
		result, err := tool.Execute(ctx, map[string]any{})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "text is required")
	})

	t.Run("ASTAnalyzeTool nonexistent file", func(t *testing.T) {
		tool := NewASTAnalyzeTool(pyClient)
		result, err := tool.Execute(ctx, map[string]any{"file_path": "/nonexistent/path/file.py"})
		require.NoError(t, err)
		assert.False(t, result.Success)
	})
}

func TestPythonToolsReadOnlyFlag(t *testing.T) {
	assert.True(t, NewGitDiffTool(nil).IsReadOnly())
	assert.False(t, NewGitCommitTool(nil).IsReadOnly())
	assert.False(t, NewGitCreatePRTool(nil).IsReadOnly())
	assert.True(t, NewASTAnalyzeTool(nil).IsReadOnly())
	assert.True(t, NewProjectContextTool(nil).IsReadOnly())
	assert.True(t, NewSecurityScanTool(nil).IsReadOnly())
	assert.True(t, NewOllamaCheckTool(nil).IsReadOnly())
	assert.True(t, NewOllamaModelsTool(nil).IsReadOnly())
}
