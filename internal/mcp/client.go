package mcp

import (
	"context"
	"fmt"
	"os/exec"
	"time"

	"my-code/internal/ipc"
)

type Client struct {
	ipc   *ipc.Client
	name  string
	tools []Tool
}

type Config struct {
	Name    string   `json:"name"`
	Command string   `json:"command"`
	Args    []string `json:"args,omitempty"`
	Env     []string `json:"env,omitempty"`
}

func NewClient(ctx context.Context, cfg Config) (*Client, error) {
	cmdPath, err := exec.LookPath(cfg.Command)
	if err != nil {
		return nil, fmt.Errorf("mcp: %s not found in PATH: %w", cfg.Command, err)
	}

	transport, err := ipc.NewTransport(ctx, cmdPath, cfg.Env, cfg.Args...)
	if err != nil {
		return nil, fmt.Errorf("mcp: failed to create transport: %w", err)
	}

	ipcClient := ipc.NewClientWithTransport(transport)

	c := &Client{
		ipc:  ipcClient,
		name: cfg.Name,
	}

	if err := c.initialize(ctx); err != nil {
		transport.Close()
		return nil, fmt.Errorf("mcp: initialize failed: %w", err)
	}

	if err := c.refreshTools(ctx); err != nil {
		transport.Close()
		return nil, fmt.Errorf("mcp: tools/list failed: %w", err)
	}

	return c, nil
}

func (c *Client) initialize(ctx context.Context) error {
	params := map[string]any{
		"protocolVersion": "2024-11-05",
		"capabilities":    map[string]any{},
		"clientInfo": map[string]any{
			"name":    "my-code",
			"version": "0.1.0",
		},
	}
	return c.ipc.Call(ctx, "initialize", params, nil)
}

func (c *Client) refreshTools(ctx context.Context) error {
	var result struct {
		Tools []Tool `json:"tools"`
	}
	if err := c.ipc.Call(ctx, "tools/list", map[string]any{}, &result); err != nil {
		return err
	}
	c.tools = result.Tools
	return nil
}

func (c *Client) ListTools(_ context.Context) ([]Tool, error) {
	return c.tools, nil
}

func (c *Client) CallTool(ctx context.Context, name string, args map[string]any) (*ToolResult, error) {
	var result ToolResult
	params := map[string]any{
		"name":      name,
		"arguments": args,
	}
	if err := c.ipc.Call(ctx, "tools/call", params, &result); err != nil {
		return nil, err
	}
	return &result, nil
}

func (c *Client) Close() error {
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = c.ipc.Call(shutdownCtx, "shutdown", map[string]any{}, nil)
	return c.ipc.Close()
}
