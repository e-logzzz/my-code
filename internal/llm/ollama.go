package llm

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"strings"
)

const defaultOllamaBaseURL = "http://localhost:11434"

type ollamaMessage struct {
	Role    string `json:"role"`
	Content string `json:"content"`
	ToolCalls []ToolCall `json:"tool_calls,omitempty"`
}

type ollamaRequest struct {
	Model    string         `json:"model"`
	Messages []ollamaMessage `json:"messages"`
	Stream   bool           `json:"stream"`
	Options  ollamaOptions  `json:"options,omitempty"`
	Tools    []ToolDef      `json:"tools,omitempty"`
}

type ollamaOptions struct {
	Temperature float64 `json:"temperature,omitempty"`
	NumPredict  int     `json:"num_predict,omitempty"`
}

type ollamaResponse struct {
	Model           string          `json:"model"`
	Message         *ollamaMessage  `json:"message,omitempty"`
	Done            bool            `json:"done"`
	PromptEvalCount int             `json:"prompt_eval_count,omitempty"`
	EvalCount       int             `json:"eval_count,omitempty"`
}

type ollamaErrorResponse struct {
	Error string `json:"error"`
}

type OllamaProvider struct {
	baseURL string
	model   string
	client  *http.Client
}

func NewOllamaProvider(baseURL, model string) *OllamaProvider {
	if baseURL == "" {
		baseURL = defaultOllamaBaseURL
	}
	return &OllamaProvider{
		baseURL: strings.TrimRight(baseURL, "/"),
		model:   model,
		client: &http.Client{
			Timeout: requestTimeout,
			Transport: &http.Transport{
				DialContext: (&net.Dialer{
					Timeout: connectTimeout,
				}).DialContext,
			},
		},
	}
}

func (p *OllamaProvider) Name() string {
	return "ollama"
}

func (p *OllamaProvider) Complete(ctx context.Context, req CompletionRequest) (*CompletionResponse, error) {
	reqBody := p.buildRequest(req)
	reqBody.Stream = false

	resp, err := p.doRequest(ctx, reqBody)
	if err != nil {
		return nil, fmt.Errorf("ollama: %w", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		return nil, p.parseError(resp)
	}

	var ollamaResp ollamaResponse
	if err := json.NewDecoder(resp.Body).Decode(&ollamaResp); err != nil {
		return nil, fmt.Errorf("ollama: decode response: %w", err)
	}

	msg := Message{Role: RoleAssistant}
	if ollamaResp.Message != nil {
		msg.Content = ollamaResp.Message.Content
		msg.ToolCalls = ollamaResp.Message.ToolCalls
	}

	usage := Usage{
		PromptTokens:     ollamaResp.PromptEvalCount,
		CompletionTokens: ollamaResp.EvalCount,
		TotalTokens:      ollamaResp.PromptEvalCount + ollamaResp.EvalCount,
	}

	return &CompletionResponse{
		Message: msg,
		Usage:   usage,
	}, nil
}

func (p *OllamaProvider) CompleteStream(ctx context.Context, req CompletionRequest) (<-chan StreamEvent, error) {
	reqBody := p.buildRequest(req)
	reqBody.Stream = true

	resp, err := p.doRequest(ctx, reqBody)
	if err != nil {
		return nil, fmt.Errorf("ollama: %w", err)
	}

	if resp.StatusCode != http.StatusOK {
		defer resp.Body.Close()
		return nil, p.parseError(resp)
	}

	ch := make(chan StreamEvent)
	go p.readStream(ctx, resp.Body, ch)
	return ch, nil
}

func (p *OllamaProvider) buildRequest(req CompletionRequest) ollamaRequest {
	messages := make([]ollamaMessage, len(req.Messages))
	for i, m := range req.Messages {
		messages[i] = ollamaMessage{
			Role:    string(m.Role),
			Content: m.Content,
		}
	}

	model := req.Model
	if model == "" {
		model = p.model
	}

	return ollamaRequest{
		Model:    model,
		Messages: messages,
		Stream:   req.Stream,
		Options: ollamaOptions{
			Temperature: req.Temperature,
			NumPredict:  req.MaxTokens,
		},
		Tools:    req.Tools,
	}
}

func (p *OllamaProvider) doRequest(ctx context.Context, reqBody ollamaRequest) (*http.Response, error) {
	bodyBytes, err := json.Marshal(reqBody)
	if err != nil {
		return nil, fmt.Errorf("marshal request: %w", err)
	}

	req, err := http.NewRequestWithContext(ctx, http.MethodPost, p.baseURL+"/api/chat", bytes.NewReader(bodyBytes))
	if err != nil {
		return nil, fmt.Errorf("create request: %w", err)
	}

	req.Header.Set("Content-Type", "application/json")

	resp, err := p.client.Do(req)
	if err != nil {
		return nil, fmt.Errorf("http request: %w", err)
	}

	return resp, nil
}

func (p *OllamaProvider) parseError(resp *http.Response) error {
	var errResp ollamaErrorResponse
	if err := json.NewDecoder(resp.Body).Decode(&errResp); err == nil && errResp.Error != "" {
		return fmt.Errorf("ollama: %s", errResp.Error)
	}
	return fmt.Errorf("ollama: unexpected status %d", resp.StatusCode)
}

func (p *OllamaProvider) readStream(ctx context.Context, body io.ReadCloser, ch chan<- StreamEvent) {
	defer body.Close()
	defer close(ch)

	scanner := bufio.NewScanner(body)
	scanner.Buffer(make([]byte, 0, 64*1024), 1024*1024)

	for scanner.Scan() {
		if ctx.Err() != nil {
			return
		}

		line := strings.TrimSpace(scanner.Text())
		if line == "" {
			continue
		}

		var streamResp ollamaResponse
		if err := json.Unmarshal([]byte(line), &streamResp); err != nil {
			select {
			case ch <- StreamEvent{Error: fmt.Errorf("ollama: parse stream event: %w", err)}:
			case <-ctx.Done():
			}
			return
		}

		if streamResp.Message != nil && streamResp.Message.Content != "" {
			select {
			case ch <- StreamEvent{Content: streamResp.Message.Content}:
			case <-ctx.Done():
				return
			}
		}

		if streamResp.Done {
			select {
			case ch <- StreamEvent{Done: true}:
			case <-ctx.Done():
			}
			return
		}
	}

	if err := scanner.Err(); err != nil {
		select {
		case ch <- StreamEvent{Error: fmt.Errorf("ollama: read stream: %w", err)}:
		case <-ctx.Done():
		}
		return
	}

	select {
	case ch <- StreamEvent{Done: true}:
	case <-ctx.Done():
	}
}
