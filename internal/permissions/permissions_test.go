package permissions

import (
	"context"
	"os"
	"path/filepath"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestAlwaysAllow(t *testing.T) {
	p := testPermissions(t, ModeAlwaysAllow, nil)

	ctx := context.Background()

	t.Run("write tool returns Allow", func(t *testing.T) {
		dec, err := p.Check(ctx, "write", false, nil, "")
		require.NoError(t, err)
		assert.Equal(t, Allow, dec)
	})

	t.Run("read-only tool returns Allow", func(t *testing.T) {
		dec, err := p.Check(ctx, "read", true, nil, "")
		require.NoError(t, err)
		assert.Equal(t, Allow, dec)
	})

	t.Run("auto-approved tool returns Allow", func(t *testing.T) {
		dec, err := p.Check(ctx, "grep", false, nil, "")
		require.NoError(t, err)
		assert.Equal(t, Allow, dec)
	})
}

func TestAlwaysDeny(t *testing.T) {
	p := testPermissions(t, ModeAlwaysDeny, nil)

	ctx := context.Background()

	t.Run("write tool returns Deny", func(t *testing.T) {
		dec, err := p.Check(ctx, "write", false, nil, "")
		require.NoError(t, err)
		assert.Equal(t, Deny, dec)
	})

	t.Run("read-only tool returns Allow", func(t *testing.T) {
		dec, err := p.Check(ctx, "read", true, nil, "")
		require.NoError(t, err)
		assert.Equal(t, Allow, dec)
	})

	t.Run("auto-approved tool returns Allow even in deny mode", func(t *testing.T) {
		dec, err := p.Check(ctx, "read", false, nil, "")
		require.NoError(t, err)
		assert.Equal(t, Allow, dec)
	})
}

func TestAskMode(t *testing.T) {
	p := testPermissions(t, ModeAsk, nil)

	ctx := context.Background()

	t.Run("write tool returns AskApprove", func(t *testing.T) {
		dec, err := p.Check(ctx, "write", false, nil, "")
		require.NoError(t, err)
		assert.Equal(t, AskApprove, dec)
	})

	t.Run("read-only tool returns Allow", func(t *testing.T) {
		dec, err := p.Check(ctx, "read", true, nil, "")
		require.NoError(t, err)
		assert.Equal(t, Allow, dec)
	})
}

func TestPlanMode(t *testing.T) {
	p := testPermissions(t, ModePlan, nil)

	ctx := context.Background()

	t.Run("write tool without planFile returns PlanEdit", func(t *testing.T) {
		dec, err := p.Check(ctx, "write", false, nil, "")
		require.NoError(t, err)
		assert.Equal(t, PlanEdit, dec)
	})

	t.Run("write tool with planFile returns Allow", func(t *testing.T) {
		dec, err := p.Check(ctx, "write", false, nil, "plan.md")
		require.NoError(t, err)
		assert.Equal(t, Allow, dec)
	})

	t.Run("read-only tool returns Allow in plan mode", func(t *testing.T) {
		dec, err := p.Check(ctx, "read", true, nil, "")
		require.NoError(t, err)
		assert.Equal(t, Allow, dec)
	})
}

func TestRuleMatching(t *testing.T) {
	ctx := context.Background()

	t.Run("explicit deny rule for bash", func(t *testing.T) {
		cfg := &Config{
			Mode: ModeAsk,
			Rules: []Rule{
				{Tool: "bash", Action: "deny", Reason: "disabled"},
			},
			AutoApprove: []string{"read", "glob", "grep", "think"},
		}
		p := &RealPermissions{mode: ModeAsk, config: cfg}

		dec, err := p.Check(ctx, "bash", false, nil, "")
		require.NoError(t, err)
		assert.Equal(t, Deny, dec)
	})

	t.Run("allow rule with path matching", func(t *testing.T) {
		cfg := &Config{
			Mode: ModeAsk,
			Rules: []Rule{
				{Tool: "write", Action: "allow", Paths: []string{"src/**", "*.py"}},
			},
			AutoApprove: []string{"read", "glob", "grep", "think"},
		}
		p := &RealPermissions{mode: ModeAsk, config: cfg}

		dec, err := p.Check(ctx, "write", false, map[string]any{"file_path": "src/main.go"}, "")
		require.NoError(t, err)
		assert.Equal(t, Allow, dec)
	})

	t.Run("rule with non-matching path falls through to mode default", func(t *testing.T) {
		cfg := &Config{
			Mode: ModeAsk,
			Rules: []Rule{
				{Tool: "write", Action: "allow", Paths: []string{"src/**"}},
			},
			AutoApprove: []string{"read", "glob", "grep", "think"},
		}
		p := &RealPermissions{mode: ModeAsk, config: cfg}

		dec, err := p.Check(ctx, "write", false, map[string]any{"file_path": "internal/db.go"}, "")
		require.NoError(t, err)
		assert.Equal(t, AskApprove, dec)
	})

	t.Run("wildcard tool rule", func(t *testing.T) {
		cfg := &Config{
			Mode: ModeAsk,
			Rules: []Rule{
				{Tool: "*", Action: "allow", ReadOnly: boolPtr(true)},
			},
			AutoApprove: []string{"read", "glob", "grep", "think"},
		}
		p := &RealPermissions{mode: ModeAsk, config: cfg}

		dec, err := p.Check(ctx, "read", true, nil, "")
		require.NoError(t, err)
		assert.Equal(t, Allow, dec)
	})
}

func TestAutoApprove(t *testing.T) {
	p := testPermissions(t, ModeAlwaysDeny, nil)

	ctx := context.Background()

	t.Run("read is auto-approved even in deny mode", func(t *testing.T) {
		dec, err := p.Check(ctx, "read", false, nil, "")
		require.NoError(t, err)
		assert.Equal(t, Allow, dec)
	})

	t.Run("glob is auto-approved", func(t *testing.T) {
		dec, err := p.Check(ctx, "glob", false, nil, "")
		require.NoError(t, err)
		assert.Equal(t, Allow, dec)
	})

	t.Run("unknown tool is denied in deny mode", func(t *testing.T) {
		dec, err := p.Check(ctx, "bash", false, nil, "")
		require.NoError(t, err)
		assert.Equal(t, Deny, dec)
	})
}

func TestValidateInput(t *testing.T) {
	p := testPermissions(t, ModeAsk, nil)
	ctx := context.Background()

	t.Run("read with valid params", func(t *testing.T) {
		problems, err := p.ValidateInput(ctx, "read", map[string]any{
			"file_path": "main.go",
		})
		require.NoError(t, err)
		assert.Empty(t, problems)
	})

	t.Run("read with empty file_path", func(t *testing.T) {
		problems, err := p.ValidateInput(ctx, "read", map[string]any{})
		require.NoError(t, err)
		assert.Contains(t, problems, "file_path is required")
	})

	t.Run("read with path traversal", func(t *testing.T) {
		problems, err := p.ValidateInput(ctx, "read", map[string]any{
			"file_path": "../../etc/passwd",
		})
		require.NoError(t, err)
		assert.Contains(t, problems, "file_path must not contain '..'")
	})

	t.Run("write with valid params", func(t *testing.T) {
		problems, err := p.ValidateInput(ctx, "write", map[string]any{
			"file_path": "src/main.go",
			"content":   "package main",
		})
		require.NoError(t, err)
		assert.Empty(t, problems)
	})

	t.Run("write with empty content", func(t *testing.T) {
		problems, err := p.ValidateInput(ctx, "write", map[string]any{
			"file_path": "main.go",
		})
		require.NoError(t, err)
		assert.Contains(t, problems, "content is required")
	})

	t.Run("write with path traversal", func(t *testing.T) {
		problems, err := p.ValidateInput(ctx, "write", map[string]any{
			"file_path": "../outside/main.go",
			"content":   "test",
		})
		require.NoError(t, err)
		assert.Contains(t, problems, "file_path must not contain '..'")
	})

	t.Run("bash with valid command", func(t *testing.T) {
		problems, err := p.ValidateInput(ctx, "bash", map[string]any{
			"command": "ls -la",
		})
		require.NoError(t, err)
		assert.Empty(t, problems)
	})

	t.Run("bash with empty command", func(t *testing.T) {
		problems, err := p.ValidateInput(ctx, "bash", map[string]any{})
		require.NoError(t, err)
		assert.Contains(t, problems, "command is required")
	})

	t.Run("bash with dangerous command", func(t *testing.T) {
		problems, err := p.ValidateInput(ctx, "bash", map[string]any{
			"command": "rm -rf /",
		})
		require.NoError(t, err)
		assert.Contains(t, problems, "command is potentially dangerous and has been blocked")
	})

	t.Run("edit with path traversal", func(t *testing.T) {
		problems, err := p.ValidateInput(ctx, "edit", map[string]any{
			"file_path": "../../outside/file.go",
		})
		require.NoError(t, err)
		assert.Contains(t, problems, "file_path must not contain '..'")
	})

	t.Run("unknown tool returns no problems", func(t *testing.T) {
		problems, err := p.ValidateInput(ctx, "unknown_tool", map[string]any{})
		require.NoError(t, err)
		assert.Empty(t, problems)
	})
}

func TestLoadConfig(t *testing.T) {
	t.Run("load valid yaml", func(t *testing.T) {
		dir := t.TempDir()
		path := filepath.Join(dir, "permissions.yaml")
		yamlContent := `
mode: ask
rules:
  - tool: bash
    action: deny
    reason: "Security"
  - tool: write
    action: allow
    paths:
      - "src/**"
auto_approve:
  - "read"
  - "grep"
`
		err := os.WriteFile(path, []byte(yamlContent), 0644)
		require.NoError(t, err)

		cfg, err := LoadConfig(path)
		require.NoError(t, err)
		assert.Equal(t, Mode("ask"), cfg.Mode)
		require.Len(t, cfg.Rules, 2)
		assert.Equal(t, "bash", cfg.Rules[0].Tool)
		assert.Equal(t, "deny", cfg.Rules[0].Action)
		assert.Equal(t, "Security", cfg.Rules[0].Reason)
		assert.Equal(t, "write", cfg.Rules[1].Tool)
		assert.Equal(t, "allow", cfg.Rules[1].Action)
		assert.Equal(t, []string{"src/**"}, cfg.Rules[1].Paths)
		assert.Equal(t, []string{"read", "grep"}, cfg.AutoApprove)
	})

	t.Run("file not found", func(t *testing.T) {
		_, err := LoadConfig("/nonexistent/path.yaml")
		require.Error(t, err)
	})

	t.Run("empty mode defaults to ask", func(t *testing.T) {
		dir := t.TempDir()
		path := filepath.Join(dir, "permissions.yaml")
		err := os.WriteFile(path, []byte("rules: []\n"), 0644)
		require.NoError(t, err)

		cfg, err := LoadConfig(path)
		require.NoError(t, err)
		assert.Equal(t, Mode("ask"), cfg.Mode)
	})
}

func TestDefaultConfig(t *testing.T) {
	cfg := DefaultConfig()
	assert.Equal(t, ModeAsk, cfg.Mode)
	assert.Equal(t, []string{"read", "glob", "grep", "think"}, cfg.AutoApprove)
	assert.Empty(t, cfg.Rules)
}

func TestMatchRule(t *testing.T) {
	t.Run("match by tool name", func(t *testing.T) {
		cfg := &Config{
			Rules: []Rule{
				{Tool: "bash", Action: "deny"},
			},
		}
		rule, dec := cfg.MatchRule("bash", false, nil)
		require.NotNil(t, rule)
		assert.Equal(t, Deny, dec)
	})

	t.Run("no match for different tool", func(t *testing.T) {
		cfg := &Config{
			Rules: []Rule{
				{Tool: "bash", Action: "deny"},
			},
		}
		rule, dec := cfg.MatchRule("write", false, nil)
		assert.Nil(t, rule)
		assert.Empty(t, dec)
	})

	t.Run("match read_only rule", func(t *testing.T) {
		cfg := &Config{
			Rules: []Rule{
				{Tool: "*", Action: "allow", ReadOnly: boolPtr(true)},
			},
		}
		rule, dec := cfg.MatchRule("read", true, nil)
		require.NotNil(t, rule)
		assert.Equal(t, Allow, dec)
	})

	t.Run("skip read_only rule for write tool", func(t *testing.T) {
		cfg := &Config{
			Rules: []Rule{
				{Tool: "*", Action: "allow", ReadOnly: boolPtr(true)},
			},
		}
		rule, dec := cfg.MatchRule("write", false, nil)
		assert.Nil(t, rule)
		assert.Empty(t, dec)
	})

	t.Run("match path rule", func(t *testing.T) {
		cfg := &Config{
			Rules: []Rule{
				{Tool: "write", Action: "allow", Paths: []string{"src/**"}},
			},
		}
		rule, dec := cfg.MatchRule("write", false, map[string]any{"file_path": "src/main.go"})
		require.NotNil(t, rule)
		assert.Equal(t, Allow, dec)
	})

	t.Run("skip path rule when path doesn't match", func(t *testing.T) {
		cfg := &Config{
			Rules: []Rule{
				{Tool: "write", Action: "allow", Paths: []string{"src/**"}},
			},
		}
		rule, dec := cfg.MatchRule("write", false, map[string]any{"file_path": "internal/db.go"})
		assert.Nil(t, rule)
		assert.Empty(t, dec)
	})
}

func TestNewRealPermissions(t *testing.T) {
	t.Run("with valid config file", func(t *testing.T) {
		dir := t.TempDir()
		path := filepath.Join(dir, "permissions.yaml")
		err := os.WriteFile(path, []byte("mode: always_deny\nrules: []\n"), 0644)
		require.NoError(t, err)

		p, err := NewRealPermissions("", path, nil)
		require.NoError(t, err)
		assert.Equal(t, ModeAlwaysDeny, p.mode)
	})

	t.Run("mode parameter overrides config", func(t *testing.T) {
		dir := t.TempDir()
		path := filepath.Join(dir, "permissions.yaml")
		err := os.WriteFile(path, []byte("mode: always_deny\nrules: []\n"), 0644)
		require.NoError(t, err)

		p, err := NewRealPermissions(ModeAsk, path, nil)
		require.NoError(t, err)
		assert.Equal(t, ModeAsk, p.mode)
	})

	t.Run("missing config file falls back to defaults", func(t *testing.T) {
		p, err := NewRealPermissions(ModeAsk, "", nil)
		require.NoError(t, err)
		assert.Equal(t, ModeAsk, p.mode)
		require.NotNil(t, p.config)
	})
}

func TestContainsPathTraversal(t *testing.T) {
	assert.True(t, containsPathTraversal("../"))
	assert.True(t, containsPathTraversal("../../etc/passwd"))
	assert.True(t, containsPathTraversal("foo/../bar"))
	assert.False(t, containsPathTraversal("main.go"))
	assert.False(t, containsPathTraversal("src/main.go"))
}

func TestIsDangerousCommand(t *testing.T) {
	assert.True(t, isDangerousCommand("rm -rf /"))
	assert.True(t, isDangerousCommand("rm -rf /*"))
	assert.True(t, isDangerousCommand("dd if=/dev/zero of=/dev/sda"))
	assert.False(t, isDangerousCommand("ls -la"))
	assert.False(t, isDangerousCommand("go build"))
	assert.False(t, isDangerousCommand("git status"))
}

func TestMockChecker(t *testing.T) {
	t.Run("default mock allows everything", func(t *testing.T) {
		m := &MockChecker{}
		dec, err := m.Check(context.Background(), "bash", false, nil, "")
		require.NoError(t, err)
		assert.Equal(t, Allow, dec)

		problems, err := m.ValidateInput(context.Background(), "bash", nil)
		require.NoError(t, err)
		assert.Empty(t, problems)
	})

	t.Run("custom check function", func(t *testing.T) {
		m := &MockChecker{
			CheckFn: func(_ context.Context, _ string, _ bool, _ map[string]any, _ string) (Decision, error) {
				return Deny, nil
			},
		}
		dec, err := m.Check(context.Background(), "bash", false, nil, "")
		require.NoError(t, err)
		assert.Equal(t, Deny, dec)
	})
}

func testPermissions(t *testing.T, mode Mode, rules []Rule) *RealPermissions {
	t.Helper()
	cfg := DefaultConfig()
	if rules != nil {
		cfg.Rules = rules
	}
	return &RealPermissions{
		mode:   mode,
		config: cfg,
	}
}

func boolPtr(b bool) *bool {
	return &b
}
