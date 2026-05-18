package python

import (
	"context"
	"testing"
	"time"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestPythonSidecarIntegration(t *testing.T) {
	if testing.Short() {
		t.Skip("integration test")
	}

	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()

	client, err := NewClient(ctx)
	require.NoError(t, err)
	defer client.Close()

	t.Run("Ping", func(t *testing.T) {
		pong, err := client.Ping(ctx)
		assert.NoError(t, err)
		assert.Equal(t, "pong", pong)
	})

	t.Run("SidecarInfo", func(t *testing.T) {
		info, err := client.SidecarInfo(ctx)
		require.NoError(t, err)
		assert.NotEmpty(t, info.Version)
		assert.NotEmpty(t, info.PythonVersion)
		assert.Greater(t, len(info.Methods), 10)
	})

	t.Run("GitIsRepo", func(t *testing.T) {
		isRepo, err := client.GitIsRepo(ctx)
		assert.NoError(t, err)
		assert.True(t, isRepo)
	})

	t.Run("SessionList", func(t *testing.T) {
		sessions, err := client.SessionList(ctx, 5)
		assert.NoError(t, err)
		assert.NotNil(t, sessions)
	})

	t.Run("SkillList", func(t *testing.T) {
		skills, err := client.SkillList(ctx)
		require.NoError(t, err)
		assert.GreaterOrEqual(t, len(skills), 1)
	})

	t.Run("MCPListTools", func(t *testing.T) {
		tools, err := client.MCPListTools(ctx)
		assert.NoError(t, err)
		assert.NotNil(t, tools)
	})
}
