// Package permissions — система контроля доступа к инструментам.
package permissions

import "context"

// Decision — решение о разрешении выполнения инструмента.
type Decision string

const (
	Allow      Decision = "allow"
	Deny       Decision = "deny"
	AskApprove Decision = "ask"
	PlanEdit   Decision = "plan"
)

// Checker — интерфейс проверки разрешений для инструментов.
type Checker interface {
	Check(ctx context.Context, toolName string, readOnly bool, params map[string]any, planFile string) (Decision, error)
	ValidateInput(ctx context.Context, toolName string, params map[string]any) ([]string, error)
}
