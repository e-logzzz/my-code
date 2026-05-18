package tools

import (
	"context"
	"fmt"
	"os"
	"strings"
)

type ReadTool struct{}

func NewReadTool() *ReadTool {
	return &ReadTool{}
}

func (t *ReadTool) Name() string {
	return "read"
}

func (t *ReadTool) Description() string {
	return "Read the contents of a file with optional offset and line limit."
}

func (t *ReadTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{
			"file_path": map[string]interface{}{
				"type":        "string",
				"description": "Path to the file to read",
			},
			"offset": map[string]interface{}{
				"type":        "integer",
				"description": "Line number to start reading from (1-indexed, default 1)",
			},
			"limit": map[string]interface{}{
				"type":        "integer",
				"description": "Maximum number of lines to read (default all)",
			},
		},
		"required": []string{"file_path"},
	}
}

func (t *ReadTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	filePath, ok := params["file_path"].(string)
	if !ok || filePath == "" {
		return &Result{Success: false, Error: "file_path is required and must be a string"}, nil
	}

	data, err := os.ReadFile(filePath)
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("failed to read file: %v", err)}, nil
	}

	content := string(data)

	offset := 0
	if v, ok := params["offset"]; ok {
		if f, ok := toFloat64(v); ok {
			offset = int(f)
		}
	}

	limit := 0
	if v, ok := params["limit"]; ok {
		if f, ok := toFloat64(v); ok {
			limit = int(f)
		}
	}

	if offset > 0 || limit > 0 {
		lines := strings.Split(content, "\n")
		if offset < 1 {
			offset = 1
		}
		start := offset - 1
		if start >= len(lines) {
			return &Result{Success: false, Error: fmt.Sprintf("offset %d exceeds file length (%d lines)", offset, len(lines))}, nil
		}
		end := len(lines)
		if limit > 0 && start+limit < end {
			end = start + limit
		}
		content = strings.Join(lines[start:end], "\n")
	}

	return &Result{Success: true, Data: content}, nil
}

func (t *ReadTool) IsReadOnly() bool {
	return true
}

func toFloat64(v interface{}) (float64, bool) {
	switch val := v.(type) {
	case float64:
		return val, true
	case int:
		return float64(val), true
	case int64:
		return float64(val), true
	default:
		return 0, false
	}
}
