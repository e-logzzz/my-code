package subagent

import (
	"context"

	"my-code/internal/llm"
)

type MockProvider struct {
	NameFn     func() string
	CompleteFn func(ctx context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error)
}

func (m *MockProvider) Name() string {
	if m.NameFn != nil {
		return m.NameFn()
	}
	return "mock"
}

func (m *MockProvider) Complete(ctx context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
	if m.CompleteFn != nil {
		return m.CompleteFn(ctx, req)
	}
	return &llm.CompletionResponse{
		Message: llm.Message{Role: llm.RoleAssistant, Content: "mock response"},
	}, nil
}

func (m *MockProvider) CompleteStream(ctx context.Context, req llm.CompletionRequest) (<-chan llm.StreamEvent, error) {
	ch := make(chan llm.StreamEvent, 1)
	ch <- llm.StreamEvent{Content: "mock stream", Done: true}
	close(ch)
	return ch, nil
}
