package memory

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"sort"
	"strings"
	"time"
)

type ConsolidateResult struct {
	Actions []string `json:"actions"`
	Summary string   `json:"summary"`
}

type PruneResult struct {
	Deleted int    `json:"deleted"`
	Summary string `json:"summary"`
}

func (s *Store) Consolidate(ctx context.Context) (*ConsolidateResult, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	all, err := s.listLocked(ctx, "user")
	if err != nil {
		return nil, err
	}
	proj, err := s.listLocked(ctx, "project")
	if err != nil {
		return nil, err
	}
	all = append(all, proj...)

	type groupKey struct {
		scope string
		typ   string
		tags  string
	}
	groups := make(map[groupKey][]Entry)
	for _, e := range all {
		if e.Type == "consolidated" {
			continue
		}
		tags := make([]string, len(e.Tags))
		copy(tags, e.Tags)
		sort.Strings(tags)
		key := groupKey{scope: e.Scope, typ: e.Type, tags: strings.Join(tags, ",")}
		groups[key] = append(groups[key], e)
	}

	var result ConsolidateResult
	for key, entries := range groups {
		if len(entries) < 2 {
			continue
		}

		var parts []string
		var allTags []string
		seen := make(map[string]bool)
		for _, e := range entries {
			parts = append(parts, fmt.Sprintf("--- %s ---\n%s", e.Name, e.Content))
			for _, t := range e.Tags {
				if !seen[t] {
					allTags = append(allTags, t)
					seen[t] = true
				}
			}
		}
		sort.Strings(allTags)

		now := time.Now().UTC().Format(time.RFC3339Nano)
		merged := Entry{
			Name:       fmt.Sprintf("consolidated-%s", entries[0].Name),
			Content:    strings.Join(parts, "\n\n"),
			Type:       "consolidated",
			Scope:      key.scope,
			Tags:       allTags,
			CreatedAt:  now,
			UpdatedAt:  now,
			Confidence: 1.0,
			Source:     "consolidator",
		}

		dir := s.baseDir(merged.Scope)
		if err := os.MkdirAll(dir, 0755); err != nil {
			return nil, fmt.Errorf("mkdir %s: %w", dir, err)
		}
		data, err := marshalJSON(merged)
		if err != nil {
			return nil, err
		}
		if err := os.WriteFile(s.filePath(merged.Name, merged.Scope), data, 0644); err != nil {
			return nil, fmt.Errorf("write %s: %w", merged.Name, err)
		}

		for _, e := range entries {
			if err := os.Remove(s.filePath(e.Name, e.Scope)); err != nil {
				return nil, fmt.Errorf("remove %s: %w", e.Name, err)
			}
			result.Actions = append(result.Actions, fmt.Sprintf("merged %s into %s", e.Name, merged.Name))
		}
	}

	if len(result.Actions) == 0 {
		result.Summary = "no consolidation needed"
	} else {
		result.Summary = fmt.Sprintf("consolidated %d entries into %d groups",
			len(result.Actions), len(result.Actions)) // actions count = entries merged
	}
	return &result, nil
}

func (s *Store) Prune(ctx context.Context, maxAgeDays int, scope string) (*PruneResult, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	entries, err := s.listLocked(ctx, scope)
	if err != nil {
		return nil, err
	}

	cutoff := time.Now().UTC().AddDate(0, 0, -maxAgeDays)
	var result PruneResult

	for _, e := range entries {
		created, err := time.Parse(time.RFC3339Nano, e.CreatedAt)
		if err != nil {
			continue
		}
		if created.Before(cutoff) {
			if err := os.Remove(s.filePath(e.Name, e.Scope)); err != nil {
				return nil, fmt.Errorf("remove %s: %w", e.Name, err)
			}
			result.Deleted++
		}
	}

	if result.Deleted == 0 {
		result.Summary = "no entries to prune"
	} else {
		result.Summary = fmt.Sprintf("pruned %d entries", result.Deleted)
	}
	return &result, nil
}

func marshalJSON(v any) ([]byte, error) {
	data, err := json.MarshalIndent(v, "", "  ")
	if err != nil {
		return nil, fmt.Errorf("marshal: %w", err)
	}
	return data, nil
}
