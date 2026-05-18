package agent

import (
	"strings"

	"my-code/internal/llm"
)

type CompactStrategy struct {
	MaxMessages int
}

func NewCompactStrategy() *CompactStrategy {
	return &CompactStrategy{
		MaxMessages: 50,
	}
}

func (s *CompactStrategy) ShouldCompact(messages []llm.Message) bool {
	if len(messages) > s.MaxMessages {
		return true
	}
	var totalChars int
	for _, m := range messages {
		totalChars += len(m.Content)
	}
	return totalChars > 100000
}

func (s *CompactStrategy) Compact(messages []llm.Message) ([]llm.Message, bool) {
	if !s.ShouldCompact(messages) {
		return messages, false
	}

	var systemMessages []llm.Message
	var otherMessages []llm.Message
	systemDone := false
	for _, m := range messages {
		if m.Role == llm.RoleSystem && !systemDone {
			systemMessages = append(systemMessages, m)
		} else {
			systemDone = true
			otherMessages = append(otherMessages, m)
		}
	}

	if len(otherMessages) <= 10 {
		return messages, false
	}

	keepCount := 10
	keep := otherMessages[len(otherMessages)-keepCount:]
	compress := otherMessages[:len(otherMessages)-keepCount]

	var sb strings.Builder
	sb.WriteString("Предыдущий контекст (сжат): ")
	for i, m := range compress {
		if i > 0 {
			sb.WriteString(" | ")
		}
		sb.WriteString("[")
		sb.WriteString(string(m.Role))
		sb.WriteString(": ")
		content := m.Content
		if len(content) > 200 {
			content = content[:200] + "..."
		}
		sb.WriteString(content)
		if len(m.ToolCalls) > 0 {
			sb.WriteString(" (tool_calls)")
		}
		sb.WriteString("]")
	}

	result := make([]llm.Message, 0, len(systemMessages)+1+keepCount)
	result = append(result, systemMessages...)
	result = append(result, llm.Message{
		Role:    llm.RoleUser,
		Content: sb.String(),
	})
	result = append(result, keep...)

	if len(result) == 0 {
		return messages, false
	}

	return result, true
}
