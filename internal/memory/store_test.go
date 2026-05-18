package memory

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sync"
	"testing"
	"time"
)

func newTestStore(t *testing.T) *Store {
	t.Helper()
	tmp := t.TempDir()
	return &Store{
		userDir:    filepath.Join(tmp, "user"),
		projectDir: filepath.Join(tmp, "project"),
	}
}

func TestSaveAndGet(t *testing.T) {
	s := newTestStore(t)
	ctx := context.Background()

	entry := Entry{
		Name:       "test-entry",
		Content:    "hello world",
		Type:       "reference",
		Scope:      "user",
		Tags:       []string{"test", "example"},
		Confidence: 0.9,
		Source:     "user",
	}

	if err := s.Save(ctx, entry); err != nil {
		t.Fatalf("Save: %v", err)
	}

	got, err := s.Get(ctx, "test-entry", "user")
	if err != nil {
		t.Fatalf("Get: %v", err)
	}
	if got == nil {
		t.Fatal("Get returned nil")
	}
	if got.Name != entry.Name {
		t.Errorf("Name = %q, want %q", got.Name, entry.Name)
	}
	if got.Content != entry.Content {
		t.Errorf("Content = %q, want %q", got.Content, entry.Content)
	}
	if got.Type != entry.Type {
		t.Errorf("Type = %q, want %q", got.Type, entry.Type)
	}
	if got.Confidence != entry.Confidence {
		t.Errorf("Confidence = %f, want %f", got.Confidence, entry.Confidence)
	}
	if got.Source != entry.Source {
		t.Errorf("Source = %q, want %q", got.Source, entry.Source)
	}
	if got.CreatedAt == "" {
		t.Error("CreatedAt is empty")
	}
	if got.UpdatedAt == "" {
		t.Error("UpdatedAt is empty")
	}
}

func TestSaveUpdatePreservesCreatedAt(t *testing.T) {
	s := newTestStore(t)
	ctx := context.Background()

	entry := Entry{
		Name:    "update-test",
		Content: "v1",
		Type:    "reference",
		Scope:   "user",
		Source:  "user",
	}

	if err := s.Save(ctx, entry); err != nil {
		t.Fatalf("Save v1: %v", err)
	}
	first, _ := s.Get(ctx, "update-test", "user")

	entry.Content = "v2"
	time.Sleep(10 * time.Millisecond)
	if err := s.Save(ctx, entry); err != nil {
		t.Fatalf("Save v2: %v", err)
	}
	second, _ := s.Get(ctx, "update-test", "user")

	if second.CreatedAt != first.CreatedAt {
		t.Errorf("CreatedAt changed: old=%q new=%q", first.CreatedAt, second.CreatedAt)
	}
	if second.UpdatedAt == first.UpdatedAt {
		t.Error("UpdatedAt should change on update")
	}
	if second.Content != "v2" {
		t.Errorf("Content = %q, want %q", second.Content, "v2")
	}
}

func TestList(t *testing.T) {
	s := newTestStore(t)
	ctx := context.Background()

	entries := []Entry{
		{Name: "alpha", Content: "a", Type: "ref", Scope: "user", Source: "user"},
		{Name: "beta", Content: "b", Type: "ref", Scope: "user", Source: "user"},
		{Name: "gamma", Content: "c", Type: "ref", Scope: "project", Source: "user"},
	}
	for _, e := range entries {
		if err := s.Save(ctx, e); err != nil {
			t.Fatalf("Save %s: %v", e.Name, err)
		}
	}

	userList, err := s.List(ctx, "user")
	if err != nil {
		t.Fatalf("List user: %v", err)
	}
	if len(userList) != 2 {
		t.Errorf("user list len = %d, want 2", len(userList))
	}

	projectList, err := s.List(ctx, "project")
	if err != nil {
		t.Fatalf("List project: %v", err)
	}
	if len(projectList) != 1 {
		t.Errorf("project list len = %d, want 1", len(projectList))
	}
}

func TestListEmptyDir(t *testing.T) {
	s := newTestStore(t)
	ctx := context.Background()

	list, err := s.List(ctx, "user")
	if err != nil {
		t.Fatalf("List: %v", err)
	}
	if len(list) != 0 {
		t.Errorf("expected empty list, got %d entries", len(list))
	}
}

func TestSearch(t *testing.T) {
	s := newTestStore(t)
	ctx := context.Background()

	entries := []Entry{
		{Name: "api-patterns", Content: "REST and GraphQL patterns", Type: "reference", Scope: "user", Tags: []string{"api"}, Source: "user"},
		{Name: "db-schema", Content: "database tables and indexes", Type: "reference", Scope: "project", Tags: []string{"db"}, Source: "user"},
		{Name: "go-tips", Content: "Go language best practices", Type: "reference", Scope: "user", Tags: []string{"go"}, Source: "user"},
	}
	for _, e := range entries {
		if err := s.Save(ctx, e); err != nil {
			t.Fatalf("Save %s: %v", e.Name, err)
		}
	}

	tests := []struct {
		query string
		want  int
	}{
		{"api", 1},
		{"graphql", 1},
		{"go", 1},
		{"database", 1},
		{"nonexistent", 0},
		{"", 3},
		{"API", 1},
		{"Go", 1},
	}
	for _, tc := range tests {
		results, err := s.Search(ctx, tc.query)
		if err != nil {
			t.Fatalf("Search(%q): %v", tc.query, err)
		}
		if len(results) != tc.want {
			t.Errorf("Search(%q) = %d results, want %d", tc.query, len(results), tc.want)
		}
	}
}

func TestDelete(t *testing.T) {
	s := newTestStore(t)
	ctx := context.Background()

	entry := Entry{Name: "to-delete", Content: "x", Type: "ref", Scope: "user", Source: "user"}
	if err := s.Save(ctx, entry); err != nil {
		t.Fatalf("Save: %v", err)
	}

	deleted, err := s.Delete(ctx, "to-delete", "user")
	if err != nil {
		t.Fatalf("Delete: %v", err)
	}
	if !deleted {
		t.Error("Delete returned false, want true")
	}

	got, err := s.Get(ctx, "to-delete", "user")
	if err != nil {
		t.Fatalf("Get after delete: %v", err)
	}
	if got != nil {
		t.Error("Get after delete returned non-nil")
	}
}

func TestDeleteNonExistent(t *testing.T) {
	s := newTestStore(t)
	ctx := context.Background()

	deleted, err := s.Delete(ctx, "nonexistent", "user")
	if err != nil {
		t.Fatalf("Delete nonexistent: %v", err)
	}
	if deleted {
		t.Error("Delete nonexistent returned true, want false")
	}
}

func TestSearchNoResults(t *testing.T) {
	s := newTestStore(t)
	ctx := context.Background()

	results, err := s.Search(ctx, "zzz_nonexistent")
	if err != nil {
		t.Fatalf("Search: %v", err)
	}
	if len(results) != 0 {
		t.Errorf("expected 0 results, got %d", len(results))
	}
}

func TestConsolidate(t *testing.T) {
	s := newTestStore(t)
	ctx := context.Background()

	entries := []Entry{
		{Name: "go-syntax", Content: "Go uses := for declaration", Type: "lang-ref", Scope: "user", Tags: []string{"go", "syntax"}, Source: "user"},
		{Name: "go-concurrency", Content: "goroutines and channels", Type: "lang-ref", Scope: "user", Tags: []string{"go", "syntax"}, Source: "user"},
		{Name: "python-ref", Content: "Python uses def", Type: "lang-ref", Scope: "user", Tags: []string{"python"}, Source: "user"},
	}
	for _, e := range entries {
		if err := s.Save(ctx, e); err != nil {
			t.Fatalf("Save %s: %v", e.Name, err)
		}
	}

	result, err := s.Consolidate(ctx)
	if err != nil {
		t.Fatalf("Consolidate: %v", err)
	}

	if len(result.Actions) == 0 {
		t.Fatal("expected consolidation actions, got none")
	}

	// Verify merged entry exists (name from first entry alphabetically in the group)
	got, err := s.Get(ctx, "consolidated-go-concurrency", "user")
	if err != nil {
		t.Fatalf("Get merged: %v", err)
	}
	if got == nil {
		t.Fatal("merged entry not found")
	}
	if got.Type != "consolidated" {
		t.Errorf("Type = %q, want %q", got.Type, "consolidated")
	}

	// Verify originals deleted
	for _, name := range []string{"go-concurrency", "go-syntax"} {
		e, _ := s.Get(ctx, name, "user")
		if e != nil {
			t.Errorf("original %q should be deleted", name)
		}
	}

	// python-ref should remain (only 1 with those tags)
	e, err := s.Get(ctx, "python-ref", "user")
	if err != nil {
		t.Fatalf("Get python-ref: %v", err)
	}
	if e == nil {
		t.Error("python-ref should not be deleted")
	}
}

func TestConsolidateIdempotent(t *testing.T) {
	s := newTestStore(t)
	ctx := context.Background()

	e1 := Entry{Name: "a", Content: "x", Type: "t", Scope: "user", Tags: []string{"t"}, Source: "user"}
	e2 := Entry{Name: "b", Content: "y", Type: "t", Scope: "user", Tags: []string{"t"}, Source: "user"}
	if err := s.Save(ctx, e1); err != nil {
		t.Fatal(err)
	}
	if err := s.Save(ctx, e2); err != nil {
		t.Fatal(err)
	}

	r1, _ := s.Consolidate(ctx)
	if len(r1.Actions) == 0 {
		t.Fatal("first consolidate should produce actions")
	}

	r2, _ := s.Consolidate(ctx)
	if len(r2.Actions) != 0 {
		t.Errorf("second consolidate should be noop, got %d actions", len(r2.Actions))
	}
}

func TestPrune(t *testing.T) {
	s := newTestStore(t)
	ctx := context.Background()

	// Save two entries
	entries := []Entry{
		{Name: "fresh", Content: "x", Type: "ref", Scope: "user", Source: "user"},
		{Name: "old", Content: "y", Type: "ref", Scope: "user", Source: "user"},
	}
	for _, e := range entries {
		if err := s.Save(ctx, e); err != nil {
			t.Fatalf("Save %s: %v", e.Name, err)
		}
	}

	// Manually overwrite "old" with a past date
	oldDate := time.Now().UTC().AddDate(0, 0, -10).Format(time.RFC3339Nano)
	oldEntry := Entry{
		Name:      "old",
		Content:   "y",
		Type:      "ref",
		Scope:     "user",
		CreatedAt: oldDate,
		UpdatedAt: oldDate,
		Source:    "user",
	}
	data, _ := json.MarshalIndent(oldEntry, "", "  ")
	os.WriteFile(filepath.Join(s.userDir, "old.json"), data, 0644)

	result, err := s.Prune(ctx, 5, "user")
	if err != nil {
		t.Fatalf("Prune: %v", err)
	}
	if result.Deleted != 1 {
		t.Errorf("Deleted = %d, want 1", result.Deleted)
	}

	// Fresh should remain
	e, _ := s.Get(ctx, "fresh", "user")
	if e == nil {
		t.Error("fresh entry should remain after prune")
	}

	// Old should be gone
	e, _ = s.Get(ctx, "old", "user")
	if e != nil {
		t.Error("old entry should be deleted after prune")
	}
}

func TestPruneNoop(t *testing.T) {
	s := newTestStore(t)
	ctx := context.Background()

	e := Entry{Name: "recent", Content: "x", Type: "ref", Scope: "user", Source: "user"}
	if err := s.Save(ctx, e); err != nil {
		t.Fatal(err)
	}

	result, err := s.Prune(ctx, 365, "user")
	if err != nil {
		t.Fatalf("Prune: %v", err)
	}
	if result.Deleted != 0 {
		t.Errorf("Deleted = %d, want 0", result.Deleted)
	}
}

func TestPersistence(t *testing.T) {
	dir := t.TempDir()

	s1 := NewStore(dir)

	ctx := context.Background()
	entry := Entry{
		Name:    "persist-test",
		Content: "survives reload",
		Type:    "reference",
		Scope:   "project",
		Source:  "user",
	}
	if err := s1.Save(ctx, entry); err != nil {
		t.Fatalf("Save: %v", err)
	}

	s2 := NewStore(dir)
	got, err := s2.Get(ctx, "persist-test", "project")
	if err != nil {
		t.Fatalf("Get from new store: %v", err)
	}
	if got == nil {
		t.Fatal("entry not found after reload")
	}
	if got.Content != "survives reload" {
		t.Errorf("Content = %q, want %q", got.Content, "survives reload")
	}
}

func TestConcurrentAccess(t *testing.T) {
	s := newTestStore(t)
	ctx := context.Background()

	var wg sync.WaitGroup
	n := 20

	for i := range n {
		wg.Add(1)
		go func(i int) {
			defer wg.Done()
			name := fmt.Sprintf("concurrent-%d", i)
			e := Entry{
				Name:    name,
				Content: fmt.Sprintf("value-%d", i),
				Type:    "ref",
				Scope:   "user",
				Source:  "user",
			}
			if err := s.Save(ctx, e); err != nil {
				t.Errorf("Save %s: %v", name, err)
			}
		}(i)
	}

	wg.Wait()

	list, err := s.List(ctx, "user")
	if err != nil {
		t.Fatalf("List: %v", err)
	}
	if len(list) != n {
		t.Errorf("List = %d entries, want %d", len(list), n)
	}
}

func TestGetNonExistent(t *testing.T) {
	s := newTestStore(t)
	ctx := context.Background()

	got, err := s.Get(ctx, "does-not-exist", "user")
	if err != nil {
		t.Fatalf("Get: %v", err)
	}
	if got != nil {
		t.Error("expected nil for non-existent entry")
	}
}

func TestProjectScope(t *testing.T) {
	s := newTestStore(t)
	ctx := context.Background()

	e := Entry{Name: "proj-entry", Content: "project data", Type: "ref", Scope: "project", Source: "user"}
	if err := s.Save(ctx, e); err != nil {
		t.Fatalf("Save: %v", err)
	}

	got, err := s.Get(ctx, "proj-entry", "project")
	if err != nil {
		t.Fatalf("Get: %v", err)
	}
	if got == nil {
		t.Fatal("entry not found")
	}
	if got.Name != "proj-entry" {
		t.Errorf("Name = %q", got.Name)
	}
}
