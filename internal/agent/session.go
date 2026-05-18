package agent

import (
	"context"
	"encoding/json"

	"my-code/internal/llm"
	"my-code/internal/python"
)

// SessionPersister сохраняет/загружает сессии.
type SessionPersister interface {
	Save(ctx context.Context, messages []llm.Message, model, provider, sessionID string) (string, error)
	Load(ctx context.Context, sessionID string) ([]llm.Message, error)
	List(ctx context.Context, limit int) ([]SessionEntry, error)
}

// SessionEntry содержит информацию о сессии.
type SessionEntry struct {
	ID        string
	Title     string
	Model     string
	Provider  string
	CreatedAt string
}

// NewSessionPersister создаёт адаптер Python Client → SessionPersister.
func NewSessionPersister(py *python.Client) SessionPersister {
	return &pyPersister{client: py}
}

type pyPersister struct {
	client *python.Client
}

func (p *pyPersister) Save(ctx context.Context, messages []llm.Message, model, provider, sessionID string) (string, error) {
	return p.client.SessionSave(ctx, toPythonMessages(messages), model, provider, sessionID)
}

func (p *pyPersister) Load(ctx context.Context, sessionID string) ([]llm.Message, error) {
	pyMsgs, err := p.client.SessionLoad(ctx, sessionID)
	if err != nil {
		return nil, err
	}
	return toLLMMessages(pyMsgs), nil
}

func (p *pyPersister) List(ctx context.Context, limit int) ([]SessionEntry, error) {
	entries, err := p.client.SessionList(ctx, limit)
	if err != nil {
		return nil, err
	}
	result := make([]SessionEntry, len(entries))
	for i, e := range entries {
		result[i] = SessionEntry{
			ID:        e.ID,
			Title:     e.Title,
			Model:     e.Model,
			Provider:  e.Provider,
			CreatedAt: e.CreatedAt,
		}
	}
	return result, nil
}

func toPythonMessages(msgs []llm.Message) []python.LLMMessage {
	result := make([]python.LLMMessage, len(msgs))
	for i, m := range msgs {
		py := python.LLMMessage{
			Role:    string(m.Role),
			Content: m.Content,
		}
		if m.ToolCallID != "" {
			py.ToolCallID = &m.ToolCallID
		}
		if m.Name != "" {
			py.Name = &m.Name
		}
		if len(m.ToolCalls) > 0 {
			py.ToolCalls = make([]python.ToolCall, len(m.ToolCalls))
			for j, tc := range m.ToolCalls {
				py.ToolCalls[j] = python.ToolCall{
					ID:   tc.ID,
					Type: tc.Type,
					Function: python.ToolCallFunction{
						Name:      tc.Function.Name,
						Arguments: string(tc.Function.Arguments),
					},
				}
			}
		}
		result[i] = py
	}
	return result
}

func toLLMMessages(pyMsgs []python.LLMMessage) []llm.Message {
	result := make([]llm.Message, len(pyMsgs))
	for i, m := range pyMsgs {
		msg := llm.Message{
			Role:    llm.Role(m.Role),
			Content: m.Content,
		}
		if m.ToolCallID != nil {
			msg.ToolCallID = *m.ToolCallID
		}
		if m.Name != nil {
			msg.Name = *m.Name
		}
		if len(m.ToolCalls) > 0 {
			msg.ToolCalls = make([]llm.ToolCall, len(m.ToolCalls))
			for j, tc := range m.ToolCalls {
				msg.ToolCalls[j] = llm.ToolCall{
					ID:   tc.ID,
					Type: tc.Type,
					Function: llm.FunctionCall{
						Name:      tc.Function.Name,
						Arguments: json.RawMessage(tc.Function.Arguments),					},
				}
			}
		}
		result[i] = msg
	}
	return result
}
