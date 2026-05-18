//go:build integration

package app

import (
	"context"
	"os"
	"path/filepath"
	"testing"
	"time"

	"my-code/internal/config"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestAppWithoutPython(t *testing.T) {
	cwd, err := os.Getwd()
	require.NoError(t, err)
	permDir := filepath.Join(cwd, ".my-code")
	permFile := filepath.Join(permDir, "permissions.yaml")

	_, statErr := os.Stat(permFile)
	if os.IsNotExist(statErr) {
		require.NoError(t, os.MkdirAll(permDir, 0755))
		require.NoError(t, os.WriteFile(permFile, []byte("mode: always_allow\nauto_approve:\n  - read\n  - glob\n  - grep\n  - think\n"), 0644))
		t.Cleanup(func() { os.Remove(permFile) })
	}

	cfg := config.Default()
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	app, err := New(ctx, cfg)
	assert.NoError(t, err)
	defer app.Close()

	assert.NotNil(t, app.Tools)
	assert.NotNil(t, app.Agent)
	assert.NotNil(t, app.Memory)
	assert.NotNil(t, app.MCP)
	assert.NotNil(t, app.SkillLoader)
	assert.NotNil(t, app.SkillExec)
	assert.True(t, app.IsReady())

	assert.GreaterOrEqual(t, app.Tools.Count(), 9)
}
