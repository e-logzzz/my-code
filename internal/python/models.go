// Package python содержит типизированные структуры данных для общения с Python sidecar.
package python

// SidecarInfo содержит информацию о Python sidecar.
type SidecarInfo struct {
	Version       string   `json:"version"`
	Methods       []string `json:"methods"`
	PythonVersion string   `json:"python_version"`
}

// ASTResult содержит результат AST-анализа файла.
type ASTResult struct {
	Raw map[string]interface{} `json:"raw"`
}

// GitDiffResult содержит результат git diff.
type GitDiffResult struct {
	Files []FileDiff `json:"files"`
}

// FileDiff содержит diff одного файла.
type FileDiff struct {
	Path    string `json:"path"`
	Added   string `json:"added"`
	Removed string `json:"removed"`
	Content string `json:"content"`
}

// GitCommitResult содержит результат git commit.
type GitCommitResult struct {
	Success bool   `json:"success"`
	Hash    string `json:"hash"`
	Message string `json:"message"`
}

// GitPRResult содержит результат создания PR.
type GitPRResult struct {
	URL string `json:"url"`
}

// ProjectContext содержит контекст проекта (файл и его содержимое).
type ProjectContext struct {
	FilePath string `json:"file_path"`
	Content  string `json:"content"`
	Size     int    `json:"size"`
}

// FileDiffResult содержит статистику изменений в файле.
type FileDiffResult struct {
	Path    string `json:"path"`
	Added   int    `json:"added"`
	Removed int    `json:"removed"`
}

// SessionEntry содержит информацию о сессии.
type SessionEntry struct {
	ID           string `json:"id"`
	Title        string `json:"title"`
	Model        string `json:"model"`
	Provider     string `json:"provider"`
	MessageCount string `json:"message_count"`
	CreatedAt    string `json:"created_at"`
	UpdatedAt    string `json:"updated_at"`
}

// LLMMessage представляет сообщение в чате с LLM.
type LLMMessage struct {
	Role       string     `json:"role"`
	Content    string     `json:"content"`
	ToolCallID *string    `json:"tool_call_id,omitempty"`
	Name       *string    `json:"name,omitempty"`
	ToolCalls  []ToolCall `json:"tool_calls,omitempty"`
}

// ToolCall представляет вызов инструмента LLM.
type ToolCall struct {
	ID       string           `json:"id"`
	Type     string           `json:"type"`
	Function ToolCallFunction `json:"function"`
}

// ToolCallFunction содержит имя и аргументы вызова инструмента.
type ToolCallFunction struct {
	Name      string `json:"name"`
	Arguments string `json:"arguments"`
}

// MemoryEntry содержит запись памяти.
type MemoryEntry struct {
	Name      string   `json:"name"`
	Content   string   `json:"content"`
	Type      string   `json:"type"`
	Scope     string   `json:"scope"`
	Tags      []string `json:"tags"`
	CreatedAt string   `json:"created_at"`
	UpdatedAt string   `json:"updated_at"`
}

// MemoryEntryInput содержит входные данные для сохранения памяти.
type MemoryEntryInput struct {
	Name    string   `json:"name"`
	Content string   `json:"content"`
	Type    string   `json:"type"`
	Scope   string   `json:"scope"`
	Tags    []string `json:"tags"`
}

// ConsolidateResult содержит результат консолидации памяти.
type ConsolidateResult struct {
	Actions []string `json:"actions"`
	Summary string   `json:"summary"`
}

// PruneResult содержит результат очистки памяти.
type PruneResult struct {
	Deleted int    `json:"deleted"`
	Summary string `json:"summary"`
}

// SkillEntry содержит информацию о навыке.
type SkillEntry struct {
	Name        string `json:"name"`
	Description string `json:"description"`
	Version     string `json:"version"`
}

// MCPTool содержит информацию об инструменте MCP.
type MCPTool struct {
	Name        string                 `json:"name"`
	Description string                 `json:"description"`
	InputSchema map[string]interface{} `json:"input_schema"`
}
