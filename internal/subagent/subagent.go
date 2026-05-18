package subagent

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"sync"

	"my-code/internal/llm"
	"my-code/internal/tools"
)

var ErrMaxIterations = errors.New("subagent: превышено максимальное количество итераций")

const defaultMaxIterations = 15

type Config struct {
	SystemPrompt  string
	Tools         []string
	MaxIterations int
	Model         string
	Temperature   float64
}

type Result struct {
	Content  string
	Messages []llm.Message
	Error    error
}

type Agent struct {
	id       string
	provider llm.Provider
	registry *tools.Registry
	config   Config

	mu       sync.Mutex
	messages []llm.Message
}

func New(id string, provider llm.Provider, registry *tools.Registry, config Config) *Agent {
	msgs := make([]llm.Message, 0)
	if config.SystemPrompt != "" {
		msgs = append(msgs, llm.Message{Role: llm.RoleSystem, Content: config.SystemPrompt})
	}
	return &Agent{
		id:       id,
		provider: provider,
		registry: registry,
		config:   config,
		messages: msgs,
	}
}

func (a *Agent) Run(ctx context.Context, query string) <-chan Result {
	ch := make(chan Result, 1)
	go func() {
		ch <- a.runSync(ctx, query)
	}()
	return ch
}

func (a *Agent) RunSync(ctx context.Context, query string) (Result, error) {
	result := a.runSync(ctx, query)
	return result, result.Error
}

func (a *Agent) Messages() []llm.Message {
	a.mu.Lock()
	defer a.mu.Unlock()
	result := make([]llm.Message, len(a.messages))
	copy(result, a.messages)
	return result
}

func (a *Agent) runSync(ctx context.Context, query string) Result {
	a.mu.Lock()
	msgs := make([]llm.Message, len(a.messages))
	copy(msgs, a.messages)
	a.mu.Unlock()

	msgs = append(msgs, llm.Message{Role: llm.RoleUser, Content: query})

	maxIter := a.config.MaxIterations
	if maxIter <= 0 {
		maxIter = defaultMaxIterations
	}

	for i := 0; i < maxIter; i++ {
		req := a.buildRequest(msgs)
		resp, err := a.provider.Complete(ctx, req)
		if err != nil {
			return Result{Error: fmt.Errorf("subagent: ошибка LLM: %w", err), Messages: msgs}
		}

		msgs = append(msgs, resp.Message)

		if len(resp.Message.ToolCalls) > 0 {
			if err := a.executeToolCalls(ctx, resp.Message.ToolCalls, &msgs); err != nil {
				return Result{Error: err, Messages: msgs}
			}
			continue
		}

		a.mu.Lock()
		a.messages = msgs
		a.mu.Unlock()

		return Result{Content: resp.Message.Content, Messages: msgs}
	}

	return Result{Error: ErrMaxIterations, Messages: msgs}
}

func (a *Agent) buildRequest(messages []llm.Message) llm.CompletionRequest {
	req := llm.CompletionRequest{
		Model:       a.config.Model,
		Messages:    messages,
		Temperature: a.config.Temperature,
	}

	if a.registry == nil {
		return req
	}

	defs := a.registry.Definitions()
	if a.config.Tools != nil {
		allowed := make(map[string]bool, len(a.config.Tools))
		for _, name := range a.config.Tools {
			allowed[name] = true
		}
		filtered := make([]tools.ToolDef, 0, len(defs))
		for _, d := range defs {
			if allowed[d.Function.Name] {
				filtered = append(filtered, d)
			}
		}
		defs = filtered
	}

	if len(defs) == 0 {
		return req
	}

	llmDefs := make([]llm.ToolDef, len(defs))
	for i, td := range defs {
		llmDefs[i] = llm.ToolDef{
			Type: td.Type,
			Function: llm.FunctionDef{
				Name:        td.Function.Name,
				Description: td.Function.Description,
				Parameters:  td.Function.Parameters,
			},
		}
	}
	req.Tools = llmDefs
	return req
}

func (a *Agent) executeToolCalls(ctx context.Context, calls []llm.ToolCall, msgs *[]llm.Message) error {
	for _, call := range calls {
		var args map[string]any
		if err := json.Unmarshal([]byte(call.Function.Arguments), &args); err != nil {
			*msgs = append(*msgs, llm.Message{
				Role:       llm.RoleTool,
				ToolCallID: call.ID,
				Content:    fmt.Sprintf("Ошибка парсинга аргументов: %v", err),
			})
			continue
		}

		result, err := a.registry.ExecuteByName(ctx, call.Function.Name, args)
		if err != nil {
			*msgs = append(*msgs, llm.Message{
				Role:       llm.RoleTool,
				ToolCallID: call.ID,
				Name:       call.Function.Name,
				Content:    fmt.Sprintf("Ошибка: %v", err),
			})
			continue
		}

		content := result.Data
		if result.Error != "" {
			content = result.Error
		}
		if len(content) > 10000 {
			content = content[:10000] + "\n... (результат обрезан)"
		}

		*msgs = append(*msgs, llm.Message{
			Role:       llm.RoleTool,
			ToolCallID: call.ID,
			Name:       call.Function.Name,
			Content:    content,
		})
	}
	return nil
}
