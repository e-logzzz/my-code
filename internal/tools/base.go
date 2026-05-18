// Package tools — реестр инструментов агента.
package tools

import "context"

// Tool — интерфейс инструмента агента.
type Tool interface {
	Name() string
	Description() string
	Parameters() map[string]interface{}
	Execute(ctx context.Context, params map[string]any) (*Result, error)
	IsReadOnly() bool
}

// Result — результат выполнения инструмента.
type Result struct {
	Success bool   `json:"success"`
	Data    string `json:"data,omitempty"`
	Error   string `json:"error,omitempty"`
}
