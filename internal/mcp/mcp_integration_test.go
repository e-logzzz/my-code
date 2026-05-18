package mcp

import (
	"context"
	"testing"

	"github.com/stretchr/testify/assert"
)

func TestMCPManagerFlow(t *testing.T) {
	mgr := NewManager()
	assert.Equal(t, 0, mgr.Count())

	tools, err := mgr.ListAllTools(context.Background())
	assert.NoError(t, err)
	assert.Empty(t, tools)
}

func TestLoadConfigNonExistent(t *testing.T) {
	cfg, err := LoadConfig("/nonexistent/mcp.json")
	assert.Error(t, err)
	assert.Nil(t, cfg)
}
