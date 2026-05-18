package tools

import (
	"context"
	"fmt"
	"os"
	"strings"
)

type EditTool struct{}

func NewEditTool() *EditTool {
	return &EditTool{}
}

func (t *EditTool) Name() string {
	return "edit"
}

func (t *EditTool) Description() string {
	return "Find and replace text in a file (single or all occurrences)."
}

func (t *EditTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{
			"file_path": map[string]interface{}{
				"type":        "string",
				"description": "Path to the file to edit",
			},
			"old_string": map[string]interface{}{
				"type":        "string",
				"description": "Text to search for",
			},
			"new_string": map[string]interface{}{
				"type":        "string",
				"description": "Text to replace with",
			},
			"replace_all": map[string]interface{}{
				"type":        "boolean",
				"description": "Replace all occurrences instead of just one",
			},
		},
		"required": []string{"file_path", "old_string", "new_string"},
	}
}

func (t *EditTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	filePath, ok := params["file_path"].(string)
	if !ok || filePath == "" {
		return &Result{Success: false, Error: "file_path is required and must be a string"}, nil
	}

	oldString, ok := params["old_string"].(string)
	if !ok || oldString == "" {
		return &Result{Success: false, Error: "old_string is required and must be a string"}, nil
	}

	newString, ok := params["new_string"].(string)
	if !ok {
		return &Result{Success: false, Error: "new_string is required and must be a string"}, nil
	}

	replaceAll := false
	if v, ok := params["replace_all"]; ok {
		if b, ok := v.(bool); ok {
			replaceAll = b
		}
	}

	data, err := os.ReadFile(filePath)
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("failed to read file: %v", err)}, nil
	}

	content := string(data)

	if !strings.Contains(content, oldString) {
		return &Result{Success: false, Error: fmt.Sprintf("old_string %q not found in file", oldString)}, nil
	}

	count := strings.Count(content, oldString)
	if count > 1 && !replaceAll {
		return &Result{Success: false, Error: fmt.Sprintf("found %d matches for old_string %q — use replace_all=true or provide more unique old_string", count, oldString)}, nil
	}

	var newContent string
	var replacementCount int
	if replaceAll {
		newContent = strings.ReplaceAll(content, oldString, newString)
		replacementCount = strings.Count(content, oldString)
	} else {
		newContent = strings.Replace(content, oldString, newString, 1)
		replacementCount = 1
	}

	if err := os.WriteFile(filePath, []byte(newContent), 0644); err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("failed to write file: %v", err)}, nil
	}

	return &Result{Success: true, Data: fmt.Sprintf("Replaced %d occurrence(s) in %s", replacementCount, filePath)}, nil
}

func (t *EditTool) IsReadOnly() bool {
	return false
}
