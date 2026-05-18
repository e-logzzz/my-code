package tools

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"strings"
	"time"
)

type DocsSearchTool struct{}

func NewDocsSearchTool() *DocsSearchTool {
	return &DocsSearchTool{}
}

func (t *DocsSearchTool) Name() string {
	return "docs_search"
}

func (t *DocsSearchTool) Description() string {
	return "Search documentation for a programming library or framework"
}

func (t *DocsSearchTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{
			"query": map[string]interface{}{
				"type":        "string",
				"description": "Search query for documentation",
			},
			"library": map[string]interface{}{
				"type":        "string",
				"description": "Name of the library or framework (e.g. react, next.js, python)",
			},
			"max_results": map[string]interface{}{
				"type":        "integer",
				"description": "Maximum number of results to return (default 5, max 10)",
			},
		},
		"required": []string{"query", "library"},
	}
}

func (t *DocsSearchTool) IsReadOnly() bool {
	return true
}

type ddgResult struct {
	Text     string `json:"Text"`
	FirstURL string `json:"FirstURL"`
	Result   string `json:"Result"`
}

type ddgTopic struct {
	Name   string      `json:"Name"`
	Topics []ddgResult `json:"Topics"`
	Text   string      `json:"Text"`
	FirstURL string    `json:"FirstURL"`
	Result   string    `json:"Result"`
}

type ddgResponse struct {
	AbstractText   string     `json:"AbstractText"`
	AbstractSource string     `json:"AbstractSource"`
	AbstractURL    string     `json:"AbstractURL"`
	Results        []ddgTopic `json:"Results"`
	RelatedTopics  []ddgTopic `json:"RelatedTopics"`
}

func collectResults(results *[]string, topic ddgTopic, max int) {
	if topic.Name != "" && len(topic.Topics) > 0 {
		for _, t := range topic.Topics {
			if len(*results) >= max {
				return
			}
			*results = append(*results, fmt.Sprintf("%s\n  %s", t.FirstURL, t.Text))
		}
		return
	}
	if topic.Text != "" && topic.FirstURL != "" {
		*results = append(*results, fmt.Sprintf("%s\n  %s", topic.FirstURL, topic.Text))
	}
}

func (t *DocsSearchTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	query, ok := params["query"].(string)
	if !ok || query == "" {
		return &Result{Success: false, Error: "query is required and must be a string"}, nil
	}

	library, ok := params["library"].(string)
	if !ok || library == "" {
		return &Result{Success: false, Error: "library is required and must be a string"}, nil
	}

	maxResults := 5
	if v, ok := params["max_results"]; ok {
		if f, ok := toFloat64(v); ok {
			maxResults = int(f)
		}
	}
	if maxResults > 10 {
		maxResults = 10
	}

	searchQuery := fmt.Sprintf("site:docs %s %s", library, query)
	apiURL := fmt.Sprintf("https://api.duckduckgo.com/?q=%s&format=json&no_html=1", url.QueryEscape(searchQuery))

	reqCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
	defer cancel()

	req, err := http.NewRequestWithContext(reqCtx, http.MethodGet, apiURL, nil)
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("failed to create request: %v", err)}, nil
	}
	req.Header.Set("User-Agent", "my-code/1.0")

	client := &http.Client{}
	resp, err := client.Do(req)
	if err != nil {
		if reqCtx.Err() != nil {
			return &Result{Success: false, Error: "search request timed out"}, nil
		}
		return &Result{Success: false, Error: fmt.Sprintf("search request failed: %v", err)}, nil
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		return &Result{Success: false, Error: fmt.Sprintf("search API returned status %d", resp.StatusCode)}, nil
	}

	body, err := io.ReadAll(resp.Body)
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("failed to read response: %v", err)}, nil
	}

	var ddg ddgResponse
	if err := json.Unmarshal(body, &ddg); err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("failed to parse search results: %v", err)}, nil
	}

	var results []string

	if ddg.AbstractText != "" && ddg.AbstractURL != "" {
		results = append(results, fmt.Sprintf("%s\n  %s", ddg.AbstractURL, ddg.AbstractText))
	}

	for _, r := range ddg.Results {
		if len(results) >= maxResults {
			break
		}
		collectResults(&results, r, maxResults)
	}

	for _, r := range ddg.RelatedTopics {
		if len(results) >= maxResults {
			break
		}
		collectResults(&results, r, maxResults)
	}

	if len(results) > maxResults {
		results = results[:maxResults]
	}

	if len(results) == 0 {
		return &Result{Success: true, Data: "No documentation results found"}, nil
	}

	return &Result{Success: true, Data: strings.Join(results, "\n\n")}, nil
}
