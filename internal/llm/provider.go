// Package llm — интерфейсы для работы с языковыми моделями.
package llm

import (
	"context"
	"time"
	"encoding/json"
)

const (
	requestTimeout  = 5 * time.Minute
	connectTimeout  = 5 * time.Second
)

// Role — роль участника диалога.
type Role string

const (
	RoleUser      Role = "user"
	RoleAssistant Role = "assistant"
	RoleSystem    Role = "system"
	RoleTool      Role = "tool"
)

// Message — сообщение в диалоге с LLM.
type Message struct {
	Role       Role       `json:"role"`
	Content    string     `json:"content"`
	ToolCallID string     `json:"tool_call_id,omitempty"`
	Name       string     `json:"name,omitempty"`
	ToolCalls  []ToolCall `json:"tool_calls,omitempty"`
}

// ToolCall — вызов инструмента от LLM.
type ToolCall struct {
	ID       string       `json:"id"`
	Type     string       `json:"type"`
	Function FunctionCall `json:"function"`
}

// FunctionCall — имя и аргументы вызываемой функции.
type FunctionCall struct {
	Name string `json:"name"`
	Arguments json.RawMessage `json:"arguments"`
}

// CompletionRequest — параметры запроса к LLM.
type CompletionRequest struct {
	Model       string    `json:"model"`
	Messages    []Message `json:"messages"`
	Temperature float64   `json:"temperature,omitempty"`
	MaxTokens   int       `json:"max_tokens,omitempty"`
	Stream      bool      `json:"stream,omitempty"`
	Tools       []ToolDef `json:"tools,omitempty"`
}

// CompletionResponse — ответ от LLM.
type CompletionResponse struct {
	Message Message `json:"message"`
	Usage   Usage   `json:"usage,omitempty"`
}

// Usage — статистика использования токенов.
type Usage struct {
	PromptTokens     int `json:"prompt_tokens"`
	CompletionTokens int `json:"completion_tokens"`
	TotalTokens      int `json:"total_tokens"`
}

// ToolDef — описание инструмента для LLM.
type ToolDef struct {
	Type     string      `json:"type"`
	Function FunctionDef `json:"function"`
}

// FunctionDef — описание функции для LLM.
type FunctionDef struct {
	Name        string      `json:"name"`
	Description string      `json:"description"`
	Parameters  interface{} `json:"parameters"`
}

// Provider — интерфейс провайдера LLM.
type Provider interface {
	Name() string
	Complete(ctx context.Context, req CompletionRequest) (*CompletionResponse, error)
	CompleteStream(ctx context.Context, req CompletionRequest) (<-chan StreamEvent, error)
}

// StreamEvent — событие в стриминговом ответе.
type StreamEvent struct {
	Content string `json:"content,omitempty"`
	Done    bool   `json:"done,omitempty"`
	Error   error  `json:"error,omitempty"`
}

// NewProvider создаёт провайдера по типу.
func NewProvider(providerType, apiKey, baseURL, model string) Provider {
	switch providerType {
	case "openai":
		return NewOpenAIProvider(apiKey, baseURL, model)
	case "ollama":
		return NewOllamaProvider(baseURL, model)
	default:
		return NewOllamaProvider(baseURL, model)
	}
}
