package agent

import (
	"context"
	"sync/atomic"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"

	"my-code/internal/llm"
	"my-code/internal/tools"
)

func TestNewLoop(t *testing.T) {
	t.Run("default config", func(t *testing.T) {
		provider := &llm.MockProvider{}
		reg := tools.NewRegistry()
		l := New(provider, reg, DefaultConfig())
		require.NotNil(t, l)
		assert.Equal(t, StateIdle, l.State())
		assert.Equal(t, 25, l.maxIterations)

		hist := l.History()
		require.Len(t, hist, 1)
		assert.Equal(t, llm.RoleSystem, hist[0].Role)
		assert.Contains(t, hist[0].Content, "my-code")
	})

	t.Run("custom config", func(t *testing.T) {
		provider := &llm.MockProvider{}
		reg := tools.NewRegistry()
		l := New(provider, reg, LoopConfig{
			Model:         "test-model",
			Temperature:   0.5,
			MaxTokens:     100,
			MaxIterations: 5,
			SystemPrompt:  "custom prompt",
		})
		require.NotNil(t, l)
		assert.Equal(t, "test-model", l.config.Model)
		assert.Equal(t, 0.5, l.config.Temperature)
		assert.Equal(t, 100, l.config.MaxTokens)
		assert.Equal(t, 5, l.maxIterations)

		hist := l.History()
		require.Len(t, hist, 1)
		assert.Equal(t, "custom prompt", hist[0].Content)
	})

	t.Run("empty system prompt uses default", func(t *testing.T) {
		provider := &llm.MockProvider{}
		reg := tools.NewRegistry()
		l := New(provider, reg, LoopConfig{})
		require.NotNil(t, l)
		assert.Equal(t, DefaultSystemPrompt, l.config.SystemPrompt)
	})
}

func TestRunChatSimple(t *testing.T) {
	ctx := context.Background()
	provider := &llm.MockProvider{
		CompleteFn: func(_ context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
			assert.Len(t, req.Messages, 2) // system + user
			return &llm.CompletionResponse{
				Message: llm.Message{
					Role:    llm.RoleAssistant,
					Content: "Hello, world!",
				},
			}, nil
		},
	}
	reg := tools.NewRegistry()
	l := New(provider, reg, DefaultConfig())

	resp, err := l.RunChat(ctx, "hi")
	require.NoError(t, err)
	require.NotNil(t, resp)
	assert.Equal(t, "Hello, world!", resp.Message.Content)
	assert.Equal(t, StateDone, l.State())

	hist := l.History()
	require.Len(t, hist, 3) // system + user + assistant
	assert.Equal(t, llm.RoleUser, hist[1].Role)
	assert.Equal(t, "hi", hist[1].Content)
	assert.Equal(t, llm.RoleAssistant, hist[2].Role)
	assert.Equal(t, "Hello, world!", hist[2].Content)
}

func TestRunChatWithToolCall(t *testing.T) {
	ctx := context.Background()

	var callCount atomic.Int32

	provider := &llm.MockProvider{
		CompleteFn: func(_ context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
			count := callCount.Add(1)

			if count == 1 {
				// Первый вызов — возвращаем tool_call
				return &llm.CompletionResponse{
					Message: llm.Message{
						Role: llm.RoleAssistant,
						ToolCalls: []llm.ToolCall{
							{
								ID:   "call_1",
								Type: "function",
								Function: llm.FunctionCall{
									Name:      "mock-tool",
									Arguments: `{"key": "value"}`,
								},
							},
						},
					},
				}, nil
			}

			// Второй вызов — текстовый ответ
			return &llm.CompletionResponse{
				Message: llm.Message{
					Role:    llm.RoleAssistant,
					Content: "Tool executed successfully",
				},
			}, nil
		},
	}

	var toolExecuted bool
	mockTool := &tools.MockTool{
		NameFn: func() string { return "mock-tool" },
		ExecuteFn: func(_ context.Context, params map[string]any) (*tools.Result, error) {
			toolExecuted = true
			assert.Equal(t, "value", params["key"])
			return &tools.Result{Success: true, Data: "mock result data"}, nil
		},
	}

	reg := tools.NewRegistry()
	reg.Register(mockTool)

	l := New(provider, reg, DefaultConfig())

	resp, err := l.RunChat(ctx, "execute the tool")
	require.NoError(t, err)
	require.NotNil(t, resp)
	assert.Equal(t, "Tool executed successfully", resp.Message.Content)
	assert.True(t, toolExecuted, "инструмент должен быть выполнен")
	assert.Equal(t, StateDone, l.State())

	hist := l.History()
	require.Len(t, hist, 5) // system + user + assistant(tool_call) + tool(result) + assistant(final)
	assert.Equal(t, llm.RoleUser, hist[1].Role)
	assert.Equal(t, llm.RoleAssistant, hist[2].Role)
	assert.Len(t, hist[2].ToolCalls, 1)
	assert.Equal(t, "mock-tool", hist[2].ToolCalls[0].Function.Name)
	assert.Equal(t, llm.RoleTool, hist[3].Role)
	assert.Equal(t, "call_1", hist[3].ToolCallID)
	assert.Equal(t, "mock result data", hist[3].Content)
	assert.Equal(t, llm.RoleAssistant, hist[4].Role)
	assert.Equal(t, "Tool executed successfully", hist[4].Content)
}

func TestRunChatMaxIterations(t *testing.T) {
	ctx := context.Background()

	// Провайдер, который всегда возвращает tool_call — бесконечный цикл
	provider := &llm.MockProvider{
		CompleteFn: func(_ context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
			return &llm.CompletionResponse{
				Message: llm.Message{
					Role: llm.RoleAssistant,
					ToolCalls: []llm.ToolCall{
						{
							ID:   "call_loop",
							Type: "function",
							Function: llm.FunctionCall{
								Name:      "mock-tool",
								Arguments: `{}`,
							},
						},
					},
				},
			}, nil
		},
	}

	mockTool := &tools.MockTool{
		NameFn: func() string { return "mock-tool" },
		ExecuteFn: func(_ context.Context, params map[string]any) (*tools.Result, error) {
			return &tools.Result{Success: true, Data: "still going"}, nil
		},
	}

	reg := tools.NewRegistry()
	reg.Register(mockTool)

	l := New(provider, reg, LoopConfig{
		MaxIterations: 3,
		SystemPrompt:  "test",
	})

	_, err := l.RunChat(ctx, "loop forever")
	require.ErrorIs(t, err, ErrMaxIterations)
}

func TestAddSystemMessage(t *testing.T) {
	provider := &llm.MockProvider{}
	reg := tools.NewRegistry()
	l := New(provider, reg, DefaultConfig())

	l.AddSystemMessage("extra instruction")
	hist := l.History()
	require.Len(t, hist, 2)
	assert.Equal(t, llm.RoleSystem, hist[0].Role)
	assert.Equal(t, llm.RoleSystem, hist[1].Role)
	assert.Equal(t, "extra instruction", hist[1].Content)
}

func TestReset(t *testing.T) {
	ctx := context.Background()
	provider := &llm.MockProvider{
		CompleteFn: func(_ context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
			return &llm.CompletionResponse{
				Message: llm.Message{Role: llm.RoleAssistant, Content: "ok"},
			}, nil
		},
	}
	reg := tools.NewRegistry()
	l := New(provider, reg, DefaultConfig())

	_, err := l.RunChat(ctx, "message")
	require.NoError(t, err)
	assert.Equal(t, 3, len(l.History())) // system + user + assistant

	l.Reset()
	assert.Equal(t, 1, len(l.History())) // only system
	assert.Equal(t, StateIdle, l.State())
}

func TestHistoryIsolation(t *testing.T) {
	provider := &llm.MockProvider{}
	reg := tools.NewRegistry()
	l := New(provider, reg, DefaultConfig())

	hist := l.History()
	hist = append(hist, llm.Message{Role: llm.RoleUser, Content: "hacked"})

	// Original should be unchanged
	assert.Equal(t, 1, len(l.History()))
}
