package subagent

import (
	"context"
	"sync"
	"testing"

	"my-code/internal/llm"
	"my-code/internal/tools"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestSubAgentRunSync(t *testing.T) {
	provider := &MockProvider{
		CompleteFn: func(_ context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
			return &llm.CompletionResponse{
				Message: llm.Message{
					Role:    llm.RoleAssistant,
					Content: "Привет! Я sub-agent.",
				},
			}, nil
		},
	}
	reg := tools.NewRegistry()
	agent := New("test", provider, reg, Config{
		SystemPrompt: "Ты — тестовый агент.",
		Model:        "test-model",
	})

	result, err := agent.RunSync(context.Background(), "скажи привет")
	require.NoError(t, err)
	assert.Equal(t, "Привет! Я sub-agent.", result.Content)

	msgs := agent.Messages()
	assert.Len(t, msgs, 3)
	assert.Equal(t, llm.RoleSystem, msgs[0].Role)
	assert.Equal(t, llm.RoleUser, msgs[1].Role)
	assert.Equal(t, llm.RoleAssistant, msgs[2].Role)
}

func TestSubAgentRunSyncWithSystemMessage(t *testing.T) {
	provider := &MockProvider{
		CompleteFn: func(_ context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
			return &llm.CompletionResponse{
				Message: llm.Message{Role: llm.RoleAssistant, Content: "done"},
			}, nil
		},
	}
	reg := tools.NewRegistry()
	agent := New("test-sys", provider, reg, Config{
		SystemPrompt: "Тестовый системный промпт.",
		Model:        "test-model",
	})
	_, err := agent.RunSync(context.Background(), "test")
	require.NoError(t, err)

	msgs := agent.Messages()
	require.GreaterOrEqual(t, len(msgs), 2)
	assert.Equal(t, "Тестовый системный промпт.", msgs[0].Content)
	assert.Equal(t, "test", msgs[1].Content)
}

func TestSubAgentToolFilter(t *testing.T) {
	readTool := &tools.MockTool{
		NameFn:        func() string { return "read" },
		DescriptionFn: func() string { return "read file" },
		ParametersFn:  func() map[string]interface{} { return map[string]interface{}{} },
		ExecuteFn: func(_ context.Context, _ map[string]any) (*tools.Result, error) {
			return &tools.Result{Success: true, Data: "file content"}, nil
		},
	}
	writeTool := &tools.MockTool{
		NameFn:        func() string { return "write" },
		DescriptionFn: func() string { return "write file" },
		ParametersFn:  func() map[string]interface{} { return map[string]interface{}{} },
	}

	var capturedReqs []llm.CompletionRequest
	provider := &MockProvider{
		CompleteFn: func(_ context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
			capturedReqs = append(capturedReqs, req)
			if len(capturedReqs) == 1 {
				return &llm.CompletionResponse{
					Message: llm.Message{
						Role: llm.RoleAssistant,
						ToolCalls: []llm.ToolCall{{
							ID:   "call1",
							Type: "function",
							Function: llm.FunctionCall{
								Name:      "read",
								Arguments: `{}`,
							},
						}},
					},
				}, nil
			}
			return &llm.CompletionResponse{
				Message: llm.Message{Role: llm.RoleAssistant, Content: "done"},
			}, nil
		},
	}

	reg := tools.NewRegistry()
	reg.Register(readTool)
	reg.Register(writeTool)

	agent := New("test-filter", provider, reg, Config{
		Tools: []string{"read"},
		Model: "test-model",
	})

	result, err := agent.RunSync(context.Background(), "test")
	require.NoError(t, err)
	assert.Equal(t, "done", result.Content)

	require.Len(t, capturedReqs, 2)
	req := capturedReqs[0]
	require.NotNil(t, req.Tools)
	require.Len(t, req.Tools, 1)
	assert.Equal(t, "read", req.Tools[0].Function.Name)
}

func TestSubAgentMaxIterations(t *testing.T) {
	provider := &MockProvider{
		CompleteFn: func(_ context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
			return &llm.CompletionResponse{
				Message: llm.Message{
					Role: llm.RoleAssistant,
					ToolCalls: []llm.ToolCall{{
						ID:   "call-loop",
						Type: "function",
						Function: llm.FunctionCall{
							Name:      "think",
							Arguments: `{}`,
						},
					}},
				},
			}, nil
		},
	}

	thinkTool := &tools.MockTool{
		NameFn:        func() string { return "think" },
		DescriptionFn: func() string { return "think tool" },
		ParametersFn:  func() map[string]interface{} { return map[string]interface{}{} },
		ExecuteFn: func(_ context.Context, _ map[string]any) (*tools.Result, error) {
			return &tools.Result{Success: true, Data: "ok"}, nil
		},
	}

	reg := tools.NewRegistry()
	reg.Register(thinkTool)

	agent := New("test-loop", provider, reg, Config{
		MaxIterations: 3,
		Model:         "test-model",
	})

	result, err := agent.RunSync(context.Background(), "loop test")
	require.Error(t, err)
	assert.ErrorIs(t, result.Error, ErrMaxIterations)
}

func TestSubAgentRunAsync(t *testing.T) {
	provider := &MockProvider{
		CompleteFn: func(_ context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
			return &llm.CompletionResponse{
				Message: llm.Message{Role: llm.RoleAssistant, Content: "async done"},
			}, nil
		},
	}
	reg := tools.NewRegistry()
	agent := New("async-test", provider, reg, Config{Model: "test-model"})

	ch := agent.Run(context.Background(), "async query")
	result := <-ch
	assert.NoError(t, result.Error)
	assert.Equal(t, "async done", result.Content)
}

func TestPoolSpawnAndCount(t *testing.T) {
	provider := &MockProvider{}
	reg := tools.NewRegistry()
	pool := NewPool(provider, reg, Config{Model: "test-model"})

	assert.Equal(t, 0, pool.Count())

	ch := pool.Spawn(context.Background(), "agent-1", "do something", nil)
	result := <-ch
	assert.NoError(t, result.Error)
	assert.Equal(t, 1, pool.Count())

	got, ok := pool.Get("agent-1")
	require.True(t, ok)
	require.NotNil(t, got)

	pool.Remove("agent-1")
	assert.Equal(t, 0, pool.Count())

	_, ok = pool.Get("agent-1")
	assert.False(t, ok)
}

func TestPoolSpawnWithCustomConfig(t *testing.T) {
	provider := &MockProvider{}
	reg := tools.NewRegistry()
	pool := NewPool(provider, reg, Config{Model: "default-model"})

	customCfg := Config{
		SystemPrompt: "custom",
		Model:        "custom-model",
	}

	ch := pool.Spawn(context.Background(), "custom", "query", &customCfg)
	result := <-ch
	assert.NoError(t, result.Error)

	agent, ok := pool.Get("custom")
	require.True(t, ok)
	msgs := agent.Messages()
	require.GreaterOrEqual(t, len(msgs), 1)
	assert.Equal(t, "custom", msgs[0].Content)
}

func TestPoolConcurrentSpawn(t *testing.T) {
	provider := &MockProvider{}
	reg := tools.NewRegistry()
	pool := NewPool(provider, reg, Config{Model: "test-model"})

	var wg sync.WaitGroup
	n := 10

	for i := 0; i < n; i++ {
		wg.Add(1)
		go func(id int) {
			defer wg.Done()
			name := "agent-" + string(rune('0'+id))
			ch := pool.Spawn(context.Background(), name, "query", nil)
			<-ch
		}(i)
	}
	wg.Wait()

	assert.Equal(t, n, pool.Count())
}

func TestPoolRemoveNonexistent(t *testing.T) {
	pool := NewPool(nil, nil, Config{})
	pool.Remove("nonexistent")
	assert.Equal(t, 0, pool.Count())
}
