package subagent

import (
	"context"
	"sync"

	"my-code/internal/llm"
	"my-code/internal/tools"
)

type Pool struct {
	mu            sync.RWMutex
	agents        map[string]*Agent
	provider      llm.Provider
	registry      *tools.Registry
	defaultConfig Config
}

func NewPool(provider llm.Provider, registry *tools.Registry, defaultConfig Config) *Pool {
	return &Pool{
		agents:        make(map[string]*Agent),
		provider:      provider,
		registry:      registry,
		defaultConfig: defaultConfig,
	}
}

func (p *Pool) Spawn(ctx context.Context, id, query string, config *Config) <-chan Result {
	cfg := p.defaultConfig
	if config != nil {
		cfg = *config
	}

	agent := New(id, p.provider, p.registry, cfg)

	p.mu.Lock()
	p.agents[id] = agent
	p.mu.Unlock()

	return agent.Run(ctx, query)
}

func (p *Pool) Get(id string) (*Agent, bool) {
	p.mu.RLock()
	defer p.mu.RUnlock()
	agent, ok := p.agents[id]
	return agent, ok
}

func (p *Pool) Remove(id string) {
	p.mu.Lock()
	defer p.mu.Unlock()
	delete(p.agents, id)
}

func (p *Pool) Count() int {
	p.mu.RLock()
	defer p.mu.RUnlock()
	return len(p.agents)
}
