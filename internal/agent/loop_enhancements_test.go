package agent

import (
	"strings"
	"testing"

	"github.com/stretchr/testify/assert"

	"my-code/internal/llm"
)

func TestLoopGuardDetectRepeatedTool(t *testing.T) {
	g := NewLoopGuard()

	g.Record("read", map[string]any{"file_path": "main.go"})
	assert.False(t, mustReason(g.CheckDetect()))

	g.Record("read", map[string]any{"file_path": "main.go"})
	assert.False(t, mustReason(g.CheckDetect()))

	g.Record("read", map[string]any{"file_path": "main.go"})
	loop, reason := g.CheckDetect()
	assert.True(t, loop)
	assert.Contains(t, reason, "read")

	g.Reset()
	loop, _ = g.CheckDetect()
	assert.False(t, loop)
}

func TestLoopGuardDetectAlternating(t *testing.T) {
	g := NewLoopGuard()

	g.Record("read", map[string]any{"file_path": "a.go"})
	g.Record("grep", map[string]any{"pattern": "foo"})
	g.Record("read", map[string]any{"file_path": "a.go"})
	g.Record("grep", map[string]any{"pattern": "foo"})
	assert.False(t, mustReason(g.CheckDetect()))

	g.Record("read", map[string]any{"file_path": "a.go"})
	g.Record("grep", map[string]any{"pattern": "foo"})
	loop, reason := g.CheckDetect()
	assert.True(t, loop)
	assert.Contains(t, reason, "ABAB")
}

func TestLoopGuardNoFalsePositive(t *testing.T) {
	g := NewLoopGuard()

	g.Record("read", map[string]any{"file_path": "a.go"})
	g.Record("grep", map[string]any{"pattern": "foo"})
	g.Record("edit", map[string]any{"file_path": "a.go", "old": "x", "new": "y"})
	g.Record("read", map[string]any{"file_path": "b.go"})
	g.Record("grep", map[string]any{"pattern": "bar"})
	g.Record("edit", map[string]any{"file_path": "b.go", "old": "x", "new": "y"})

	loop, _ := g.CheckDetect()
	assert.False(t, loop)
}

func TestLoopGuardDifferentArgs(t *testing.T) {
	g := NewLoopGuard()

	g.Record("read", map[string]any{"file_path": "a.go"})
	g.Record("read", map[string]any{"file_path": "b.go"})
	g.Record("read", map[string]any{"file_path": "c.go"})

	loop, _ := g.CheckDetect()
	assert.False(t, loop)
}

func TestLoopGuardMaxHistory(t *testing.T) {
	g := NewLoopGuard()
	for i := range g.maxHistory + 1 {
		g.Record("a", map[string]any{"i": i})
	}
	loop, reason := g.CheckDetect()
	assert.True(t, loop)
	assert.Contains(t, reason, "превышено")
}

func TestNudgeStrategyProgression(t *testing.T) {
	s := NewNudgeStrategy()

	assert.Equal(t, "", s.GetNudge(1, false))
	assert.Equal(t, "", s.GetNudge(2, false))

	assert.Contains(t, s.GetNudge(3, false), "Продолжай")
	assert.Contains(t, s.GetNudge(4, false), "Продолжай")
	assert.Contains(t, s.GetNudge(4, true), "Продолжай")

	assert.Contains(t, s.GetNudge(5, false), "Подумай")
	assert.Contains(t, s.GetNudge(5, true), "Подумай")
	assert.Contains(t, s.GetNudge(6, false), "Подумай")

	assert.Contains(t, s.GetNudge(7, false), "Постарайся")
	assert.Contains(t, s.GetNudge(7, true), "Постарайся")
	assert.Contains(t, s.GetNudge(9, false), "Постарайся")

	assert.Contains(t, s.GetNudge(10, true), "Похоже на цикл")
	assert.Contains(t, s.GetNudge(14, true), "Похоже на цикл")

	assert.Contains(t, s.GetNudge(10, false), "Постарайся")

	assert.Contains(t, s.GetNudge(15, true), "Дай финальный")

	assert.Contains(t, s.GetNudge(20, true), "⚠️")
	assert.Contains(t, s.GetNudge(30, true), "⚠️")
}

func TestCompactStrategyThreshold(t *testing.T) {
	s := NewCompactStrategy()

	msgs := []llm.Message{
		{Role: llm.RoleSystem, Content: "system"},
	}
	for i := 0; i < 50; i++ {
		msgs = append(msgs, llm.Message{Role: llm.RoleUser, Content: "message"})
	}

	assert.True(t, s.ShouldCompact(msgs))

	compacted, ok := s.Compact(msgs)
	assert.True(t, ok)
	assert.Less(t, len(compacted), len(msgs))
	assert.Equal(t, 12, len(compacted))
}

func TestCompactStrategyPreservesSystem(t *testing.T) {
	s := NewCompactStrategy()

	msgs := []llm.Message{
		{Role: llm.RoleSystem, Content: "system prompt"},
	}
	for i := 0; i < 60; i++ {
		msgs = append(msgs, llm.Message{Role: llm.RoleUser, Content: "message"})
	}

	compacted, ok := s.Compact(msgs)
	assert.True(t, ok)
	assert.Equal(t, llm.RoleSystem, compacted[0].Role)
	assert.Equal(t, "system prompt", compacted[0].Content)
}

func TestCompactStrategyBelowThreshold(t *testing.T) {
	s := NewCompactStrategy()

	msgs := make([]llm.Message, 10)
	for i := range msgs {
		msgs[i] = llm.Message{Role: llm.RoleUser, Content: "short"}
	}

	assert.False(t, s.ShouldCompact(msgs))
	compacted, ok := s.Compact(msgs)
	assert.False(t, ok)
	assert.Equal(t, 10, len(compacted))
}

func TestCompactStrategyAddsSystemBackOnEmpty(t *testing.T) {
	s := NewCompactStrategy()

	var msgs []llm.Message
	for i := 0; i < 100; i++ {
		msgs = append(msgs, llm.Message{Role: llm.RoleUser, Content: strings.Repeat("x", 2000)})
	}

	compacted, ok := s.Compact(msgs)
	assert.True(t, ok)
	assert.NotEmpty(t, compacted)
}

func mustReason(loop bool, reason string) bool {
	return loop
}
