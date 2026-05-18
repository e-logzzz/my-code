package tools

import (
	"bytes"
	"context"
	"fmt"
	"os/exec"
	"time"
)

type BashTool struct{}

func NewBashTool() *BashTool {
	return &BashTool{}
}

func (t *BashTool) Name() string {
	return "bash"
}

func (t *BashTool) Description() string {
	return "Execute a bash command with optional working directory and timeout."
}

func (t *BashTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{
			"command": map[string]interface{}{
				"type":        "string",
				"description": "The bash command to execute",
			},
			"workdir": map[string]interface{}{
				"type":        "string",
				"description": "Working directory for the command",
			},
			"timeout": map[string]interface{}{
				"type":        "integer",
				"description": "Timeout in seconds (default 30)",
			},
		},
		"required": []string{"command"},
	}
}

func (t *BashTool) IsReadOnly() bool {
	return false
}

func (t *BashTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	command, ok := params["command"].(string)
	if !ok || command == "" {
		return &Result{Success: false, Error: "command is required and must be a string"}, nil
	}

	timeoutSec := 30
	if v, ok := params["timeout"]; ok {
		if f, ok := toFloat64(v); ok {
			timeoutSec = int(f)
		}
	}

	var execCtx context.Context
	var cancel context.CancelFunc
	if timeoutSec > 0 {
		execCtx, cancel = context.WithTimeout(ctx, time.Duration(timeoutSec)*time.Second)
	} else {
		execCtx, cancel = context.WithCancel(ctx)
	}
	defer cancel()

	cmd := exec.CommandContext(execCtx, "bash", "-c", command)

	if v, ok := params["workdir"]; ok {
		if s, ok := v.(string); ok && s != "" {
			cmd.Dir = s
		}
	}

	var stdout, stderr bytes.Buffer
	cmd.Stdout = &stdout
	cmd.Stderr = &stderr

	if err := cmd.Run(); err != nil {
		if execCtx.Err() != nil {
			return &Result{Success: false, Error: fmt.Sprintf("command timed out after %d seconds", timeoutSec)}, nil
		}
		result := stderr.String()
		if result == "" {
			result = err.Error()
		}
		return &Result{Success: false, Error: result}, nil
	}

	return &Result{Success: true, Data: stdout.String()}, nil
}

