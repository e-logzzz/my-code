// Package ui — интерфейс пользовательского интерфейса ассистента.
package ui

import "context"

// UI — интерфейс пользовательского интерфейса.
type UI interface {
	Run(ctx context.Context) error
	Print(msg string)
	PrintRaw(text string)
	Input(prompt string) (string, error)
	Confirm(prompt string) (bool, error)
	ShowDiff(path string, diff string)
	Close() error
}

// AgentBridge — интерфейс для связи TUI с Agent Loop.
type AgentBridge interface {
	HandleUserInput(ctx context.Context, input string, onToken func(string)) error
	Reset()
}
