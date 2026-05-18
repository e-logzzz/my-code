package tools

import (
	"context"
	"encoding/json"
	"fmt"

	"my-code/internal/python"
)

type ASTAnalyzeTool struct {
	py *python.Client
}

func NewASTAnalyzeTool(py *python.Client) *ASTAnalyzeTool {
	return &ASTAnalyzeTool{py: py}
}

func (t *ASTAnalyzeTool) Name() string {
	return "ast_analyze"
}

func (t *ASTAnalyzeTool) Description() string {
	return "Analyze file structure using Python AST parser."
}

func (t *ASTAnalyzeTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{
			"file_path": map[string]interface{}{
				"type":        "string",
				"description": "Path to the file to analyze",
			},
		},
		"required": []string{"file_path"},
	}
}

func (t *ASTAnalyzeTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	if t.py == nil {
		return &Result{Success: false, Error: "Python sidecar not available"}, nil
	}

	filePath, ok := params["file_path"].(string)
	if !ok || filePath == "" {
		return &Result{Success: false, Error: "file_path is required and must be a string"}, nil
	}

	result, err := t.py.AnalyzeAST(ctx, filePath)
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("AST analysis failed: %v", err)}, nil
	}

	data, err := json.MarshalIndent(result.Raw, "", "  ")
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("failed to format AST result: %v", err)}, nil
	}

	return &Result{Success: true, Data: string(data)}, nil
}

func (t *ASTAnalyzeTool) IsReadOnly() bool {
	return true
}
