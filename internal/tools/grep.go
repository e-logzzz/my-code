package tools

import (
	"bufio"
	"context"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"
)

type GrepTool struct{}

func NewGrepTool() *GrepTool {
	return &GrepTool{}
}

func (t *GrepTool) Name() string {
	return "grep"
}

func (t *GrepTool) Description() string {
	return "Search file contents using a regular expression pattern."
}

func (t *GrepTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{
			"pattern": map[string]interface{}{
				"type":        "string",
				"description": "Regular expression pattern to search for",
			},
			"include": map[string]interface{}{
				"type":        "string",
				"description": "Glob filter for file names (e.g. *.go, *.{ts,tsx})",
			},
			"path": map[string]interface{}{
				"type":        "string",
				"description": "Directory to search in (default: current directory)",
			},
		},
		"required": []string{"pattern"},
	}
}

type grepMatch struct {
	File    string
	Line    int
	Content string
}

func (t *GrepTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	pattern, ok := params["pattern"].(string)
	if !ok || pattern == "" {
		return &Result{Success: false, Error: "pattern is required and must be a string"}, nil
	}

	re, err := regexp.Compile(pattern)
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("invalid regex pattern: %v", err)}, nil
	}

	searchPath := "."
	if v, ok := params["path"]; ok {
		if s, ok := v.(string); ok && s != "" {
			searchPath = s
		}
	}

	info, err := os.Stat(searchPath)
	if err != nil {
		return &Result{Success: false, Error: fmt.Sprintf("path %q: %v", searchPath, err)}, nil
	}
	if !info.IsDir() {
		return &Result{Success: false, Error: fmt.Sprintf("path %q is not a directory", searchPath)}, nil
	}

	include := ""
	if v, ok := params["include"]; ok {
		if s, ok := v.(string); ok {
			include = s
		}
	}

	const maxMatches = 1000
	var matches []grepMatch

	err = filepath.Walk(searchPath, func(path string, info os.FileInfo, err error) error {
		if err != nil {
			return nil
		}
		if info.IsDir() {
			return nil
		}
		if include != "" {
			matched, err := filepath.Match(include, info.Name())
			if err != nil || !matched {
				return nil
			}
		}

		if len(matches) >= maxMatches {
			return filepath.SkipAll
		}

		file, err := os.Open(path)
		if err != nil {
			return nil
		}
		defer file.Close()

		scanner := bufio.NewScanner(file)
		lineNum := 0
		for scanner.Scan() {
			lineNum++
			line := scanner.Text()
			if re.MatchString(line) {
				matches = append(matches, grepMatch{
					File:    path,
					Line:    lineNum,
					Content: strings.TrimRight(line, "\n\r"),
				})
				if len(matches) >= maxMatches {
					return filepath.SkipAll
				}
			}
		}
		return nil
	})
	if err != nil && err != filepath.SkipAll {
		return &Result{Success: false, Error: fmt.Sprintf("walk error: %v", err)}, nil
	}

	if len(matches) == 0 {
		return &Result{Success: true, Data: "No matches found"}, nil
	}

	var sb strings.Builder
	for _, m := range matches {
		sb.WriteString(fmt.Sprintf("%s:%d: %s\n", m.File, m.Line, m.Content))
	}

	result := sb.String()
	if len(matches) >= maxMatches {
		result += fmt.Sprintf("\n... truncated: only showing first %d matches\n", maxMatches)
	}

	return &Result{Success: true, Data: result}, nil
}

func (t *GrepTool) IsReadOnly() bool {
	return true
}
