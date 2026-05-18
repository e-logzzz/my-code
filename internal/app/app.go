// Package app — склейка всех компонентов приложения.
package app

import (
	"context"
	"fmt"
	"log"
	"os"
	"strings"

	"my-code/internal/agent"
	"my-code/internal/config"
	"my-code/internal/llm"
	"my-code/internal/mcp"
	"my-code/internal/memory"
	"my-code/internal/permissions"
	"my-code/internal/python"
	"my-code/internal/skill"
	"my-code/internal/subagent"
	"my-code/internal/tools"
	"my-code/internal/ui"
)

// App содержит все компоненты приложения.
type App struct {
	// Python sidecar (опционально)
	Python *python.Client
	// Go-native компоненты
	Config      *config.Config
	LLM         llm.Provider
	Tools       *tools.Registry
	Permissions permissions.Checker
	Agent       *agent.Loop
	SubAgents   *subagent.Pool
	Memory      *memory.Store
	MCP         *mcp.Manager
	SkillLoader *skill.Loader
	SkillExec   *skill.Executor
	UI          ui.UI
	ConfigPath  string
	SessionID   string
	// Флаг наличия Python sidecar
	HasPython bool
}

// New создаёт новое приложение. Python sidecar — опционально.
func New(ctx context.Context, cfg *config.Config) (*App, error) {
	// --- Python sidecar (опционально) ---
	var pyClient *python.Client
	hasPython := false
	if py, err := python.NewClient(ctx); err == nil {
		pyClient = py
		hasPython = true
		pong, _ := pyClient.Ping(ctx)
		log.Printf("Python sidecar ready: %s", pong)
	} else {
		log.Printf("Python sidecar not available (optional): %v", err)
	}

	// --- Инструменты ---
	toolReg := tools.NewRegistry()

	// Go-native инструменты (всегда доступны)
	toolReg.Register(&tools.ReadTool{})
	toolReg.Register(&tools.WriteTool{})
	toolReg.Register(&tools.EditTool{})
	toolReg.Register(&tools.GlobTool{})
	toolReg.Register(&tools.GrepTool{})
	toolReg.Register(&tools.ThinkTool{})
	toolReg.Register(&tools.BashTool{})
	toolReg.Register(&tools.WebFetchTool{})
	toolReg.Register(&tools.DocsSearchTool{})

	// Python-sidecar инструменты (только если Python доступен)
	if hasPython {
		toolReg.Register(tools.NewGitDiffTool(pyClient))
		toolReg.Register(tools.NewGitCommitTool(pyClient))
		toolReg.Register(tools.NewGitCreatePRTool(pyClient))
		toolReg.Register(tools.NewASTAnalyzeTool(pyClient))
		toolReg.Register(tools.NewProjectContextTool(pyClient))
		toolReg.Register(tools.NewSecurityScanTool(pyClient))
		toolReg.Register(tools.NewOllamaCheckTool(pyClient))
		toolReg.Register(tools.NewOllamaModelsTool(pyClient))
	}

	// --- LLM ---
	baseURL := cfg.OpenAI.BaseURL
	if cfg.LLMProvider == "ollama" {
		baseURL = cfg.Ollama.URL
		// Убираем /v1 — Ollama-native API использует /api/chat, а не /v1/chat/completions
		baseURL = strings.TrimSuffix(strings.TrimSuffix(baseURL, "/v1"), "/")
	}
	llmProvider := llm.NewProvider(
		cfg.LLMProvider,
		cfg.OpenAI.APIKey,
		baseURL,
		cfg.LLMModel,
	)

	// --- Permissions ---
	permMode := permissions.ModeAlwaysAllow
	switch cfg.PermissionMode {
	case "always_deny":
		permMode = permissions.ModeAlwaysDeny
	case "ask":
		permMode = permissions.ModeAsk
	case "plan":
		permMode = permissions.ModePlan
	}
	permChecker, err := permissions.NewRealPermissions(permMode, ".my-code/permissions.yaml", pyClient)
	if err != nil {
		return nil, fmt.Errorf("app: не удалось создать permission checker: %w", err)
	}

	// --- Session Persister (через Python, опционально) ---
	var sessionPersister agent.SessionPersister
	if hasPython {
		sessionPersister = agent.NewSessionPersister(pyClient)
	}

	// --- Agent Loop ---
	agentLoop := agent.New(llmProvider, toolReg, agent.LoopConfig{
		Model:            cfg.LLMModel,
		Temperature:      cfg.Temperature,
		MaxTokens:        cfg.MaxTokens,
		MaxIterations:    25,
		SystemPrompt:     agent.DefaultSystemPrompt,
		SessionPersister: sessionPersister,
	})

	// --- Sub-Agents Pool ---
	subPool := subagent.NewPool(llmProvider, toolReg, subagent.Config{
		SystemPrompt:  "Ты — sub-agent, выполняющий специализированную задачу.",
		MaxIterations: 15,
		Model:         cfg.LLMModel,
		Temperature:   cfg.Temperature,
	})

	// --- Memory Store (Go-native) ---
	cwd, _ := os.Getwd()
	memStore := memory.NewStore(cwd)

	// --- MCP Manager (Go-native) ---
	mcpManager := mcp.NewManager()
	// Загрузить MCP серверы из конфига
	if mcpCfg, err := mcp.LoadConfig(cwd + "/.my-code/mcp.json"); err == nil {
		for name, cfg := range mcpCfg {
			if c, err := mcp.NewClient(ctx, cfg); err == nil {
				mcpManager.AddClient(name, c)
				log.Printf("MCP server %q connected", name)
			} else {
				log.Printf("MCP server %q failed: %v", name, err)
			}
		}
	}

	// --- Skill System (Go-native) ---
	skillLoader := skill.NewLoader(cwd)
	skillExec := skill.NewExecutor(subPool)

	return &App{
		Python:      pyClient,
		HasPython:   hasPython,
		Config:      cfg,
		LLM:         llmProvider,
		Tools:       toolReg,
		Permissions: permChecker,
		Agent:       agentLoop,
		SubAgents:   subPool,
		Memory:      memStore,
		MCP:         mcpManager,
		SkillLoader: skillLoader,
		SkillExec:   skillExec,
		ConfigPath:  cfgFileUsed(cfg),
	}, nil
}

// Close закрывает Python sidecar и освобождает ресурсы.
func (a *App) Close() error {
	if a.UI != nil {
		if err := a.UI.Close(); err != nil {
			return fmt.Errorf("app: ошибка при закрытии UI: %w", err)
		}
	}
	// MCP серверы
	if a.MCP != nil {
		for _, name := range []string{} { // имена неизвестны, Manager.Close() не реализован
			_ = name
		}
	}
	// Python sidecar (опционально)
	if a.Python != nil {
		return a.Python.Close()
	}
	return nil
}

// IsReady проверяет, что все необходимые компоненты инициализированы.
func (a *App) IsReady() bool {
	return a.Config != nil &&
		a.Tools != nil &&
		a.Agent != nil
}

// SetupUI подключает TUI к Agent Loop.
func (a *App) SetupUI(t *ui.TUI) {
	t.SetAgent(a.Agent)
	a.UI = t
}

// cfgFileUsed возвращает путь к конфигу (или пустую строку).
func cfgFileUsed(cfg *config.Config) string {
	return ""
}
