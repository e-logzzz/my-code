package app

import (
	"context"
	"testing"

	"my-code/internal/config"

	"github.com/stretchr/testify/assert"
)

func TestNewApp(t *testing.T) {
	cfg := config.Default()
	app, err := New(context.Background(), cfg)
	if err != nil {
		t.Skipf("Python sidecar not available: %v", err)
	}
	defer app.Close()

	assert.NotNil(t, app.Python)
	assert.NotNil(t, app.Tools)
	assert.NotNil(t, app.Agent)
	assert.NotNil(t, app.SubAgents)
	assert.NotNil(t, app.Permissions)
	assert.True(t, app.IsReady(), "app should be ready")
}

func TestAppToolCount(t *testing.T) {
	cfg := config.Default()
	app, err := New(context.Background(), cfg)
	if err != nil {
		t.Skipf("Python sidecar not available: %v", err)
	}
	defer app.Close()

	assert.Equal(t, 17, app.Tools.Count(), "expected 9 native + 8 python = 17 tools")
}

func TestAppToolNames(t *testing.T) {
	cfg := config.Default()
	app, err := New(context.Background(), cfg)
	if err != nil {
		t.Skipf("Python sidecar not available: %v", err)
	}
	defer app.Close()

	defs := app.Tools.Definitions()
	names := make(map[string]bool)
	for _, d := range defs {
		names[d.Function.Name] = true
	}

	expected := []string{
		"read", "write", "edit", "glob", "grep", "think", "bash",
		"web_fetch", "docs_search",
		"git_diff", "git_commit", "git_create_pr",
		"ast_analyze", "project_context", "security_scan",
		"ollama_check", "ollama_models",
	}
	for _, n := range expected {
		assert.True(t, names[n], "tool %q missing from app registry", n)
	}
}

func TestNewAppFailGracefully(t *testing.T) {
	cfg := config.Default()
	app, err := New(context.Background(), cfg)
	if err != nil {
		// Fail is acceptable — just ensure no panic
		return
	}
	if app != nil {
		app.Close()
	}
}
