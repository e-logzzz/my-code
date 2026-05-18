package python

import (
	"context"
	"fmt"

	"my-code/internal/ipc"
)

// Client предоставляет типизированную обёртку над IPC клиентом.
type Client struct {
	ipc *ipc.Client
}

// NewClient создаёт новый Python Client.
func NewClient(ctx context.Context) (*Client, error) {
	ipcClient, err := ipc.NewClient(ctx)
	if err != nil {
		return nil, fmt.Errorf("python: failed to create ipc client: %w", err)
	}
	return &Client{ipc: ipcClient}, nil
}

// Close закрывает IPC соединение.
func (c *Client) Close() error {
	return c.ipc.Close()
}

// ---------------------------------------------------------------------------
// Health
// ---------------------------------------------------------------------------

// Ping отправляет ping-запрос для проверки работоспособности sidecar.
func (c *Client) Ping(ctx context.Context) (string, error) {
	var result string
	if err := c.ipc.Call(ctx, "ping", nil, &result); err != nil {
		return "", err
	}
	return result, nil
}

// SidecarInfo возвращает информацию о Python sidecar.
func (c *Client) SidecarInfo(ctx context.Context) (*SidecarInfo, error) {
	var result SidecarInfo
	if err := c.ipc.Call(ctx, "sidecar.info", nil, &result); err != nil {
		return nil, err
	}
	return &result, nil
}

// ---------------------------------------------------------------------------
// AST
// ---------------------------------------------------------------------------

// AnalyzeAST выполняет AST-анализ файла.
func (c *Client) AnalyzeAST(ctx context.Context, filePath string) (*ASTResult, error) {
	params := map[string]any{"file_path": filePath}
	var result ASTResult
	if err := c.ipc.Call(ctx, "ast.analyze", params, &result); err != nil {
		return nil, err
	}
	return &result, nil
}

// ---------------------------------------------------------------------------
// Git
// ---------------------------------------------------------------------------

// GitIsRepo проверяет, является ли текущая директория git-репозиторием.
func (c *Client) GitIsRepo(ctx context.Context) (bool, error) {
	var result bool
	if err := c.ipc.Call(ctx, "git.is_repo", nil, &result); err != nil {
		return false, err
	}
	return result, nil
}

// GitDiff возвращает diff текущих изменений.
func (c *Client) GitDiff(ctx context.Context) (*GitDiffResult, error) {
	var result GitDiffResult
	if err := c.ipc.Call(ctx, "git.diff", nil, &result); err != nil {
		return nil, err
	}
	return &result, nil
}

// GitCommit создаёт коммит с указанным сообщением.
func (c *Client) GitCommit(ctx context.Context, message string) (*GitCommitResult, error) {
	params := map[string]any{"message": message}
	var result GitCommitResult
	if err := c.ipc.Call(ctx, "git.commit", params, &result); err != nil {
		return nil, err
	}
	return &result, nil
}

// GitCreatePR создаёт Pull Request.
func (c *Client) GitCreatePR(ctx context.Context) (*GitPRResult, error) {
	var result GitPRResult
	if err := c.ipc.Call(ctx, "git.create_pr", nil, &result); err != nil {
		return nil, err
	}
	return &result, nil
}

// ---------------------------------------------------------------------------
// Ollama
// ---------------------------------------------------------------------------

// OllamaCheckRunning проверяет, запущен ли Ollama сервер.
func (c *Client) OllamaCheckRunning(ctx context.Context, baseURL string) (bool, error) {
	params := map[string]any{"base_url": baseURL}
	var result bool
	if err := c.ipc.Call(ctx, "ollama.check_running", params, &result); err != nil {
		return false, err
	}
	return result, nil
}

// OllamaEnsure проверяет и запускает Ollama, возвращает список доступных моделей.
func (c *Client) OllamaEnsure(ctx context.Context, baseURL string, timeout int, model string, autoStart bool) ([]string, error) {
	params := map[string]any{
		"base_url":   baseURL,
		"timeout":    timeout,
		"model":      model,
		"auto_start": autoStart,
	}
	var result []string
	if err := c.ipc.Call(ctx, "ollama.ensure", params, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// OllamaEnsureModel проверяет наличие модели и при необходимости загружает её.
func (c *Client) OllamaEnsureModel(ctx context.Context, modelName string, baseURL string, autoPull bool) (bool, error) {
	params := map[string]any{
		"model_name": modelName,
		"base_url":   baseURL,
		"auto_pull":  autoPull,
	}
	var result bool
	if err := c.ipc.Call(ctx, "ollama.ensure_model", params, &result); err != nil {
		return false, err
	}
	return result, nil
}

// OllamaGetModels возвращает список доступных моделей Ollama.
func (c *Client) OllamaGetModels(ctx context.Context, baseURL string) ([]string, error) {
	params := map[string]any{"base_url": baseURL}
	var result []string
	if err := c.ipc.Call(ctx, "ollama.get_models", params, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// OllamaFindBinary ищет исполняемый файл Ollama в системе.
// Возвращает nil, если бинарник не найден.
func (c *Client) OllamaFindBinary(ctx context.Context) (*string, error) {
	var result *string
	if err := c.ipc.Call(ctx, "ollama.find_binary", nil, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// ---------------------------------------------------------------------------
// Project Context
// ---------------------------------------------------------------------------

// ProjectContextFind ищет контекст проекта.
// Возвращает nil, если контекст не найден.
func (c *Client) ProjectContextFind(ctx context.Context, maxSize int) (*ProjectContext, error) {
	params := map[string]any{"max_size": maxSize}
	var result *ProjectContext
	if err := c.ipc.Call(ctx, "project_context.find", params, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// ---------------------------------------------------------------------------
// File Diff
// ---------------------------------------------------------------------------

// FileDiffSnapshotBefore делает снепшот файла перед изменениями.
func (c *Client) FileDiffSnapshotBefore(ctx context.Context, filePath string) error {
	params := map[string]any{"file_path": filePath}
	return c.ipc.Call(ctx, "file_diff.snapshot_before", params, nil)
}

// FileDiffRecordChange записывает изменение файла.
func (c *Client) FileDiffRecordChange(ctx context.Context, filePath, newContent, toolName string) (*FileDiffResult, error) {
	params := map[string]any{
		"file_path":   filePath,
		"new_content": newContent,
		"tool_name":   toolName,
	}
	var result *FileDiffResult
	if err := c.ipc.Call(ctx, "file_diff.record_change", params, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// FileDiffGetSessionDiffs возвращает все изменения в текущей сессии.
func (c *Client) FileDiffGetSessionDiffs(ctx context.Context) ([]FileDiffResult, error) {
	var result []FileDiffResult
	if err := c.ipc.Call(ctx, "file_diff.get_session_diffs", nil, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// FileDiffClear очищает все изменения в текущей сессии.
func (c *Client) FileDiffClear(ctx context.Context) error {
	return c.ipc.Call(ctx, "file_diff.clear", nil, nil)
}

// ---------------------------------------------------------------------------
// Permissions
// ---------------------------------------------------------------------------

// PermissionsValidateInput проверяет входные параметры инструмента.
func (c *Client) PermissionsValidateInput(ctx context.Context, toolName string, params map[string]any) ([]string, error) {
	reqParams := map[string]any{
		"tool_name": toolName,
		"params":    params,
	}
	var result []string
	if err := c.ipc.Call(ctx, "permissions.validate_input", reqParams, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// PermissionsCheck проверяет разрешения для выполнения инструмента.
func (c *Client) PermissionsCheck(ctx context.Context, toolName string, toolReadOnly bool, toolParams map[string]any, planFile string) (string, error) {
	reqParams := map[string]any{
		"tool_name":      toolName,
		"tool_read_only": toolReadOnly,
		"tool_params":    toolParams,
		"plan_file":      planFile,
	}
	var result string
	if err := c.ipc.Call(ctx, "permissions.check", reqParams, &result); err != nil {
		return "", err
	}
	return result, nil
}

// ---------------------------------------------------------------------------
// Security
// ---------------------------------------------------------------------------

// SecurityScanText сканирует текст на наличие угроз безопасности.
// Возвращает nil, если угроз не найдено.
func (c *Client) SecurityScanText(ctx context.Context, text, sourceName string) (*string, error) {
	params := map[string]any{
		"text":        text,
		"source_name": sourceName,
	}
	var result *string
	if err := c.ipc.Call(ctx, "security.scan_text", params, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// ---------------------------------------------------------------------------
// Session
// ---------------------------------------------------------------------------

// SessionList возвращает список сессий.
func (c *Client) SessionList(ctx context.Context, limit int) ([]SessionEntry, error) {
	params := map[string]any{"limit": limit}
	var result []SessionEntry
	if err := c.ipc.Call(ctx, "session.list", params, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// SessionSave сохраняет сообщения в сессию и возвращает ID сессии.
func (c *Client) SessionSave(ctx context.Context, messages []LLMMessage, model, provider, sessionID string) (string, error) {
	params := map[string]any{
		"messages":   messages,
		"model":      model,
		"provider":   provider,
		"session_id": sessionID,
	}
	var result string
	if err := c.ipc.Call(ctx, "session.save", params, &result); err != nil {
		return "", err
	}
	return result, nil
}

// SessionLoad загружает сообщения сессии.
func (c *Client) SessionLoad(ctx context.Context, sessionID string) ([]LLMMessage, error) {
	params := map[string]any{"session_id": sessionID}
	var result []LLMMessage
	if err := c.ipc.Call(ctx, "session.load", params, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// SessionDelete удаляет сессию.
func (c *Client) SessionDelete(ctx context.Context, sessionID string) (bool, error) {
	params := map[string]any{"session_id": sessionID}
	var result bool
	if err := c.ipc.Call(ctx, "session.delete", params, &result); err != nil {
		return false, err
	}
	return result, nil
}

// SessionSearch ищет сессии по запросу.
func (c *Client) SessionSearch(ctx context.Context, query string, limit int) ([]SessionEntry, error) {
	params := map[string]any{
		"query": query,
		"limit": limit,
	}
	var result []SessionEntry
	if err := c.ipc.Call(ctx, "session.search", params, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// SessionRename переименовывает сессию.
func (c *Client) SessionRename(ctx context.Context, sessionID, title string) (bool, error) {
	params := map[string]any{
		"session_id": sessionID,
		"title":      title,
	}
	var result bool
	if err := c.ipc.Call(ctx, "session.rename", params, &result); err != nil {
		return false, err
	}
	return result, nil
}

// SessionCheckpoints возвращает список контрольных точек сессии.
func (c *Client) SessionCheckpoints(ctx context.Context, sessionID string) ([]string, error) {
	params := map[string]any{"session_id": sessionID}
	var result []string
	if err := c.ipc.Call(ctx, "session.checkpoints", params, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// SessionRestoreCheckpoint восстанавливает контрольную точку.
func (c *Client) SessionRestoreCheckpoint(ctx context.Context, checkpointPath string) (*string, error) {
	params := map[string]any{"checkpoint_path": checkpointPath}
	var result *string
	if err := c.ipc.Call(ctx, "session.restore_checkpoint", params, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// ---------------------------------------------------------------------------
// Memory
// ---------------------------------------------------------------------------

// MemoryList возвращает список записей памяти для указанной области видимости.
func (c *Client) MemoryList(ctx context.Context, scope string) ([]MemoryEntry, error) {
	params := map[string]any{"scope": scope}
	var result []MemoryEntry
	if err := c.ipc.Call(ctx, "memory.list", params, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// MemorySave сохраняет запись в память.
func (c *Client) MemorySave(ctx context.Context, entry MemoryEntryInput) error {
	params := map[string]any{"entry": entry}
	return c.ipc.Call(ctx, "memory.save", params, nil)
}

// MemorySearch ищет записи в памяти по запросу.
func (c *Client) MemorySearch(ctx context.Context, query string) ([]MemoryEntry, error) {
	params := map[string]any{"query": query}
	var result []MemoryEntry
	if err := c.ipc.Call(ctx, "memory.search", params, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// MemoryDelete удаляет запись из памяти.
func (c *Client) MemoryDelete(ctx context.Context, name, scope string) (bool, error) {
	params := map[string]any{
		"name":  name,
		"scope": scope,
	}
	var result bool
	if err := c.ipc.Call(ctx, "memory.delete", params, &result); err != nil {
		return false, err
	}
	return result, nil
}

// MemoryConsolidate запускает консолидацию памяти.
func (c *Client) MemoryConsolidate(ctx context.Context) (*ConsolidateResult, error) {
	var result ConsolidateResult
	if err := c.ipc.Call(ctx, "memory.consolidate", nil, &result); err != nil {
		return nil, err
	}
	return &result, nil
}

// MemoryPrune запускает очистку устаревших записей памяти.
func (c *Client) MemoryPrune(ctx context.Context, maxAgeDays int, scope string) (*PruneResult, error) {
	params := map[string]any{
		"max_age_days": maxAgeDays,
		"scope":        scope,
	}
	var result PruneResult
	if err := c.ipc.Call(ctx, "memory.prune", params, &result); err != nil {
		return nil, err
	}
	return &result, nil
}

// ---------------------------------------------------------------------------
// Skill
// ---------------------------------------------------------------------------

// SkillList возвращает список доступных навыков.
func (c *Client) SkillList(ctx context.Context) ([]SkillEntry, error) {
	var result []SkillEntry
	if err := c.ipc.Call(ctx, "skill.list", nil, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// ---------------------------------------------------------------------------
// MCP
// ---------------------------------------------------------------------------

// MCPListTools возвращает список доступных MCP инструментов.
func (c *Client) MCPListTools(ctx context.Context) ([]MCPTool, error) {
	var result []MCPTool
	if err := c.ipc.Call(ctx, "mcp.list_tools", nil, &result); err != nil {
		return nil, err
	}
	return result, nil
}

// MCPCallTool вызывает MCP инструмент с указанными аргументами.
func (c *Client) MCPCallTool(ctx context.Context, name string, args map[string]any) (string, error) {
	params := map[string]any{
		"name": name,
		"args": args,
	}
	var result string
	if err := c.ipc.Call(ctx, "mcp.call_tool", params, &result); err != nil {
		return "", err
	}
	return result, nil
}
