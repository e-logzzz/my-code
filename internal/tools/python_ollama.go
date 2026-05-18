package tools

import (
	"context"
	"fmt"
	"strings"

	"my-code/internal/python"
)

type OllamaCheckTool struct {
	py *python.Client
}

func NewOllamaCheckTool(py *python.Client) *OllamaCheckTool {
	return &OllamaCheckTool{py: py}
}

func (t *OllamaCheckTool) Name() string {
	return "ollama_check"
}

func (t *OllamaCheckTool) Description() string {
	return "Check if the Ollama server is running and accessible."
}

func (t *OllamaCheckTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{
			"base_url": map[string]interface{}{
				"type":        "string",
				"description": "Ollama server base URL (default: http://localhost:11434)",
			},
		},
		"required": []string{},
	}
}

func (t *OllamaCheckTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	if t.py == nil {
		return &Result{Success: false, Error: "Python sidecar not available"}, nil
	}

	baseURL := "http://localhost:11434"
	if v, ok := params["base_url"]; ok {
		if s, ok := v.(string); ok && s != "" {
			baseURL = s
		}
	}

	running, err := t.py.OllamaCheckRunning(ctx, baseURL)
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("failed to check Ollama: %v", err)}, nil
	}

	if running {
		return &Result{Success: true, Data: "Ollama is running"}, nil
	}
	return &Result{Success: true, Data: "Ollama is not running"}, nil
}

func (t *OllamaCheckTool) IsReadOnly() bool {
	return true
}

type OllamaModelsTool struct {
	py *python.Client
}

func NewOllamaModelsTool(py *python.Client) *OllamaModelsTool {
	return &OllamaModelsTool{py: py}
}

func (t *OllamaModelsTool) Name() string {
	return "ollama_models"
}

func (t *OllamaModelsTool) Description() string {
	return "List available Ollama models."
}

func (t *OllamaModelsTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{
			"base_url": map[string]interface{}{
				"type":        "string",
				"description": "Ollama server base URL (default: http://localhost:11434)",
			},
		},
		"required": []string{},
	}
}

func (t *OllamaModelsTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	if t.py == nil {
		return &Result{Success: false, Error: "Python sidecar not available"}, nil
	}

	baseURL := "http://localhost:11434"
	if v, ok := params["base_url"]; ok {
		if s, ok := v.(string); ok && s != "" {
			baseURL = s
		}
	}

	models, err := t.py.OllamaGetModels(ctx, baseURL)
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("failed to list Ollama models: %v", err)}, nil
	}

	if len(models) == 0 {
		return &Result{Success: true, Data: "No models found"}, nil
	}

	return &Result{Success: true, Data: fmt.Sprintf("Available models:\n  %s", strings.Join(models, "\n  "))}, nil
}

func (t *OllamaModelsTool) IsReadOnly() bool {
	return true
}
