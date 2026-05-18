package ast

import (
	"path/filepath"
	"runtime"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestAnalyzeRealProject(t *testing.T) {
	_, filename, _, _ := runtime.Caller(0)
	dir := filepath.Dir(filename)
	results, err := AnalyzeDir(dir)
	require.NoError(t, err)
	assert.GreaterOrEqual(t, len(results), 1)

	found := false
	for _, r := range results {
		for _, f := range r.Functions {
			if f.Name == "AnalyzeFile" {
				found = true
			}
		}
	}
	assert.True(t, found, "должен найти AnalyzeFile")
}

func TestASTOutputFormat(t *testing.T) {
	_, filename, _, _ := runtime.Caller(0)
	dir := filepath.Dir(filename)
	result, err := AnalyzeFile(filepath.Join(dir, "analyzer.go"))
	require.NoError(t, err)

	assert.NotEmpty(t, result.FilePath)
	assert.Greater(t, len(result.Functions), 0)
	assert.Greater(t, len(result.Structs), 0)
	assert.Greater(t, len(result.Imports), 0)
	assert.Greater(t, result.Lines, 0)
}

func TestAnalyzeNonExistentFile(t *testing.T) {
	_, err := AnalyzeFile("/nonexistent/file.go")
	assert.Error(t, err)
}

func TestComplexityCalculation(t *testing.T) {
	_, filename, _, _ := runtime.Caller(0)
	dir := filepath.Dir(filename)
	result, err := AnalyzeFile(filepath.Join(dir, "complexity.go"))
	require.NoError(t, err)

	for _, f := range result.Functions {
		if f.Name == "CalculateComplexity" {
			assert.GreaterOrEqual(t, f.Complexity, 1)
		}
	}
}
