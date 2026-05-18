// Package ui — мок для тестирования компонентов, зависящих от UI.
package ui

import "context"

// MockUI — мок пользовательского интерфейса для тестов.
type MockUI struct {
	RunFn      func(ctx context.Context) error
	PrintFn    func(msg string)
	PrintRawFn func(text string)
	InputFn    func(prompt string) (string, error)
	ConfirmFn  func(prompt string) (bool, error)
	ShowDiffFn func(path string, diff string)
	CloseFn    func() error
}

// Run запускает UI. Блокируется до завершения.
func (m *MockUI) Run(ctx context.Context) error {
	if m.RunFn == nil {
		<-ctx.Done()
		return ctx.Err()
	}
	return m.RunFn(ctx)
}

// Print выводит сообщение.
func (m *MockUI) Print(msg string) {
	if m.PrintFn != nil {
		m.PrintFn(msg)
	}
}

// PrintRaw выводит текст без форматирования.
func (m *MockUI) PrintRaw(text string) {
	if m.PrintRawFn != nil {
		m.PrintRawFn(text)
	}
}

// Input запрашивает ввод у пользователя.
func (m *MockUI) Input(prompt string) (string, error) {
	if m.InputFn == nil {
		return "", nil
	}
	return m.InputFn(prompt)
}

// Confirm запрашивает подтверждение у пользователя.
func (m *MockUI) Confirm(prompt string) (bool, error) {
	if m.ConfirmFn == nil {
		return true, nil
	}
	return m.ConfirmFn(prompt)
}

// ShowDiff отображает diff для указанного файла.
func (m *MockUI) ShowDiff(path string, diff string) {
	if m.ShowDiffFn != nil {
		m.ShowDiffFn(path, diff)
	}
}

// Close закрывает UI и освобождает ресурсы.
func (m *MockUI) Close() error {
	if m.CloseFn == nil {
		return nil
	}
	return m.CloseFn()
}
