package tools

import (
	"context"
	"fmt"

	"my-code/internal/python"
)

type SecurityScanTool struct {
	py *python.Client
}

func NewSecurityScanTool(py *python.Client) *SecurityScanTool {
	return &SecurityScanTool{py: py}
}

func (t *SecurityScanTool) Name() string {
	return "security_scan"
}

func (t *SecurityScanTool) Description() string {
	return "Scan text for security threats such as secrets, API keys, or dangerous patterns."
}

func (t *SecurityScanTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{
			"text": map[string]interface{}{
				"type":        "string",
				"description": "The text content to scan",
			},
			"source_name": map[string]interface{}{
				"type":        "string",
				"description": "Optional name describing the source of the text",
			},
		},
		"required": []string{"text"},
	}
}

func (t *SecurityScanTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	if t.py == nil {
		return &Result{Success: false, Error: "Python sidecar not available"}, nil
	}

	text, ok := params["text"].(string)
	if !ok || text == "" {
		return &Result{Success: false, Error: "text is required and must be a string"}, nil
	}

	sourceName := ""
	if v, ok := params["source_name"]; ok {
		if s, ok := v.(string); ok {
			sourceName = s
		}
	}

	result, err := t.py.SecurityScanText(ctx, text, sourceName)
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("security scan failed: %v", err)}, nil
	}

	if result == nil {
		return &Result{Success: true, Data: "No security threats detected"}, nil
	}

	return &Result{Success: true, Data: fmt.Sprintf("Security threats found:\n%s", *result)}, nil
}

func (t *SecurityScanTool) IsReadOnly() bool {
	return true
}
