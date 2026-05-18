package agent

import (
	"context"
	"strings"

	"my-code/internal/llm"
)

// MemoryProvider — интерфейс для доступа к памяти.
type MemoryProvider interface {
	List(ctx context.Context, scope string) ([]MemoryEntry, error)
	Save(ctx context.Context, entry MemoryEntryInput) error
	Search(ctx context.Context, query string) ([]MemoryEntry, error)
	Delete(ctx context.Context, name, scope string) (bool, error)
}

// MemoryEntry — запись в памяти.
type MemoryEntry struct {
	Name      string   `json:"name"`
	Content   string   `json:"content"`
	Type      string   `json:"type"`
	Scope     string   `json:"scope"`
	Tags      []string `json:"tags"`
	CreatedAt string   `json:"created_at"`
}

// MemoryEntryInput — входные данные для сохранения в памяти.
type MemoryEntryInput struct {
	Name    string   `json:"name"`
	Content string   `json:"content"`
	Type    string   `json:"type"`
	Scope   string   `json:"scope"`
	Tags    []string `json:"tags"`
}

// InjectMemoryContext добавляет relevant memory записи в историю
// перед вызовом LLM.
func InjectMemoryContext(ctx context.Context, messages []llm.Message, memory MemoryProvider) ([]llm.Message, error) {
	if memory == nil {
		return messages, nil
	}

	var lastQuery string
	for i := len(messages) - 1; i >= 0; i-- {
		if messages[i].Role == llm.RoleUser && messages[i].Content != "" {
			lastQuery = messages[i].Content
			break
		}
	}

	if lastQuery == "" {
		return messages, nil
	}

	entries, err := memory.Search(ctx, lastQuery)
	if err != nil {
		return messages, nil
	}

	if len(entries) == 0 {
		return messages, nil
	}

	var sb strings.Builder
	sb.WriteString("Memory context:\n\n")
	for _, e := range entries {
		sb.WriteString("--- ")
		sb.WriteString(e.Name)
		if e.Type != "" {
			sb.WriteString(" [")
			sb.WriteString(e.Type)
			sb.WriteString("]")
		}
		sb.WriteString(" ---\n")
		sb.WriteString(e.Content)
		sb.WriteString("\n\n")
	}

	result := make([]llm.Message, len(messages)+1)
	copy(result, messages)
	result[len(messages)] = llm.Message{
		Role:    llm.RoleSystem,
		Content: sb.String(),
	}
	return result, nil
}
