package tools

import "context"

type ThinkTool struct{}

func NewThinkTool() *ThinkTool {
	return &ThinkTool{}
}

func (t *ThinkTool) Name() string {
	return "think"
}

func (t *ThinkTool) Description() string {
	return "Record a thought for internal reasoning. No external effect."
}

func (t *ThinkTool) Parameters() map[string]interface{} {
	return map[string]interface{}{
		"type": "object",
		"properties": map[string]interface{}{
			"thought": map[string]interface{}{
				"type":        "string",
				"description": "The thought to record",
			},
		},
		"required": []string{"thought"},
	}
}

func (t *ThinkTool) Execute(ctx context.Context, params map[string]any) (*Result, error) {
	return &Result{Success: true, Data: "OK — thought recorded."}, nil
}

func (t *ThinkTool) IsReadOnly() bool {
	return true
}
