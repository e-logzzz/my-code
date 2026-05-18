package tools

import (
	"context"
	"fmt"
	"io"
	"net/http"
	"regexp"
	"strings"
	"time"
)

type WebFetchTool struct{}

func NewWebFetchTool() *WebFetchTool {
	return &WebFetchTool{}
}

func (t *WebFetchTool) Name() string {
	return "web_fetch"
}

func (t *WebFetchTool) Description() string {
	return "Fetch content from a URL and return it as text"
}

func (t *WebFetchTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{
			"url": map[string]interface{}{
				"type":        "string",
				"description": "URL to fetch",
			},
			"timeout": map[string]interface{}{
				"type":        "integer",
				"description": "Timeout in seconds (default 30)",
			},
			"format": map[string]interface{}{
				"type":        "string",
				"description": "Output format: text, markdown, or html (default text)",
				"enum":        []string{"text", "markdown", "html"},
			},
		},
		"required": []string{"url"},
	}
}

func (t *WebFetchTool) IsReadOnly() bool {
	return true
}

func (t *WebFetchTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	urlStr, ok := params["url"].(string)
	if !ok || urlStr == "" {
		return &Result{Success: false, Error: "url is required and must be a string"}, nil
	}

	timeoutSec := 30
	if v, ok := params["timeout"]; ok {
		if f, ok := toFloat64(v); ok {
			timeoutSec = int(f)
		}
	}

	format := "text"
	if v, ok := params["format"]; ok {
		if s, ok := v.(string); ok && s != "" {
			format = s
		}
	}

	reqCtx, cancel := context.WithTimeout(ctx, time.Duration(timeoutSec)*time.Second)
	defer cancel()

	req, err := http.NewRequestWithContext(reqCtx, http.MethodGet, urlStr, nil)
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("failed to create request: %v", err)}, nil
	}
	req.Header.Set("User-Agent", "my-code/1.0")

	client := &http.Client{}
	resp, err := client.Do(req)
	if err != nil {
		if reqCtx.Err() != nil {
			return &Result{Success: false, Error: fmt.Sprintf("request timed out after %d seconds", timeoutSec)}, nil
		}
		return &Result{Success: false, Error: fmt.Sprintf("request failed: %v", err)}, nil
	}
	defer resp.Body.Close()

	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return &Result{Success: false, Error: fmt.Sprintf("unexpected status code: %d", resp.StatusCode)}, nil
	}

	body, err := io.ReadAll(io.LimitReader(resp.Body, 50000))
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("failed to read response body: %v", err)}, nil
	}

	content := string(body)

	contentType := resp.Header.Get("Content-Type")
	if format == "text" && strings.Contains(contentType, "text/html") {
		re := regexp.MustCompile(`<[^>]*>`)
		content = re.ReplaceAllString(content, "")
		content = strings.TrimSpace(content)
	}

	if len(content) > 50000 {
		content = content[:50000]
	}

	return &Result{Success: true, Data: content}, nil
}
