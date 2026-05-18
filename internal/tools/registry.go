// Package tools — реестр инструментов агента.
package tools

import (
	"context"
	"fmt"
)

// Registry — реестр инструментов.
type Registry struct {
	tools map[string]Tool
}

// NewRegistry создаёт новый реестр.
func NewRegistry() *Registry {
	return &Registry{tools: make(map[string]Tool)}
}

// Register регистрирует инструмент.
func (r *Registry) Register(t Tool) {
	r.tools[t.Name()] = t
}

// Get возвращает инструмент по имени.
func (r *Registry) Get(name string) (Tool, bool) {
	t, ok := r.tools[name]
	return t, ok
}

// List возвращает все зарегистрированные инструменты.
func (r *Registry) List() []Tool {
	result := make([]Tool, 0, len(r.tools))
	for _, t := range r.tools {
		result = append(result, t)
	}
	return result
}

// Count возвращает количество зарегистрированных инструментов.
func (r *Registry) Count() int {
	return len(r.tools)
}

// ExecuteByName выполняет инструмент по имени.
func (r *Registry) ExecuteByName(ctx context.Context, name string, params map[string]any) (*Result, error) {
	tool, ok := r.tools[name]
	if !ok {
		return nil, fmt.Errorf("tools: инструмент %q не найден", name)
	}
	return tool.Execute(ctx, params)
}

// Definitions возвращает список инструментов в формате ToolDef для LLM.
func (r *Registry) Definitions() []ToolDef {
	defs := make([]ToolDef, 0, len(r.tools))
	for _, t := range r.tools {
		defs = append(defs, ToolDef{
			Type: "function",
			Function: FunctionDef{
				Name:        t.Name(),
				Description: t.Description(),
				Parameters:  t.Parameters(),
			},
		})
	}
	return defs
}

// ToolDef — описание инструмента для LLM.
type ToolDef struct {
	Type     string      `json:"type"`
	Function FunctionDef `json:"function"`
}

// FunctionDef — описание функции для LLM.
type FunctionDef struct {
	Name        string      `json:"name"`
	Description string      `json:"description"`
	Parameters  interface{} `json:"parameters"`
}
