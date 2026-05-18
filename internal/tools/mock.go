// Package tools — мок для тестирования компонентов, зависящих от Tool.
package tools

import "context"

// MockTool — мок инструмента для тестов.
type MockTool struct {
	NameFn        func() string
	DescriptionFn func() string
	ParametersFn  func() map[string]interface{}
	ExecuteFn     func(ctx context.Context, params map[string]any) (*Result, error)
	IsReadOnlyFn  func() bool
}

// Name возвращает имя инструмента.
func (m *MockTool) Name() string {
	if m.NameFn == nil {
		return "mock-tool"
	}
	return m.NameFn()
}

// Description возвращает описание инструмента.
func (m *MockTool) Description() string {
	if m.DescriptionFn == nil {
		return "Mock tool for testing"
	}
	return m.DescriptionFn()
}

// Parameters возвращает схему параметров инструмента.
func (m *MockTool) Parameters() map[string]interface{} {
	if m.ParametersFn == nil {
		return map[string]interface{}{}
	}
	return m.ParametersFn()
}

// Execute выполняет инструмент с указанными параметрами.
func (m *MockTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	if m.ExecuteFn == nil {
		return &Result{Success: true, Data: "mock execution"}, nil
	}
	return m.ExecuteFn(ctx, params)
}

// IsReadOnly возвращает true, если инструмент только для чтения.
func (m *MockTool) IsReadOnly() bool {
	if m.IsReadOnlyFn == nil {
		return false
	}
	return m.IsReadOnlyFn()
}
