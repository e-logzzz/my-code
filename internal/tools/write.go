package tools

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
)

type WriteTool struct{}

func NewWriteTool() *WriteTool {
	return &WriteTool{}
}

func (t *WriteTool) Name() string {
	return "write"
}

func (t *WriteTool) Description() string {
	return "Write content to a file, creating parent directories if needed."
}

func (t *WriteTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{
			"file_path": map[string]interface{}{
				"type":        "string",
				"description": "Path to the file to write",
			},
			"content": map[string]interface{}{
				"type":        "string",
				"description": "Content to write to the file",
			},
		},
		"required": []string{"file_path", "content"},
	}
}

func (t *WriteTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	filePath, ok := params["file_path"].(string)
	if !ok || filePath == "" {
		return &Result{Success: false, Error: "file_path is required and must be a string"}, nil
	}

	content, ok := params["content"].(string)
	if !ok {
		return &Result{Success: false, Error: "content is required and must be a string"}, nil
	}

	dir := filepath.Dir(filePath)
	if err := os.MkdirAll(dir, 0755); err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("failed to create directories: %v", err)}, nil
	}

	if err := os.WriteFile(filePath, []byte(content), 0644); err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("failed to write file: %v", err)}, nil
	}

	return &Result{Success: true, Data: fmt.Sprintf("Written %d bytes to %s", len(content), filePath)}, nil
}

func (t *WriteTool) IsReadOnly() bool {
	return false
}
