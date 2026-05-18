package agent

import (
	"fmt"
	"sort"
	"strings"
)

type toolCallRecord struct {
	ToolName string
	ArgsHash string
}

type LoopGuard struct {
	history    []toolCallRecord
	maxHistory int
}

func NewLoopGuard() *LoopGuard {
	return &LoopGuard{
		history:    make([]toolCallRecord, 0, 15),
		maxHistory: 15,
	}
}

func hashArgs(args map[string]any) string {
	keys := make([]string, 0, len(args))
	for k := range args {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	var sb strings.Builder
	sb.WriteByte('{')
	for i, k := range keys {
		if i > 0 {
			sb.WriteByte(',')
		}
		sb.WriteString(k)
		sb.WriteByte(':')
		fmt.Fprint(&sb, args[k])
	}
	sb.WriteByte('}')
	return sb.String()
}

func (g *LoopGuard) Record(name string, args map[string]any) {
	rec := toolCallRecord{
		ToolName: name,
		ArgsHash: hashArgs(args),
	}
	g.history = append(g.history, rec)
	if len(g.history) > g.maxHistory*2 {
		g.history = g.history[len(g.history)-g.maxHistory:]
	}
}

func (g *LoopGuard) CheckDetect() (isLoop bool, reason string) {
	n := len(g.history)
	if n == 0 {
		return false, ""
	}

	if n >= 3 {
		last := g.history[n-1]
		if g.history[n-2].ToolName == last.ToolName &&
			g.history[n-2].ArgsHash == last.ArgsHash &&
			g.history[n-3].ToolName == last.ToolName &&
			g.history[n-3].ArgsHash == last.ArgsHash {
			return true, fmt.Sprintf("tool %q вызван 3 раза подряд с одинаковыми аргументами", last.ToolName)
		}
	}

	if n >= 6 {
		a := g.history[n-1]
		b := g.history[n-2]
		if a.ToolName == g.history[n-3].ToolName && a.ArgsHash == g.history[n-3].ArgsHash &&
			b.ToolName == g.history[n-4].ToolName && b.ArgsHash == g.history[n-4].ArgsHash &&
			a.ToolName == g.history[n-5].ToolName && a.ArgsHash == g.history[n-5].ArgsHash &&
			(a.ToolName != b.ToolName || a.ArgsHash != b.ArgsHash) {
			return true, "чередование двух инструментов (ABAB) зафиксировано 2+ раза"
		}
	}

	if n > g.maxHistory {
		return true, fmt.Sprintf("превышено количество итераций (%d)", n)
	}

	return false, ""
}

func (g *LoopGuard) Reset() {
	g.history = make([]toolCallRecord, 0, 15)
}
