package permissions

import (
	"fmt"
	"os"
	"path/filepath"

	"gopkg.in/yaml.v3"
)

type Mode string

const (
	ModeAlwaysAllow Mode = "always_allow"
	ModeAlwaysDeny  Mode = "always_deny"
	ModeAsk         Mode = "ask"
	ModePlan        Mode = "plan"
)

type Config struct {
	Mode        Mode     `yaml:"mode"`
	Rules       []Rule   `yaml:"rules"`
	AutoApprove []string `yaml:"auto_approve"`
}

type Rule struct {
	Tool     string   `yaml:"tool"`
	Action   string   `yaml:"action"`
	Paths    []string `yaml:"paths,omitempty"`
	ReadOnly *bool    `yaml:"read_only,omitempty"`
	Reason   string   `yaml:"reason,omitempty"`
}

func LoadConfig(path string) (*Config, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("permissions: read config: %w", err)
	}

	var cfg Config
	if err := yaml.Unmarshal(data, &cfg); err != nil {
		return nil, fmt.Errorf("permissions: parse config: %w", err)
	}

	if cfg.Mode == "" {
		cfg.Mode = ModeAsk
	}

	return &cfg, nil
}

func DefaultConfig() *Config {
	return &Config{
		Mode: ModeAsk,
		AutoApprove: []string{
			"read",
			"glob",
			"grep",
			"think",
		},
	}
}

func FindDefaultConfigPath() string {
	for _, p := range []string{
		".my-code/permissions.yaml",
		".my-code/permissions.yml",
	} {
		if _, err := os.Stat(p); err == nil {
			abs, _ := filepath.Abs(p)
			return abs
		}
	}

	// Проверяем рядом с бинарём
	if binDir := executableDir(); binDir != "" {
		for _, p := range []string{
			filepath.Join(binDir, ".my-code", "permissions.yaml"),
			filepath.Join(binDir, ".my-code", "permissions.yml"),
		} {
			if _, err := os.Stat(p); err == nil {
				return p
			}
		}
	}

	return ""
}

// executableDir возвращает директорию текущего исполняемого файла.
func executableDir() string {
	exe, err := os.Executable()
	if err != nil {
		return ""
	}
	return filepath.Dir(exe)
}

func (c *Config) MatchRule(toolName string, readOnly bool, params map[string]any) (*Rule, Decision) {
	for i := range c.Rules {
		rule := &c.Rules[i]

		if !matchTool(rule.Tool, toolName) {
			continue
		}

		if rule.ReadOnly != nil && *rule.ReadOnly != readOnly {
			continue
		}

		if len(rule.Paths) > 0 {
			filePath, _ := params["file_path"].(string)
			if filePath == "" {
				continue
			}
			if !matchAnyPath(rule.Paths, filePath) {
				continue
			}
		}

		var decision Decision
		switch rule.Action {
		case "allow":
			decision = Allow
		case "deny":
			decision = Deny
		case "ask":
			decision = AskApprove
		default:
			continue
		}

		return rule, decision
	}

	return nil, ""
}

func matchTool(pattern, toolName string) bool {
	if pattern == "*" {
		return true
	}
	ok, _ := filepath.Match(pattern, toolName)
	return ok
}

func matchAnyPath(patterns []string, filePath string) bool {
	for _, pattern := range patterns {
		if ok, _ := filepath.Match(pattern, filePath); ok {
			return true
		}
	}
	return false
}
