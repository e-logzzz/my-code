package tools

import (
	"context"
	"fmt"
	"strings"

	"my-code/internal/python"
)

type GitDiffTool struct {
	py *python.Client
}

func NewGitDiffTool(py *python.Client) *GitDiffTool {
	return &GitDiffTool{py: py}
}

func (t *GitDiffTool) Name() string {
	return "git_diff"
}

func (t *GitDiffTool) Description() string {
	return "Show git diff of current uncommitted changes."
}

func (t *GitDiffTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{},
		"required": []string{},
	}
}

func (t *GitDiffTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	if t.py == nil {
		return &Result{Success: false, Error: "Python sidecar not available"}, nil
	}

	result, err := t.py.GitDiff(ctx)
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("git diff failed: %v", err)}, nil
	}

	if len(result.Files) == 0 {
		return &Result{Success: true, Data: "No changes in working directory"}, nil
	}

	var b strings.Builder
	for _, f := range result.Files {
		b.WriteString(fmt.Sprintf("=== %s ===\n", f.Path))
		if f.Content != "" {
			b.WriteString(f.Content)
		} else {
			if f.Added != "" {
				b.WriteString(fmt.Sprintf("+%s\n", f.Added))
			}
			if f.Removed != "" {
				b.WriteString(fmt.Sprintf("-%s\n", f.Removed))
			}
		}
		if f.Path != result.Files[len(result.Files)-1].Path {
			b.WriteString("\n")
		}
	}

	return &Result{Success: true, Data: b.String()}, nil
}

func (t *GitDiffTool) IsReadOnly() bool {
	return true
}

type GitCommitTool struct {
	py *python.Client
}

func NewGitCommitTool(py *python.Client) *GitCommitTool {
	return &GitCommitTool{py: py}
}

func (t *GitCommitTool) Name() string {
	return "git_commit"
}

func (t *GitCommitTool) Description() string {
	return "Commit current changes with a descriptive message."
}

func (t *GitCommitTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{
			"message": map[string]interface{}{
				"type":        "string",
				"description": "Commit message",
			},
		},
		"required": []string{"message"},
	}
}

func (t *GitCommitTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	if t.py == nil {
		return &Result{Success: false, Error: "Python sidecar not available"}, nil
	}

	message, ok := params["message"].(string)
	if !ok || message == "" {
		return &Result{Success: false, Error: "message is required and must be a string"}, nil
	}

	result, err := t.py.GitCommit(ctx, message)
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("git commit failed: %v", err)}, nil
	}

	if !result.Success {
		return &Result{Success: false, Error: "git commit returned failure"}, nil
	}

	return &Result{Success: true, Data: fmt.Sprintf("Committed %s: %s", result.Hash, result.Message)}, nil
}

func (t *GitCommitTool) IsReadOnly() bool {
	return false
}

type GitCreatePRTool struct {
	py *python.Client
}

func NewGitCreatePRTool(py *python.Client) *GitCreatePRTool {
	return &GitCreatePRTool{py: py}
}

func (t *GitCreatePRTool) Name() string {
	return "git_create_pr"
}

func (t *GitCreatePRTool) Description() string {
	return "Create a Pull Request from the current branch."
}

func (t *GitCreatePRTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{},
		"required": []string{},
	}
}

func (t *GitCreatePRTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	if t.py == nil {
		return &Result{Success: false, Error: "Python sidecar not available"}, nil
	}

	result, err := t.py.GitCreatePR(ctx)
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("failed to create PR: %v", err)}, nil
	}

	return &Result{Success: true, Data: fmt.Sprintf("PR created: %s", result.URL)}, nil
}

func (t *GitCreatePRTool) IsReadOnly() bool {
	return false
}
