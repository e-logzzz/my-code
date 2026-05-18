// Package agent — основной цикл агента (state machine).
package agent

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"strings"

	"my-code/internal/llm"
	"my-code/internal/tools"
	"my-code/internal/ui"
)

// State — состояние цикла агента.
type State int

const (
	StateIdle          State = iota // ожидание ввода
	StateThinking                   // LLM обрабатывает запрос
	StateAwaitingTool               // LLM вызвала инструмент, ждём результат
	StateResponding                 // LLM выводит ответ (stream)
	StateDone                       // завершено
)

func (s State) String() string {
	switch s {
	case StateIdle:
		return "idle"
	case StateThinking:
		return "thinking"
	case StateAwaitingTool:
		return "awaiting_tool"
	case StateResponding:
		return "responding"
	case StateDone:
		return "done"
	default:
		return "unknown"
	}
}

// ErrMaxIterations — превышено максимальное количество итераций.
var ErrMaxIterations = errors.New("agent: превышено максимальное количество итераций (возможно, бесконечный цикл инструментов)")

// DefaultSystemPrompt — системный промпт по умолчанию.
const DefaultSystemPrompt = `Ты — my-code, локальный AI-ассистент для работы с кодом.
Ты помогаешь пользователю писать, читать, рефакторить и анализировать код.
Используй инструменты (read, write, edit, glob, grep, think, bash) для работы с файлами.
Отвечай кратко и по делу. Если нужно больше контекста — используй инструменты.`

// LoopConfig — конфигурация цикла агента.
type LoopConfig struct {
	Model            string
	Temperature      float64
	MaxTokens        int
	MaxIterations    int
	SystemPrompt     string
	SessionPersister SessionPersister // опционально
}

// DefaultConfig возвращает конфигурацию по умолчанию.
func DefaultConfig() LoopConfig {
	return LoopConfig{
		Model:         "gpt-4",
		Temperature:   0.7,
		MaxTokens:     4096,
		MaxIterations: 25,
		SystemPrompt:  DefaultSystemPrompt,
	}
}

// Loop — основной цикл ассистента (state machine).
type Loop struct {
	provider llm.Provider
	tools    *tools.Registry
	config   LoopConfig

	messages      []llm.Message
	state         State
	maxIterations int

	guard        *LoopGuard
	nudges       *NudgeStrategy
	compact      *CompactStrategy
	loopDetected bool
	iteration    int

	sessionID string
}

// New создаёт новый цикл агента.
func New(provider llm.Provider, tools *tools.Registry, config LoopConfig) *Loop {
	if config.MaxIterations <= 0 {
		config.MaxIterations = 25
	}
	if config.SystemPrompt == "" {
		config.SystemPrompt = DefaultSystemPrompt
	}

	l := &Loop{
		provider:      provider,
		tools:         tools,
		config:        config,
		maxIterations: config.MaxIterations,
		guard:         NewLoopGuard(),
		nudges:        NewNudgeStrategy(),
		compact:       NewCompactStrategy(),
	}

	l.messages = append(l.messages, llm.Message{
		Role:    llm.RoleSystem,
		Content: config.SystemPrompt,
	})

	return l
}

// AddSystemMessage добавляет системное сообщение в историю.
func (l *Loop) AddSystemMessage(content string) {
	l.messages = append(l.messages, llm.Message{Role: llm.RoleSystem, Content: content})
}

// AddMessage добавляет произвольное сообщение в историю.
func (l *Loop) AddMessage(msg llm.Message) {
	l.messages = append(l.messages, msg)
}

// Reset очищает историю, оставляя только системные сообщения.
func (l *Loop) Reset() {
	var system []llm.Message
	for _, m := range l.messages {
		if m.Role == llm.RoleSystem {
			system = append(system, m)
		}
	}
	l.messages = system
	l.state = StateIdle
	l.guard.Reset()
	l.loopDetected = false
	l.iteration = 0
}

// History возвращает копию истории сообщений.
func (l *Loop) History() []llm.Message {
	result := make([]llm.Message, len(l.messages))
	copy(result, l.messages)
	return result
}

// SaveSession сохраняет текущую историю в session store.
func (l *Loop) SaveSession(ctx context.Context) (string, error) {
	if l.config.SessionPersister == nil {
		return "", nil
	}
	return l.config.SessionPersister.Save(ctx, l.messages, l.config.Model, l.provider.Name(), l.sessionID)
}

// LoadSession загружает историю сессии.
func (l *Loop) LoadSession(ctx context.Context, sessionID string) error {
	if l.config.SessionPersister == nil {
		return nil
	}
	messages, err := l.config.SessionPersister.Load(ctx, sessionID)
	if err != nil {
		return err
	}
	l.messages = messages
	l.sessionID = sessionID
	return nil
}

// SessionID возвращает ID текущей сессии.
func (l *Loop) SessionID() string { return l.sessionID }

// State возвращает текущее состояние цикла.
func (l *Loop) State() State {
	return l.state
}

// buildRequest собирает CompletionRequest из текущего состояния.
func (l *Loop) buildRequest(stream bool) llm.CompletionRequest {
	req := llm.CompletionRequest{
		Model:       l.config.Model,
		Messages:    l.messages,
		Temperature: l.config.Temperature,
		MaxTokens:   l.config.MaxTokens,
		Stream:      stream,
	}

	if l.tools != nil {
		toolDefs := l.tools.Definitions()
		llmDefs := make([]llm.ToolDef, len(toolDefs))
		for i, td := range toolDefs {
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
	}

	return req
}

// RunChat — полный цикл: user input -> LLM -> tools -> LLM -> ... -> ответ.
func (l *Loop) RunChat(ctx context.Context, userInput string) (*llm.CompletionResponse, error) {
	if l.provider == nil {
		return nil, errors.New("agent: LLM provider не настроен")
	}

	l.messages = append(l.messages, llm.Message{Role: llm.RoleUser, Content: userInput})
	l.state = StateThinking

	for i := 0; i < l.maxIterations; i++ {
		l.iteration = i + 1

		if loop, reason := l.guard.CheckDetect(); loop {
			_ = reason
			l.loopDetected = true
		}

		if l.iteration > 3 || l.loopDetected {
			if nudge := l.nudges.GetNudge(l.iteration, l.loopDetected); nudge != "" {
				l.messages = append(l.messages, llm.Message{
					Role:    llm.RoleUser,
					Content: nudge,
				})
			}
		}

		if l.compact.ShouldCompact(l.messages) {
			compacted, _ := l.compact.Compact(l.messages)
			if len(compacted) == 0 {
				compacted = append(compacted, llm.Message{
					Role:    llm.RoleSystem,
					Content: l.config.SystemPrompt,
				})
			}
			l.messages = compacted
		}

		resp, err := l.provider.Complete(ctx, l.buildRequest(false))
		if err != nil {
			return nil, fmt.Errorf("agent: ошибка LLM: %w", err)
		}

		l.messages = append(l.messages, resp.Message)

		if len(resp.Message.ToolCalls) > 0 {
			l.state = StateAwaitingTool
			if err := l.executeToolCalls(ctx, resp.Message.ToolCalls); err != nil {
				return nil, err
			}
			l.state = StateThinking
			continue
		}

		l.state = StateDone
		return resp, nil
	}

	return nil, ErrMaxIterations
}

// RunChatStream — то же, что RunChat, но с поточным выводом текста через onToken.
// Для обнаружения tool_calls использует non-streaming Complete,
// а для финального текстового ответа — CompleteStream.
func (l *Loop) RunChatStream(ctx context.Context, userInput string, onToken func(string)) (*llm.CompletionResponse, error) {
	if l.provider == nil {
		return nil, errors.New("agent: LLM provider не настроен")
	}

	l.messages = append(l.messages, llm.Message{Role: llm.RoleUser, Content: userInput})
	l.state = StateThinking

	for i := 0; i < l.maxIterations; i++ {
		l.iteration = i + 1

		if loop, reason := l.guard.CheckDetect(); loop {
			_ = reason
			l.loopDetected = true
		}

		if l.iteration > 3 || l.loopDetected {
			if nudge := l.nudges.GetNudge(l.iteration, l.loopDetected); nudge != "" {
				l.messages = append(l.messages, llm.Message{
					Role:    llm.RoleUser,
					Content: nudge,
				})
			}
		}

		if l.compact.ShouldCompact(l.messages) {
			compacted, _ := l.compact.Compact(l.messages)
			if len(compacted) == 0 {
				compacted = append(compacted, llm.Message{
					Role:    llm.RoleSystem,
					Content: l.config.SystemPrompt,
				})
			}
			l.messages = compacted
		}

		resp, err := l.provider.Complete(ctx, l.buildRequest(false))
		if err != nil {
			return nil, fmt.Errorf("agent: ошибка LLM: %w", err)
		}

		if len(resp.Message.ToolCalls) > 0 {
			// Tool calls найдены — добавляем сообщение в историю и выполняем
			l.messages = append(l.messages, resp.Message)
			l.state = StateAwaitingTool
			if err := l.executeToolCalls(ctx, resp.Message.ToolCalls); err != nil {
				return nil, err
			}
			l.state = StateThinking
			continue
		}

		// Текстовый ответ — стримим его
		l.state = StateResponding

		var sb strings.Builder

		stream, err := l.provider.CompleteStream(ctx, l.buildRequest(true))
		if err != nil {
			return nil, fmt.Errorf("agent: ошибка стриминга LLM: %w", err)
		}

		for event := range stream {
			if event.Error != nil {
				return nil, fmt.Errorf("agent: ошибка в стриме: %w", event.Error)
			}
			sb.WriteString(event.Content)
			if onToken != nil {
				onToken(event.Content)
			}
		}

		// Добавляем собранный ответ в историю
		content := sb.String()
		l.messages = append(l.messages, llm.Message{
			Role:    llm.RoleAssistant,
			Content: content,
		})

		l.state = StateDone
		return &llm.CompletionResponse{
			Message: llm.Message{Role: llm.RoleAssistant, Content: content},
			Usage:   resp.Usage,
		}, nil
	}

	return nil, ErrMaxIterations
}

// executeToolCalls выполняет цепочку tool_calls и добавляет результаты в историю.
func (l *Loop) executeToolCalls(ctx context.Context, calls []llm.ToolCall) error {
	for _, call := range calls {
		var args map[string]any
		if err := json.Unmarshal(call.Function.Arguments, &args); err != nil {
			l.messages = append(l.messages, llm.Message{
				Role:       llm.RoleTool,
				ToolCallID: call.ID,
				Content:    fmt.Sprintf("Ошибка парсинга аргументов: %v", err),
			})
			continue
		}

		l.guard.Record(call.Function.Name, args)

		result, err := l.tools.ExecuteByName(ctx, call.Function.Name, args)
		if err != nil {
			l.messages = append(l.messages, llm.Message{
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

		l.messages = append(l.messages, llm.Message{
			Role:       llm.RoleTool,
			ToolCallID: call.ID,
			Name:       call.Function.Name,
			Content:    content,
		})
	}
	return nil
}

// HandleUserInput implements ui.AgentBridge.
func (l *Loop) HandleUserInput(ctx context.Context, input string, onToken func(string)) error {
	_, err := l.RunChatStream(ctx, input, onToken)
	return err
}

// Run запускает цикл с UI: читает ввод, запускает RunChatStream, выводит ответ.
func (l *Loop) Run(ctx context.Context, ui ui.UI) error {
	for {
		input, err := ui.Input("> ")
		if err != nil {
			return fmt.Errorf("agent: ошибка ввода: %w", err)
		}

		input = strings.TrimSpace(input)
		if input == "" {
			continue
		}

		switch {
		case input == "/exit" || input == "/quit":
			return nil
		case input == "/reset":
			l.Reset()
			ui.Print("Диалог сброшен.")
			continue
		case strings.HasPrefix(input, "/"):
			ui.Print(fmt.Sprintf("Неизвестная команда: %s", input))
			continue
		}

		ui.Print("🤔 Думаю...\n")

		_, err = l.RunChatStream(ctx, input, func(token string) {
			ui.PrintRaw(token)
		})
		if err != nil {
			if errors.Is(err, ErrMaxIterations) {
				ui.Print("\n⚠️ Превышено максимальное количество итераций. Используйте /reset чтобы начать заново.\n")
				continue
			}
			return fmt.Errorf("agent: %w", err)
		}

		ui.Print("\n")
	}
}
