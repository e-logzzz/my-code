package memory

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"
)

type Entry struct {
	Name       string   `json:"name"`
	Content    string   `json:"content"`
	Type       string   `json:"type"`
	Scope      string   `json:"scope"`
	Tags       []string `json:"tags,omitempty"`
	CreatedAt  string   `json:"created_at"`
	UpdatedAt  string   `json:"updated_at"`
	Confidence float64  `json:"confidence"`
	Source     string   `json:"source"`
}

type Store struct {
	mu         sync.RWMutex
	userDir    string
	projectDir string
}

func NewStore(projectRoot string) *Store {
	home, _ := os.UserHomeDir()
	return &Store{
		userDir:    filepath.Join(home, ".my-code", "memory"),
		projectDir: filepath.Join(projectRoot, ".my-code", "memory"),
	}
}

func (s *Store) baseDir(scope string) string {
	switch scope {
	case "project":
		return s.projectDir
	default:
		return s.userDir
	}
}

func (s *Store) filePath(name, scope string) string {
	return filepath.Join(s.baseDir(scope), name+".json")
}

func (s *Store) List(ctx context.Context, scope string) ([]Entry, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()
	return s.listLocked(ctx, scope)
}

func (s *Store) listLocked(_ context.Context, scope string) ([]Entry, error) {
	dir := s.baseDir(scope)
	entries, err := os.ReadDir(dir)
	if err != nil {
		if os.IsNotExist(err) {
			return []Entry{}, nil
		}
		return nil, fmt.Errorf("read dir %s: %w", dir, err)
	}

	var result []Entry
	for _, e := range entries {
		if e.IsDir() || !strings.HasSuffix(e.Name(), ".json") {
			continue
		}
		data, err := os.ReadFile(filepath.Join(dir, e.Name()))
		if err != nil {
			continue
		}
		var entry Entry
		if err := json.Unmarshal(data, &entry); err != nil {
			continue
		}
		result = append(result, entry)
	}

	sort.Slice(result, func(i, j int) bool {
		return result[i].Name < result[j].Name
	})
	return result, nil
}

func (s *Store) Save(ctx context.Context, entry Entry) error {
	s.mu.Lock()
	defer s.mu.Unlock()

	dir := s.baseDir(entry.Scope)
	if err := os.MkdirAll(dir, 0755); err != nil {
		return fmt.Errorf("mkdir %s: %w", dir, err)
	}

	now := time.Now().UTC().Format(time.RFC3339Nano)
	entry.UpdatedAt = now

	path := s.filePath(entry.Name, entry.Scope)
	if _, err := os.Stat(path); err == nil {
		data, err := os.ReadFile(path)
		if err == nil {
			var old Entry
			if json.Unmarshal(data, &old) == nil {
				entry.CreatedAt = old.CreatedAt
			}
		}
	} else {
		entry.CreatedAt = now
	}

	data, err := json.MarshalIndent(entry, "", "  ")
	if err != nil {
		return fmt.Errorf("marshal: %w", err)
	}
	if err := os.WriteFile(path, data, 0644); err != nil {
		return fmt.Errorf("write %s: %w", path, err)
	}
	return nil
}

func (s *Store) Search(ctx context.Context, query string) ([]Entry, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()

	all, err := s.listLocked(ctx, "user")
	if err != nil {
		return nil, err
	}
	proj, err := s.listLocked(ctx, "project")
	if err != nil {
		return nil, err
	}
	all = append(all, proj...)

	if query == "" {
		return all, nil
	}

	q := strings.ToLower(query)
	var result []Entry
	for _, e := range all {
		if strings.Contains(strings.ToLower(e.Name), q) ||
			strings.Contains(strings.ToLower(e.Content), q) {
			result = append(result, e)
		}
	}
	return result, nil
}

func (s *Store) Delete(ctx context.Context, name, scope string) (bool, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	path := s.filePath(name, scope)
	if err := os.Remove(path); err != nil {
		if os.IsNotExist(err) {
			return false, nil
		}
		return false, fmt.Errorf("remove %s: %w", path, err)
	}
	return true, nil
}

func (s *Store) Get(ctx context.Context, name, scope string) (*Entry, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()

	path := s.filePath(name, scope)
	data, err := os.ReadFile(path)
	if err != nil {
		if os.IsNotExist(err) {
			return nil, nil
		}
		return nil, fmt.Errorf("read %s: %w", path, err)
	}
	var entry Entry
	if err := json.Unmarshal(data, &entry); err != nil {
		return nil, fmt.Errorf("unmarshal %s: %w", path, err)
	}
	return &entry, nil
}
