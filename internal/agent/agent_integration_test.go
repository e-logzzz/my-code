package agent

import (
	"context"
	"strings"
	"sync/atomic"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"

	"my-code/internal/llm"
	"my-code/internal/tools"
)

func TestAgentWithToolRegistry(t *testing.T) {
	if testing.Short() {
		t.Skip("integration test")
	}

	ctx := context.Background()

	provider := &llm.MockProvider{
		CompleteFn: func(_ context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
			// Check that tool definitions are passed
			require.Len(t, req.Tools, 1)
			assert.Equal(t, "mock-tool", req.Tools[0].Function.Name)

			return &llm.CompletionResponse{
				Message: llm.Message{
					Role:    llm.RoleAssistant,
					Content: "Done!",
				},
			}, nil
		},
	}

	reg := tools.NewRegistry()
	reg.Register(&tools.MockTool{
		NameFn: func() string { return "mock-tool" },
		ExecuteFn: func(_ context.Context, params map[string]any) (*tools.Result, error) {
			return &tools.Result{Success: true, Data: "mock data"}, nil
		},
	})

	l := New(provider, reg, LoopConfig{SystemPrompt: "test"})

	resp, err := l.RunChat(ctx, "use tools")
	require.NoError(t, err)
	assert.Equal(t, "Done!", resp.Message.Content)
}

func TestAgentToolResultTruncation(t *testing.T) {
	if testing.Short() {
		t.Skip("integration test")
	}

	ctx := context.Background()

	var callCount atomic.Int32
	provider := &llm.MockProvider{
		CompleteFn: func(_ context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
			if callCount.Add(1) == 1 {
				return &llm.CompletionResponse{
					Message: llm.Message{
						Role: llm.RoleAssistant,
						ToolCalls: []llm.ToolCall{
							{
								ID:   "call_1",
								Type: "function",
								Function: llm.FunctionCall{
									Name:      "long-tool",
									Arguments: json.RawMessage(`{}`),
								},
							},
						},
					},
				}, nil
			}
			return &llm.CompletionResponse{
				Message: llm.Message{Role: llm.RoleAssistant, Content: "ok"},
			}, nil
		},
	}

	reg := tools.NewRegistry()
	reg.Register(&tools.MockTool{
		NameFn: func() string { return "long-tool" },
		ExecuteFn: func(_ context.Context, params map[string]any) (*tools.Result, error) {
			return &tools.Result{Success: true, Data: strings.Repeat("x", 20000)}, nil
		},
	})

	l := New(provider, reg, LoopConfig{SystemPrompt: "test"})

	_, err := l.RunChat(ctx, "run long tool")
	require.NoError(t, err)

	hist := l.History()
	// Find the tool result message
	for _, m := range hist {
		if m.Role == llm.RoleTool {
			assert.LessOrEqual(t, len(m.Content), 10006, "tool result should be truncated")
			assert.Contains(t, m.Content, "обрезан")
			break
		}
	}
}

func TestAgentToolCallError(t *testing.T) {
	if testing.Short() {
		t.Skip("integration test")
	}

	ctx := context.Background()

	provider := &llm.MockProvider{
		CompleteFn: func(_ context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
			return &llm.CompletionResponse{
				Message: llm.Message{
					Role: llm.RoleAssistant,
					ToolCalls: []llm.ToolCall{
						{
							ID:   "call_err",
							Type: "function",
							Function: llm.FunctionCall{
								Name:      "err-tool",
								Arguments: json.RawMessage(`{}`),
							},
						},
					},
				},
			}, nil
		},
	}

	reg := tools.NewRegistry()
	reg.Register(&tools.MockTool{
		NameFn: func() string { return "err-tool" },
		ExecuteFn: func(_ context.Context, params map[string]any) (*tools.Result, error) {
			return &tools.Result{Success: false, Error: "something went wrong"}, nil
		},
	})

	l := New(provider, reg, LoopConfig{SystemPrompt: "test"})

	_, err := l.RunChat(ctx, "run error tool")
	require.NoError(t, err)

	hist := l.History()
	var found bool
	for _, m := range hist {
		if m.Role == llm.RoleTool && m.ToolCallID == "call_err" {
			assert.Equal(t, "something went wrong", m.Content)
			found = true
			break
		}
	}
	assert.True(t, found, "tool error should be in history")
}

func TestAgentInvalidToolArgs(t *testing.T) {
	if testing.Short() {
		t.Skip("integration test")
	}

	ctx := context.Background()

	provider := &llm.MockProvider{
		CompleteFn: func(_ context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
			return &llm.CompletionResponse{
				Message: llm.Message{
					Role: llm.RoleAssistant,
					ToolCalls: []llm.ToolCall{
						{
							ID:   "call_bad",
							Type: "function",
							Function: llm.FunctionCall{
								Name:      "mock-tool",
								Arguments: `{invalid json`,
							},
						},
					},
				},
			}, nil
		},
	}

	reg := tools.NewRegistry()
	reg.Register(&tools.MockTool{
		NameFn: func() string { return "mock-tool" },
		ExecuteFn: func(_ context.Context, params map[string]any) (*tools.Result, error) {
			return &tools.Result{Success: true, Data: "ok"}, nil
		},
	})

	l := New(provider, reg, LoopConfig{SystemPrompt: "test"})

	_, err := l.RunChat(ctx, "call with bad args")
	require.NoError(t, err)

	hist := l.History()
	var found bool
	for _, m := range hist {
		if m.Role == llm.RoleTool && m.ToolCallID == "call_bad" {
			assert.Contains(t, m.Content, "Ошибка парсинга аргументов")
			found = true
			break
		}
	}
	assert.True(t, found, "parse error message should be in history")
}

func TestAgentStreamingOutput(t *testing.T) {
	if testing.Short() {
		t.Skip("integration test")
	}

	ctx := context.Background()

	provider := &llm.MockProvider{
		CompleteFn: func(_ context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
			return &llm.CompletionResponse{
				Message: llm.Message{Role: llm.RoleAssistant, Content: ""},
				Usage:   llm.Usage{PromptTokens: 10, CompletionTokens: 20, TotalTokens: 30},
			}, nil
		},
		CompleteStreamFn: func(_ context.Context, req llm.CompletionRequest) (<-chan llm.StreamEvent, error) {
			ch := make(chan llm.StreamEvent, 3)
			ch <- llm.StreamEvent{Content: "Hello"}
			ch <- llm.StreamEvent{Content: " "}
			ch <- llm.StreamEvent{Content: "World"}
			ch <- llm.StreamEvent{Done: true}
			close(ch)
			return ch, nil
		},
	}

	reg := tools.NewRegistry()
	l := New(provider, reg, LoopConfig{SystemPrompt: "test"})

	var tokens []string
	resp, err := l.RunChatStream(ctx, "hi", func(token string) {
		tokens = append(tokens, token)
	})
	require.NoError(t, err)
	assert.Equal(t, "Hello World", resp.Message.Content)
	assert.Equal(t, 10, resp.Usage.PromptTokens)
	assert.Equal(t, 20, resp.Usage.CompletionTokens)
	assert.Equal(t, 30, resp.Usage.TotalTokens)
	assert.Equal(t, []string{"Hello", " ", "World"}, tokens)
}

func TestAgentMaxIterations(t *testing.T) {
	if testing.Short() {
		t.Skip("integration test")
	}

	ctx := context.Background()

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
								Name:      "loop-tool",
								Arguments: json.RawMessage(`{}`),
							},
						},
					},
				},
			}, nil
		},
	}

	reg := tools.NewRegistry()
	reg.Register(&tools.MockTool{
		NameFn: func() string { return "loop-tool" },
		ExecuteFn: func(_ context.Context, params map[string]any) (*tools.Result, error) {
			return &tools.Result{Success: true, Data: "looping"}, nil
		},
	})

	l := New(provider, reg, LoopConfig{MaxIterations: 2, SystemPrompt: "test"})

	_, err := l.RunChat(ctx, "loop")
	require.ErrorIs(t, err, ErrMaxIterations)
}

func TestAgentReset(t *testing.T) {
	if testing.Short() {
		t.Skip("integration test")
	}

	ctx := context.Background()

	provider := &llm.MockProvider{
		CompleteFn: func(_ context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
			return &llm.CompletionResponse{
				Message: llm.Message{Role: llm.RoleAssistant, Content: "response"},
			}, nil
		},
	}

	reg := tools.NewRegistry()
	l := New(provider, reg, LoopConfig{SystemPrompt: "test"})

	_, err := l.RunChat(ctx, "message 1")
	require.NoError(t, err)
	_, err = l.RunChat(ctx, "message 2")
	require.NoError(t, err)
	assert.Equal(t, 5, len(l.History())) // system + user + assistant + user + assistant

	l.Reset()
	assert.Equal(t, 1, len(l.History()))
	assert.Equal(t, StateIdle, l.State())

	// After reset, new chat should start fresh
	_, err = l.RunChat(ctx, "message 3")
	require.NoError(t, err)
	assert.Equal(t, 3, len(l.History())) // system + user + assistant
}
