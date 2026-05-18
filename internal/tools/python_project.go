package tools

import (
	"context"
	"fmt"

	"my-code/internal/python"
)

type ProjectContextTool struct {
	py *python.Client
}

func NewProjectContextTool(py *python.Client) *ProjectContextTool {
	return &ProjectContextTool{py: py}
}

func (t *ProjectContextTool) Name() string {
	return "project_context"
}

func (t *ProjectContextTool) Description() string {
	return "Find and return relevant project context files."
}

func (t *ProjectContextTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{
			"query": map[string]interface{}{
				"type":        "string",
				"description": "Optional search query to filter context",
			},
			"max_size": map[string]interface{}{
				"type":        "integer",
				"description": "Maximum size of context in bytes (default 5000)",
			},
		},
		"required": []string{},
	}
}

func (t *ProjectContextTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	if t.py == nil {
		return &Result{Success: false, Error: "Python sidecar not available"}, nil
	}

	maxSize := 5000
	if v, ok := params["max_size"]; ok {
		if f, ok := toFloat64(v); ok {
			maxSize = int(f)
		}
	}

	if maxSize <= 0 {
		maxSize = 5000
	}

	result, err := t.py.ProjectContextFind(ctx, maxSize)
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("failed to find project context: %v", err)}, nil
	}

	if result == nil {
		return &Result{Success: true, Data: "No project context found"}, nil
	}

	text := fmt.Sprintf("File: %s\nSize: %d bytes\n\n%s", result.FilePath, result.Size, result.Content)
	if len(text) > maxSize {
		text = text[:maxSize]
	}

	return &Result{Success: true, Data: text}, nil
}

func (t *ProjectContextTool) IsReadOnly() bool {
	return true
}
