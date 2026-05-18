// Package llm — мок для тестирования компонентов, зависящих от LLM Provider.
package llm

import "context"

// MockProvider — мок LLM провайдера для тестов.
// Позволяет подменить каждую функцию интерфейса Provider.
type MockProvider struct {
	NameFn      func() string
	CompleteFn  func(ctx context.Context, req CompletionRequest) (*CompletionResponse, error)
	CompleteStreamFn func(ctx context.Context, req CompletionRequest) (<-chan StreamEvent, error)
}

// Name возвращает имя провайдера.
func (m *MockProvider) Name() string {
	if m.NameFn == nil {
		return "mock-provider"
	}
	return m.NameFn()
}

// Complete отправляет запрос на завершение и возвращает ответ.
func (m *MockProvider) Complete(ctx context.Context, req CompletionRequest) (*CompletionResponse, error) {
	if m.CompleteFn == nil {
		return &CompletionResponse{
			Message: Message{Role: RoleAssistant, Content: "mock response"},
		}, nil
	}
	return m.CompleteFn(ctx, req)
}

// CompleteStream отправляет запрос на завершение и возвращает поток событий.
func (m *MockProvider) CompleteStream(ctx context.Context, req CompletionRequest) (<-chan StreamEvent, error) {
	if m.CompleteStreamFn == nil {
		ch := make(chan StreamEvent, 1)
		ch <- StreamEvent{Content: "mock stream response", Done: true}
		close(ch)
		return ch, nil
	}
	return m.CompleteStreamFn(ctx, req)
}
