package permissions

import (
	"context"
	"fmt"
	"log"
	"os"
	"strings"

	"my-code/internal/python"
)

type RealPermissions struct {
	mode     Mode
	config   *Config
	pyClient *python.Client
}

func NewRealPermissions(mode Mode, configPath string, pyClient *python.Client) (*RealPermissions, error) {
	cfg := DefaultConfig()

	// Если явный путь не указан — ищем через FindDefaultConfigPath
	configPathToTry := configPath
	if configPathToTry == "" {
		configPathToTry = FindDefaultConfigPath()
	}

	// Если явный путь указан, но файла нет — пробуем fallback
	if configPathToTry != "" {
		if _, statErr := os.Stat(configPathToTry); statErr == nil {
			loaded, err := LoadConfig(configPathToTry)
			if err != nil {
				return nil, fmt.Errorf("permissions: load config: %w", err)
			}
			cfg = loaded
		} else if configPath != "" {
			// Явный путь не существует — пробуем fallback через FindDefaultConfigPath
			log.Printf("permissions: config not found at %s, trying defaults", configPathToTry)
			if fallback := FindDefaultConfigPath(); fallback != "" {
				loaded, err := LoadConfig(fallback)
				if err == nil {
					cfg = loaded
					configPathToTry = fallback
				}
			}
		} else {
			log.Printf("permissions: config not found at %s, using defaults", configPathToTry)
		}
	}

	if mode == "" {
		mode = cfg.Mode
	}

	return &RealPermissions{
		mode:     mode,
		config:   cfg,
		pyClient: pyClient,
	}, nil
}

func (p *RealPermissions) Check(ctx context.Context, toolName string, readOnly bool, params map[string]any, planFile string) (Decision, error) {
	if p.isAutoApproved(toolName) {
		return Allow, nil
	}

	if rule, decision := p.config.MatchRule(toolName, readOnly, params); rule != nil {
		return decision, nil
	}

	if readOnly {
		return Allow, nil
	}

	return p.defaultDecision(toolName, planFile), nil
}

func (p *RealPermissions) ValidateInput(ctx context.Context, toolName string, params map[string]any) ([]string, error) {
	var problems []string

	switch toolName {
	case "read":
		problems = validateReadParams(params)
	case "write":
		problems = validateWriteParams(params)
	case "edit":
		problems = validateEditParams(params)
	case "bash":
		problems = validateBashParams(params)
	}

	if p.pyClient != nil {
		pyProblems, err := p.pyClient.PermissionsValidateInput(ctx, toolName, params)
		if err != nil {
			return nil, fmt.Errorf("permissions: python validation: %w", err)
		}
		problems = append(problems, pyProblems...)
	}

	return problems, nil
}

func (p *RealPermissions) isAutoApproved(toolName string) bool {
	for _, name := range p.config.AutoApprove {
		if strings.EqualFold(name, toolName) {
			return true
		}
	}
	return false
}

func (p *RealPermissions) defaultDecision(toolName string, planFile string) Decision {
	switch p.mode {
	case ModeAlwaysDeny:
		return Deny
	case ModeAlwaysAllow:
		return Allow
	case ModeAsk:
		return AskApprove
	case ModePlan:
		if planFile != "" {
			return Allow
		}
		return PlanEdit
	default:
		return AskApprove
	}
}
