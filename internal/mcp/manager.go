package mcp

import (
	"context"
	"sync"
)

type Manager struct {
	clients map[string]*Client
	mu      sync.RWMutex
}

func NewManager() *Manager {
	return &Manager{
		clients: make(map[string]*Client),
	}
}

func (m *Manager) AddClient(name string, client *Client) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.clients[name] = client
}

func (m *Manager) RemoveClient(name string) {
	m.mu.Lock()
	defer m.mu.Unlock()
	delete(m.clients, name)
}

func (m *Manager) Get(name string) *Client {
	m.mu.RLock()
	defer m.mu.RUnlock()
	return m.clients[name]
}

func (m *Manager) ListAllTools(ctx context.Context) ([]Tool, error) {
	m.mu.RLock()
	defer m.mu.RUnlock()

	var allTools []Tool
	for _, c := range m.clients {
		tools, err := c.ListTools(ctx)
		if err != nil {
			return nil, err
		}
		allTools = append(allTools, tools...)
	}
	return allTools, nil
}

func (m *Manager) CallToolByName(ctx context.Context, name string, args map[string]any) (*ToolResult, error) {
	m.mu.RLock()
	defer m.mu.RUnlock()

	for _, c := range m.clients {
		tools, err := c.ListTools(ctx)
		if err != nil {
			return nil, err
		}
		for _, tool := range tools {
			if tool.Name == name {
				return c.CallTool(ctx, name, args)
			}
		}
	}
	return nil, nil
}

func (m *Manager) Count() int {
	m.mu.RLock()
	defer m.mu.RUnlock()
	return len(m.clients)
}
