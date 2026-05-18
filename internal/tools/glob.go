package tools

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

type GlobTool struct{}

func NewGlobTool() *GlobTool {
	return &GlobTool{}
}

func (t *GlobTool) Name() string {
	return "glob"
}

func (t *GlobTool) Description() string {
	return "Search for files matching a glob pattern."
}

func (t *GlobTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{
			"pattern": map[string]interface{}{
				"type":        "string",
				"description": "Glob pattern to match files (e.g. **/*.go, src/**/*.ts)",
			},
		},
		"required": []string{"pattern"},
	}
}

func (t *GlobTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	pattern, ok := params["pattern"].(string)
	if !ok || pattern == "" {
		return &Result{Success: false, Error: "pattern is required and must be a string"}, nil
	}

	var matches []string

	if strings.Contains(pattern, "**") {
		var baseDir string
		parts := strings.SplitN(pattern, "**", 2)
		baseDir = parts[0]
		if baseDir == "" {
			baseDir = "."
		}
		suffix := parts[1]

		err := filepath.Walk(baseDir, func(path string, info os.FileInfo, err error) error {
			if err != nil {
				return nil
			}
			if info.IsDir() {
				dirPrefix := strings.TrimSuffix(baseDir, "/")
				if dirPrefix != "" && dirPrefix != "." && !strings.HasPrefix(path, dirPrefix) {
					return nil
				}
				if suffix == "" && info.Name() == filepath.Base(path) && path != baseDir {
					return nil
				}
				return nil
			}
			matched, err := filepath.Match(pattern, path)
			if err != nil {
				return nil
			}
			if matched {
				matches = append(matches, path)
			}
			return nil
		})
		if err != nil {
			return &Result{Success: false, Error: fmt.Sprintf("walk error: %v", err)}, nil
		}
	} else {
		var err error
		matches, err = filepath.Glob(pattern)
		if err != nil {
			return &Result{Success: false, Error: fmt.Sprintf("glob error: %v", err)}, nil
		}
	}

	if len(matches) == 0 {
		return &Result{Success: true, Data: "No matches found"}, nil
	}

	return &Result{Success: true, Data: strings.Join(matches, "\n")}, nil
}

func (t *GlobTool) IsReadOnly() bool {
	return true
}
