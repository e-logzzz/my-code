package subagent

import (
	"context"
	"fmt"
)

type SkillEntry struct {
	Name        string
	Description string
	Version     string
}

type SkillProvider interface {
	SkillList(ctx context.Context) ([]SkillEntry, error)
}

type SkillExecutor struct {
	provider SkillProvider
	pool     *Pool
}

func NewSkillExecutor(provider SkillProvider, pool *Pool) *SkillExecutor {
	return &SkillExecutor{
		provider: provider,
		pool:     pool,
	}
}

func (e *SkillExecutor) ExecuteSkill(ctx context.Context, skillName, args string) (*Result, error) {
	entries, err := e.provider.SkillList(ctx)
	if err != nil {
		return nil, fmt.Errorf("subagent: не удалось получить список скиллов: %w", err)
	}

	var found *SkillEntry
	for _, entry := range entries {
		if entry.Name == skillName {
			entry := entry
			found = &entry
			break
		}
	}

	if found == nil {
		return nil, fmt.Errorf("subagent: скилл %q не найден", skillName)
	}

	prompt := fmt.Sprintf(
		`Ты — специализированный агент для выполнения скилла "%s".
Описание: %s
Версия: %s

Задача пользователя:
%s

Выполни задачу, используя доступные инструменты.`,
		found.Name, found.Description, found.Version, args,
	)

	cfg := e.pool.defaultConfig
	cfg.SystemPrompt = prompt

	result := <-e.pool.Spawn(ctx, "skill:"+skillName, args, &cfg)
	return &result, nil
}
