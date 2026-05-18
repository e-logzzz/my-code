package ui

import (
	"context"
	"fmt"
	"strings"

	"github.com/charmbracelet/bubbles/spinner"
	"github.com/charmbracelet/bubbles/textarea"
	"github.com/charmbracelet/bubbles/viewport"
	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
)

var (
	headerStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("#FFFFFF")).
			Background(lipgloss.Color("#7C3AED")).
			Padding(0, 1)

	userStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("#10B981"))

	assistantStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("#3B82F6"))

	errorStyle = lipgloss.NewStyle().
			Foreground(lipgloss.Color("#EF4444"))

	infoStyle = lipgloss.NewStyle().
			Foreground(lipgloss.Color("#6B7280"))

	greenStyle = lipgloss.NewStyle().
			Foreground(lipgloss.Color("#22C55E"))

	redStyle = lipgloss.NewStyle().
			Foreground(lipgloss.Color("#EF4444"))

	toolbarStyle = lipgloss.NewStyle().
			Foreground(lipgloss.Color("#9CA3AF")).
			Padding(0, 1)
)

type (
	UserMessage      struct{ Content string }
	AssistantMessage struct{ Content string }
	ErrorMessage     struct{ Err error }
	StatusMessage    struct{ Status string }
)

type chatMessage struct {
	role    string
	content string
}

type appendRawMsg struct {
	text string
}

type promptRequest struct {
	prompt string
	resp   chan string
}

type doneLoadingMsg struct{}

type Model struct {
	messages  []chatMessage
	viewport  viewport.Model
	textarea  textarea.Model
	spinner   spinner.Model
	loading   bool
	status    string
	err       error
	ready     bool
	width     int
	height    int

	promptCh  chan string
	inputMode bool
	agent     AgentBridge
	program   *tea.Program
	ctx       context.Context
}

func (m *Model) Init() tea.Cmd {
	return tea.Batch(
		m.textarea.Focus(),
		spinner.Tick,
	)
}

func (m *Model) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {
	case tea.WindowSizeMsg:
		m.width = msg.Width
		m.height = msg.Height

		headerH := 1
		toolbarH := 1
		textareaH := m.textarea.Height() + 3

		m.viewport.Width = msg.Width
		m.viewport.Height = max(0, msg.Height-headerH-toolbarH-textareaH)
		m.textarea.SetWidth(msg.Width)

		if !m.ready {
			m.ready = true
			m.messages = append(m.messages, chatMessage{
				role:    "status",
				content: "Добро пожаловать в my-code! Введите сообщение, чтобы начать.",
			})
			m.syncViewport()
		}

	case tea.KeyMsg:
		switch msg.Type {
		case tea.KeyCtrlC, tea.KeyCtrlD:
			return m, tea.Quit

		case tea.KeyEscape:
			if m.loading {
				m.loading = false
				return m, nil
			}

		case tea.KeyEnter:
			if m.inputMode && m.promptCh != nil {
				val := m.textarea.Value()
				m.textarea.Reset()
				m.textarea.Placeholder = "Введите сообщение..."
				m.inputMode = false
				ch := m.promptCh
				m.promptCh = nil
				ch <- val
				return m, nil
			}

			if m.loading {
				return m, nil
			}

			val := m.textarea.Value()
			if val == "" {
				return m, nil
			}

			m.textarea.Reset()

			switch {
			case val == "/exit" || val == "/quit":
				return m, tea.Quit
			case val == "/reset":
				if m.agent != nil {
					m.agent.Reset()
				}
				m.messages = nil
				m.messages = append(m.messages, chatMessage{role: "status", content: "Диалог сброшен."})
				m.syncViewport()
				return m, nil
			case strings.HasPrefix(val, "/"):
				m.messages = append(m.messages, chatMessage{role: "status", content: fmt.Sprintf("Неизвестная команда: %s", val)})
				m.syncViewport()
				return m, nil
			}

			m.messages = append(m.messages, chatMessage{role: "user", content: val})
			m.loading = true
			m.syncViewport()

			if m.agent != nil && m.program != nil {
				input := val
				agent := m.agent
				ctx := m.ctx
				prog := m.program
				go func() {
					defer func() {
						if r := recover(); r != nil {
							prog.Send(ErrorMessage{Err: fmt.Errorf("panic in agent: %v", r)})
							prog.Send(doneLoadingMsg{})
						}
					}()
					err := agent.HandleUserInput(ctx, input, func(token string) {
						prog.Send(appendRawMsg{text: token})
					})
					if err != nil {
						prog.Send(ErrorMessage{Err: err})
					}
					prog.Send(doneLoadingMsg{})
				}()
			}

			return m, spinner.Tick

		default:
			if m.loading {
				return m, nil
			}
		}

		var cmd tea.Cmd
		m.textarea, cmd = m.textarea.Update(msg)
		return m, cmd

	case spinner.TickMsg:
		if m.loading {
			var cmd tea.Cmd
			m.spinner, cmd = m.spinner.Update(msg)
			return m, cmd
		}
		return m, nil

	case UserMessage:
		m.messages = append(m.messages, chatMessage{role: "user", content: msg.Content})
		m.syncViewport()

	case AssistantMessage:
		m.messages = append(m.messages, chatMessage{role: "assistant", content: msg.Content})
		m.syncViewport()

	case ErrorMessage:
		m.err = msg.Err
		m.status = "error"
		m.messages = append(m.messages, chatMessage{role: "error", content: msg.Err.Error()})
		m.syncViewport()

	case StatusMessage:
		m.status = msg.Status

	case appendRawMsg:
		if len(m.messages) > 0 && m.messages[len(m.messages)-1].role == "assistant" {
			m.messages[len(m.messages)-1].content += msg.text
		} else {
			m.messages = append(m.messages, chatMessage{role: "assistant", content: msg.text})
		}
		m.syncViewport()

	case promptRequest:
		m.promptCh = msg.resp
		m.inputMode = true
		m.textarea.SetValue("")
		m.textarea.Placeholder = msg.prompt
		m.textarea.Focus()

	case doneLoadingMsg:
		m.loading = false
		m.syncViewport()

	default:
		var cmd tea.Cmd
		m.viewport, cmd = m.viewport.Update(msg)
		return m, cmd
	}

	return m, nil
}

func (m *Model) View() string {
	if !m.ready {
		return ""
	}

	statusStr := m.statusText()
	header := headerStyle.Render(fmt.Sprintf("my-code v0.1.0    %s", statusStr))
	toolbar := toolbarStyle.Render("Ctrl+C: выход | /reset: сброс | /help: помощь")

	return lipgloss.JoinVertical(
		lipgloss.Top,
		header,
		m.viewport.View(),
		m.textarea.View(),
		toolbar,
	)
}

func (m *Model) syncViewport() {
	m.viewport.SetContent(m.renderMessages())
	m.viewport.GotoBottom()
}

func (m *Model) renderMessages() string {
	var b strings.Builder
	for i, msg := range m.messages {
		if i > 0 {
			b.WriteString("\n")
		}
		switch msg.role {
		case "user":
			b.WriteString(userStyle.Render("> Вы: "))
			b.WriteString(msg.content)
		case "assistant":
			b.WriteString(assistantStyle.Render("🤖 Assistant: "))
			b.WriteString(msg.content)
		case "error":
			b.WriteString(errorStyle.Render("✗ Error: "))
			b.WriteString(msg.content)
		case "status":
			b.WriteString(infoStyle.Render(msg.content))
		}
	}
	if m.loading {
		if len(m.messages) == 0 || m.messages[len(m.messages)-1].role != "assistant" {
			if len(m.messages) > 0 {
				b.WriteString("\n")
			}
			b.WriteString(fmt.Sprintf("%s Думаю...", m.spinner.View()))
		}
	}
	return b.String()
}

func (m *Model) statusText() string {
	if m.loading {
		return m.spinner.View()
	}
	switch m.status {
	case "idle":
		return "[готов]"
	case "loading":
		return "[⏳]"
	case "error":
		return "[✗ ошибка]"
	default:
		return fmt.Sprintf("[%s]", m.status)
	}
}

type TUI struct {
	model   *Model
	program *tea.Program
	ctx     context.Context
	cancel  context.CancelFunc
}

func NewTUI() *TUI {
	ctx, cancel := context.WithCancel(context.Background())

	s := spinner.New()
	s.Style = lipgloss.NewStyle().Foreground(lipgloss.Color("#7C3AED"))
	s.Spinner = spinner.Dot

	ta := textarea.New()
	ta.Placeholder = "Введите сообщение..."
	ta.CharLimit = 0
	ta.SetWidth(80)
	ta.Focus()

	vp := viewport.New(80, 20)
	vp.Style = lipgloss.NewStyle().Padding(0, 1)

	m := &Model{
		viewport: vp,
		textarea: ta,
		spinner:  s,
		status:   "idle",
		ctx:      ctx,
	}

	return &TUI{
		model:  m,
		ctx:    ctx,
		cancel: cancel,
	}
}

func (t *TUI) SetAgent(agent AgentBridge) {
	t.model.agent = agent
}

func (t *TUI) Run(ctx context.Context) error {
	t.ctx = ctx
	t.model.ctx = ctx

	p := tea.NewProgram(t.model, tea.WithAltScreen())
	t.program = p
	t.model.program = p

	go func() {
		<-ctx.Done()
		p.Quit()
	}()

	_, err := p.Run()
	return err
}

func (t *TUI) Print(msg string) {
	if t.program == nil {
		return
	}
	t.program.Send(AssistantMessage{Content: msg})
}

func (t *TUI) PrintRaw(text string) {
	if t.program == nil {
		return
	}
	t.program.Send(appendRawMsg{text: text})
}

func (t *TUI) Input(prompt string) (string, error) {
	if t.program == nil {
		return "", fmt.Errorf("TUI not running")
	}

	ch := make(chan string, 1)
	t.program.Send(promptRequest{prompt: prompt, resp: ch})

	select {
	case val := <-ch:
		return val, nil
	case <-t.ctx.Done():
		return "", t.ctx.Err()
	}
}

func (t *TUI) Confirm(prompt string) (bool, error) {
	if t.program == nil {
		return false, fmt.Errorf("TUI not running")
	}

	ch := make(chan string, 1)
	t.program.Send(promptRequest{prompt: prompt + " [y/N]", resp: ch})

	select {
	case val := <-ch:
		val = strings.TrimSpace(strings.ToLower(val))
		return val == "y" || val == "yes", nil
	case <-t.ctx.Done():
		return false, t.ctx.Err()
	}
}

func (t *TUI) ShowDiff(path string, diff string) {
	if t.program == nil {
		return
	}

	var b strings.Builder
	b.WriteString(fmt.Sprintf("📄 %s\n", path))
	for _, line := range strings.Split(diff, "\n") {
		switch {
		case strings.HasPrefix(line, "+"):
			b.WriteString(greenStyle.Render(line))
		case strings.HasPrefix(line, "-"):
			b.WriteString(redStyle.Render(line))
		case strings.HasPrefix(line, "@@"):
			b.WriteString(infoStyle.Render(line))
		default:
			b.WriteString(line)
		}
		b.WriteString("\n")
	}

	t.program.Send(AssistantMessage{Content: b.String()})
}

func (t *TUI) Close() error {
	if t.program != nil {
		t.program.Quit()
	}
	t.cancel()
	return nil
}
