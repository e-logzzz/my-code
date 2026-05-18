package ast

import (
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestAnalyzeFile(t *testing.T) {
	_, filename, _, _ := runtime.Caller(0)
	dir := filepath.Dir(filename)
	path := filepath.Join(dir, "analyzer.go")

	info, err := AnalyzeFile(path)
	require.NoError(t, err)
	require.NotNil(t, info)

	assert.Equal(t, path, info.FilePath)
	assert.True(t, info.Lines > 0)

	funcNames := make(map[string]bool)
	for _, f := range info.Functions {
		funcNames[f.Name] = true
	}
	assert.True(t, funcNames["AnalyzeFile"])
	assert.True(t, funcNames["AnalyzeDir"])
	assert.True(t, funcNames["extractFunction"])

	assert.True(t, len(info.Structs) > 0)
	structNames := make(map[string]bool)
	for _, s := range info.Structs {
		structNames[s.Name] = true
	}
	assert.True(t, structNames["FileInfo"])

	assert.True(t, len(info.Imports) > 0)
	assert.Contains(t, info.Imports, "go/ast")
	assert.Contains(t, info.Imports, "go/parser")

	assert.Empty(t, info.Interfaces)
}

func TestAnalyzeDir(t *testing.T) {
	_, filename, _, _ := runtime.Caller(0)
	dir := filepath.Dir(filename)

	results, err := AnalyzeDir(dir)
	require.NoError(t, err)

	assert.GreaterOrEqual(t, len(results), 3)

	fileNames := make(map[string]bool)
	for _, r := range results {
		base := filepath.Base(r.FilePath)
		fileNames[base] = true
	}
	assert.True(t, fileNames["analyzer.go"])
	assert.True(t, fileNames["types.go"])
	assert.True(t, fileNames["complexity.go"])
}

func TestCalculateComplexity(t *testing.T) {
	tests := []struct {
		name     string
		source   string
		expected int
	}{
		{
			name: "simple function",
			source: `package main
func simple() {}`,
			expected: 1,
		},
		{
			name: "function with if",
			source: `package main
func withIf(x int) int {
	if x > 0 {
		return 1
	}
	return 0
}`,
			expected: 2,
		},
		{
			name: "function with if and for",
			source: `package main
func withIfAndFor(items []int) {
	for _, x := range items {
		if x > 0 {
			break
		}
	}
}`,
			expected: 3,
		},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			f, err := os.CreateTemp(t.TempDir(), "*.go")
			require.NoError(t, err)
			_, err = f.WriteString(tt.source)
			require.NoError(t, err)
			f.Close()

			info, err := AnalyzeFile(f.Name())
			require.NoError(t, err)
			require.Len(t, info.Functions, 1)
			assert.Equal(t, tt.expected, info.Functions[0].Complexity)
		})
	}
}

func TestEmptyFile(t *testing.T) {
	f, err := os.CreateTemp(t.TempDir(), "*.go")
	require.NoError(t, err)
	f.Close()

	info, err := AnalyzeFile(f.Name())
	require.NoError(t, err)
	require.NotNil(t, info)

	assert.Empty(t, info.Functions)
	assert.Empty(t, info.Structs)
	assert.Empty(t, info.Interfaces)
	assert.Empty(t, info.Imports)
	assert.Equal(t, 0, info.Lines)
}

func TestNonGoFile(t *testing.T) {
	f, err := os.CreateTemp(t.TempDir(), "*.py")
	require.NoError(t, err)
	_, err = f.WriteString("def foo():\n    pass\n")
	require.NoError(t, err)
	f.Close()

	info, err := AnalyzeFile(f.Name())
	require.Error(t, err)
	assert.Nil(t, info)
	assert.True(t, strings.Contains(err.Error(), "not a Go file"))
}
