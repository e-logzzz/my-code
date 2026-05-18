package tools

import (
	"context"
	"os"
	"path/filepath"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestReadTool(t *testing.T) {
	t.Parallel()

	t.Run("reads file content", func(t *testing.T) {
		dir := t.TempDir()
		path := filepath.Join(dir, "test.txt")
		err := os.WriteFile(path, []byte("hello\nworld\nfoo\nbar\n"), 0644)
		require.NoError(t, err)

		tool := NewReadTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"file_path": path,
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Equal(t, "hello\nworld\nfoo\nbar\n", result.Data)
	})

	t.Run("with offset", func(t *testing.T) {
		dir := t.TempDir()
		path := filepath.Join(dir, "test.txt")
		err := os.WriteFile(path, []byte("line1\nline2\nline3\nline4\n"), 0644)
		require.NoError(t, err)

		tool := NewReadTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"file_path": path,
			"offset":    3,
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Equal(t, "line3\nline4\n", result.Data)
	})

	t.Run("with offset and limit", func(t *testing.T) {
		dir := t.TempDir()
		path := filepath.Join(dir, "test.txt")
		err := os.WriteFile(path, []byte("a\nb\nc\nd\ne\n"), 0644)
		require.NoError(t, err)

		tool := NewReadTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"file_path": path,
			"offset":    2,
			"limit":     2,
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Equal(t, "b\nc", result.Data)
	})

	t.Run("offset exceeds file length", func(t *testing.T) {
		dir := t.TempDir()
		path := filepath.Join(dir, "short.txt")
		err := os.WriteFile(path, []byte("only\n"), 0644)
		require.NoError(t, err)

		tool := NewReadTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"file_path": path,
			"offset":    10,
		})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "offset 10 exceeds file length")
	})

	t.Run("missing file_path", func(t *testing.T) {
		tool := NewReadTool()
		result, err := tool.Execute(context.Background(), map[string]any{})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "file_path is required")
	})

	t.Run("nonexistent file", func(t *testing.T) {
		tool := NewReadTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"file_path": "/nonexistent/path/file.txt",
		})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "failed to read file")
	})

	t.Run("is read only", func(t *testing.T) {
		assert.True(t, NewReadTool().IsReadOnly())
	})
}

func TestWriteTool(t *testing.T) {
	t.Parallel()

	t.Run("writes file", func(t *testing.T) {
		dir := t.TempDir()
		path := filepath.Join(dir, "out.txt")

		tool := NewWriteTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"file_path": path,
			"content":   "hello world",
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "Written")

		data, err := os.ReadFile(path)
		require.NoError(t, err)
		assert.Equal(t, "hello world", string(data))
	})

	t.Run("creates parent directories", func(t *testing.T) {
		dir := t.TempDir()
		path := filepath.Join(dir, "sub", "nested", "file.txt")

		tool := NewWriteTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"file_path": path,
			"content":   "nested",
		})
		require.NoError(t, err)
		assert.True(t, result.Success)

		_, err = os.Stat(path)
		assert.NoError(t, err)
	})

	t.Run("missing file_path", func(t *testing.T) {
		tool := NewWriteTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"content": "data",
		})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "file_path is required")
	})

	t.Run("missing content", func(t *testing.T) {
		tool := NewWriteTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"file_path": "/tmp/test_write_missing_content.txt",
		})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "content is required")
	})

	t.Run("is not read only", func(t *testing.T) {
		assert.False(t, NewWriteTool().IsReadOnly())
	})
}

func TestEditTool(t *testing.T) {
	t.Parallel()

	t.Run("replaces single occurrence", func(t *testing.T) {
		dir := t.TempDir()
		path := filepath.Join(dir, "edit.txt")
		err := os.WriteFile(path, []byte("hello world"), 0644)
		require.NoError(t, err)

		tool := NewEditTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"file_path":  path,
			"old_string": "hello",
			"new_string": "hi",
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "Replaced")

		data, _ := os.ReadFile(path)
		assert.Equal(t, "hi world", string(data))
	})

	t.Run("replace all", func(t *testing.T) {
		dir := t.TempDir()
		path := filepath.Join(dir, "replace_all.txt")
		err := os.WriteFile(path, []byte("a a a"), 0644)
		require.NoError(t, err)

		tool := NewEditTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"file_path":   path,
			"old_string":  "a",
			"new_string":  "b",
			"replace_all": true,
		})
		require.NoError(t, err)
		assert.True(t, result.Success)

		data, _ := os.ReadFile(path)
		assert.Equal(t, "b b b", string(data))
	})

	t.Run("old_string not found", func(t *testing.T) {
		dir := t.TempDir()
		path := filepath.Join(dir, "no_match.txt")
		err := os.WriteFile(path, []byte("content"), 0644)
		require.NoError(t, err)

		tool := NewEditTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"file_path":  path,
			"old_string": "nonexistent",
			"new_string": "replacement",
		})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "not found")
	})

	t.Run("multiple matches without replace_all", func(t *testing.T) {
		dir := t.TempDir()
		path := filepath.Join(dir, "multi.txt")
		err := os.WriteFile(path, []byte("x x x"), 0644)
		require.NoError(t, err)

		tool := NewEditTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"file_path":  path,
			"old_string": "x",
			"new_string": "y",
		})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "found 3 matches")
		assert.Contains(t, result.Error, "replace_all=true")
	})

	t.Run("empty file_path", func(t *testing.T) {
		tool := NewEditTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"file_path":  "",
			"old_string": "a",
			"new_string": "b",
		})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "file_path is required")
	})

	t.Run("is not read only", func(t *testing.T) {
		assert.False(t, NewEditTool().IsReadOnly())
	})
}

func TestGlobTool(t *testing.T) {
	t.Parallel()

	t.Run("simple glob", func(t *testing.T) {
		dir := t.TempDir()
		err := os.WriteFile(filepath.Join(dir, "a.go"), []byte("a"), 0644)
		require.NoError(t, err)
		err = os.WriteFile(filepath.Join(dir, "b.go"), []byte("b"), 0644)
		require.NoError(t, err)
		err = os.WriteFile(filepath.Join(dir, "c.txt"), []byte("c"), 0644)
		require.NoError(t, err)

		// Change to temp dir for glob
		oldWd, _ := os.Getwd()
		os.Chdir(dir)
		defer os.Chdir(oldWd)

		tool := NewGlobTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"pattern": "*.go",
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "a.go")
		assert.Contains(t, result.Data, "b.go")
		assert.NotContains(t, result.Data, "c.txt")
	})

	t.Run("glob with ** pattern", func(t *testing.T) {
		dir := t.TempDir()
		err := os.MkdirAll(filepath.Join(dir, "sub"), 0755)
		require.NoError(t, err)
		err = os.WriteFile(filepath.Join(dir, "sub", "deep.go"), []byte("deep"), 0644)
		require.NoError(t, err)

		oldWd, _ := os.Getwd()
		os.Chdir(dir)
		defer os.Chdir(oldWd)

		tool := NewGlobTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"pattern": "**/*.go",
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "sub/deep.go")
	})

	t.Run("no matches", func(t *testing.T) {
		dir := t.TempDir()

		oldWd, _ := os.Getwd()
		os.Chdir(dir)
		defer os.Chdir(oldWd)

		tool := NewGlobTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"pattern": "*.nonexistent",
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Equal(t, "No matches found", result.Data)
	})

	t.Run("missing pattern", func(t *testing.T) {
		tool := NewGlobTool()
		result, err := tool.Execute(context.Background(), map[string]any{})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "pattern is required")
	})

	t.Run("is read only", func(t *testing.T) {
		assert.True(t, NewGlobTool().IsReadOnly())
	})
}

func TestGrepTool(t *testing.T) {
	t.Parallel()

	t.Run("finds matches", func(t *testing.T) {
		dir := t.TempDir()
		err := os.WriteFile(filepath.Join(dir, "foo.go"), []byte("package foo\nfunc Foo() {}\n"), 0644)
		require.NoError(t, err)
		err = os.WriteFile(filepath.Join(dir, "bar.go"), []byte("package bar\nfunc Bar() {}\n"), 0644)
		require.NoError(t, err)

		tool := NewGrepTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"pattern": "func ",
			"path":    dir,
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "foo.go")
		assert.Contains(t, result.Data, "bar.go")
	})

	t.Run("with include filter", func(t *testing.T) {
		dir := t.TempDir()
		err := os.WriteFile(filepath.Join(dir, "main.go"), []byte("package main\nfunc main() {}\n"), 0644)
		require.NoError(t, err)
		err = os.WriteFile(filepath.Join(dir, "main.py"), []byte("def main():\n    pass\n"), 0644)
		require.NoError(t, err)

		tool := NewGrepTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"pattern": "func ",
			"path":    dir,
			"include": "*.go",
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "main.go")
		assert.NotContains(t, result.Data, "main.py")
	})

	t.Run("no matches", func(t *testing.T) {
		dir := t.TempDir()
		err := os.WriteFile(filepath.Join(dir, "file.go"), []byte("just text"), 0644)
		require.NoError(t, err)

		tool := NewGrepTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"pattern": "ZZZZNOTFOUND",
			"path":    dir,
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Equal(t, "No matches found", result.Data)
	})

	t.Run("invalid regex", func(t *testing.T) {
		tool := NewGrepTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"pattern": `[invalid`,
			"path":    t.TempDir(),
		})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "invalid regex")
	})

	t.Run("missing pattern", func(t *testing.T) {
		tool := NewGrepTool()
		result, err := tool.Execute(context.Background(), map[string]any{})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "pattern is required")
	})

	t.Run("nonexistent path", func(t *testing.T) {
		tool := NewGrepTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"pattern": "test",
			"path":    "/nonexistent/path",
		})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "no such file or directory")
	})

	t.Run("is read only", func(t *testing.T) {
		assert.True(t, NewGrepTool().IsReadOnly())
	})
}

func TestThinkTool(t *testing.T) {
	t.Parallel()

	t.Run("records thought", func(t *testing.T) {
		tool := NewThinkTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"thought": "I need to check the imports",
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Equal(t, "OK — thought recorded.", result.Data)
	})

	t.Run("is read only", func(t *testing.T) {
		assert.True(t, NewThinkTool().IsReadOnly())
	})
}

func TestBashTool(t *testing.T) {
	t.Parallel()

	t.Run("echo command", func(t *testing.T) {
		tool := NewBashTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"command": "echo hello world",
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "hello world")
	})

	t.Run("pwd command", func(t *testing.T) {
		tool := NewBashTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"command": "pwd",
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.NotEmpty(t, result.Data)
	})

	t.Run("ls with workdir", func(t *testing.T) {
		dir := t.TempDir()
		err := os.WriteFile(filepath.Join(dir, "testfile.txt"), []byte("content"), 0644)
		require.NoError(t, err)

		tool := NewBashTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"command": "ls",
			"workdir": dir,
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
		assert.Contains(t, result.Data, "testfile.txt")
	})

	t.Run("failed command", func(t *testing.T) {
		tool := NewBashTool()
		result, err := tool.Execute(context.Background(), map[string]any{
			"command": "exit 42",
		})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.NotEmpty(t, result.Error)
	})

	t.Run("missing command", func(t *testing.T) {
		tool := NewBashTool()
		result, err := tool.Execute(context.Background(), map[string]any{})
		require.NoError(t, err)
		assert.False(t, result.Success)
		assert.Contains(t, result.Error, "command is required")
	})

	t.Run("is not read only", func(t *testing.T) {
		assert.False(t, NewBashTool().IsReadOnly())
	})
}

func TestRegistry(t *testing.T) {
	t.Parallel()

	t.Run("register and list tools", func(t *testing.T) {
		reg := NewRegistry()
		reg.Register(NewReadTool())
		reg.Register(NewWriteTool())
		reg.Register(NewThinkTool())

		assert.Equal(t, 3, reg.Count())
		assert.Len(t, reg.List(), 3)
	})

	t.Run("get tool by name", func(t *testing.T) {
		reg := NewRegistry()
		reg.Register(NewReadTool())

		tool, ok := reg.Get("read")
		assert.True(t, ok)
		assert.NotNil(t, tool)

		_, ok = reg.Get("nonexistent")
		assert.False(t, ok)
	})

	t.Run("execute by name", func(t *testing.T) {
		reg := NewRegistry()
		reg.Register(NewThinkTool())

		result, err := reg.ExecuteByName(context.Background(), "think", map[string]any{
			"thought": "test",
		})
		require.NoError(t, err)
		assert.True(t, result.Success)
	})

	t.Run("execute nonexistent tool", func(t *testing.T) {
		reg := NewRegistry()
		_, err := reg.ExecuteByName(context.Background(), "nonexistent", nil)
		assert.Error(t, err)
		assert.Contains(t, err.Error(), "не найден")
	})

	t.Run("definitions for LLM", func(t *testing.T) {
		reg := NewRegistry()
		reg.Register(NewReadTool())

		defs := reg.Definitions()
		require.Len(t, defs, 1)
		assert.Equal(t, "function", defs[0].Type)
		assert.Equal(t, "read", defs[0].Function.Name)
		assert.NotEmpty(t, defs[0].Function.Description)
	})
}
