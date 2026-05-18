// Package permissions — мок для тестирования компонентов, зависящих от Checker.
package permissions

import "context"

// MockChecker — мок системы проверки разрешений для тестов.
type MockChecker struct {
	CheckFn         func(ctx context.Context, toolName string, readOnly bool, params map[string]any, planFile string) (Decision, error)
	ValidateInputFn func(ctx context.Context, toolName string, params map[string]any) ([]string, error)
}

// Check проверяет разрешение на выполнение инструмента.
func (m *MockChecker) Check(ctx context.Context, toolName string, readOnly bool, params map[string]any, planFile string) (Decision, error) {
	if m.CheckFn == nil {
		return Allow, nil
	}
	return m.CheckFn(ctx, toolName, readOnly, params, planFile)
}

// ValidateInput проверяет входные параметры инструмента.
func (m *MockChecker) ValidateInput(ctx context.Context, toolName string, params map[string]any) ([]string, error) {
	if m.ValidateInputFn == nil {
		return nil, nil
	}
	return m.ValidateInputFn(ctx, toolName, params)
}
