package skill

import (
	"context"
	"fmt"

	"my-code/internal/llm"
	"my-code/internal/subagent"
)

type pool interface {
	Spawn(ctx context.Context, id, query string, config *subagent.Config) <-chan subagent.Result
}

type Executor struct {
	subPool  pool
	provider llm.Provider
}

func NewExecutor(subPool pool) *Executor {
	return &Executor{subPool: subPool}
}

func NewExecutorWithProvider(subPool pool, provider llm.Provider) *Executor {
	return &Executor{subPool: subPool, provider: provider}
}

func (e *Executor) Execute(ctx context.Context, skill Def, args string) (string, error) {
	switch skill.Context {
	case "fork":
		cfg := subagent.Config{
			SystemPrompt:  skill.Prompt,
			Tools:         skill.Tools,
			MaxIterations: 15,
			Model:         skill.Model,
		}
		resultCh := e.subPool.Spawn(ctx, "skill:"+skill.Name, args, &cfg)
		result := <-resultCh
		if result.Error != nil {
			return "", fmt.Errorf("skill: sub-agent error: %w", result.Error)
		}
		return result.Content, nil

	case "inline":
		return skill.Prompt, nil

	default:
		return skill.Prompt, nil
	}
}
