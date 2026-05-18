package agent

import (
	"context"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"

	"my-code/internal/llm"
	"my-code/internal/tools"
)

// mockSessionPersister реализует SessionPersister для тестов.
type mockSessionPersister struct {
	saveFn   func(ctx context.Context, messages []llm.Message, model, provider, sessionID string) (string, error)
	loadFn   func(ctx context.Context, sessionID string) ([]llm.Message, error)
	listFn   func(ctx context.Context, limit int) ([]SessionEntry, error)
}

func (m *mockSessionPersister) Save(ctx context.Context, messages []llm.Message, model, provider, sessionID string) (string, error) {
	if m.saveFn != nil {
		return m.saveFn(ctx, messages, model, provider, sessionID)
	}
	return "test-session-id", nil
}

func (m *mockSessionPersister) Load(ctx context.Context, sessionID string) ([]llm.Message, error) {
	if m.loadFn != nil {
		return m.loadFn(ctx, sessionID)
	}
	return nil, nil
}

func (m *mockSessionPersister) List(ctx context.Context, limit int) ([]SessionEntry, error) {
	if m.listFn != nil {
		return m.listFn(ctx, limit)
	}
	return nil, nil
}

// mockMemoryProvider реализует MemoryProvider для тестов.
type mockMemoryProvider struct {
	searchFn func(ctx context.Context, query string) ([]MemoryEntry, error)
}

func (m *mockMemoryProvider) List(ctx context.Context, scope string) ([]MemoryEntry, error) {
	return nil, nil
}

func (m *mockMemoryProvider) Save(ctx context.Context, entry MemoryEntryInput) error {
	return nil
}

func (m *mockMemoryProvider) Search(ctx context.Context, query string) ([]MemoryEntry, error) {
	if m.searchFn != nil {
		return m.searchFn(ctx, query)
	}
	return nil, nil
}

func (m *mockMemoryProvider) Delete(ctx context.Context, name, scope string) (bool, error) {
	return true, nil
}

func TestSaveAndLoadSession(t *testing.T) {
	t.Run("save session with persister", func(t *testing.T) {
		var savedMessages []llm.Message
		var savedModel, savedProvider, savedSessionID string

		persister := &mockSessionPersister{
			saveFn: func(ctx context.Context, messages []llm.Message, model, provider, sessionID string) (string, error) {
				savedMessages = messages
				savedModel = model
				savedProvider = provider
				savedSessionID = sessionID
				return "saved-id-123", nil
			},
		}

		provider := &llm.MockProvider{}
		reg := tools.NewRegistry()
		l := New(provider, reg, LoopConfig{
			Model:            "test-model",
			SystemPrompt:     "test prompt",
			SessionPersister: persister,
		})

		l.messages = append(l.messages, llm.Message{Role: llm.RoleUser, Content: "hello"})

		id, err := l.SaveSession(context.Background())
		require.NoError(t, err)
		assert.Equal(t, "saved-id-123", id)
		assert.Equal(t, "test-model", savedModel)
		assert.Equal(t, "mock-provider", savedProvider)
		assert.Equal(t, "", savedSessionID)
		assert.Len(t, savedMessages, 2) // system + user
	})

	t.Run("load session with persister", func(t *testing.T) {
		expectedMessages := []llm.Message{
			{Role: llm.RoleSystem, Content: "test prompt"},
			{Role: llm.RoleUser, Content: "loaded message"},
		}

		persister := &mockSessionPersister{
			loadFn: func(ctx context.Context, sessionID string) ([]llm.Message, error) {
				assert.Equal(t, "load-id", sessionID)
				return expectedMessages, nil
			},
		}

		provider := &llm.MockProvider{}
		reg := tools.NewRegistry()
		l := New(provider, reg, LoopConfig{
			SystemPrompt:     "test prompt",
			SessionPersister: persister,
		})

		err := l.LoadSession(context.Background(), "load-id")
		require.NoError(t, err)
		assert.Equal(t, "load-id", l.SessionID())
		assert.Equal(t, expectedMessages, l.History())
	})

	t.Run("nil persister is no-op", func(t *testing.T) {
		provider := &llm.MockProvider{}
		reg := tools.NewRegistry()
		l := New(provider, reg, DefaultConfig())

		id, err := l.SaveSession(context.Background())
		require.NoError(t, err)
		assert.Equal(t, "", id)

		err = l.LoadSession(context.Background(), "any-id")
		require.NoError(t, err)
		assert.Equal(t, "", l.SessionID())
	})
}

func TestInjectMemoryContext(t *testing.T) {
	t.Run("injects relevant memory", func(t *testing.T) {
		memory := &mockMemoryProvider{
			searchFn: func(ctx context.Context, query string) ([]MemoryEntry, error) {
				assert.Contains(t, query, "как работает")
				return []MemoryEntry{
					{Name: "api-docs", Content: "API принимает JSON", Type: "docs"},
				}, nil
			},
		}

		messages := []llm.Message{
			{Role: llm.RoleSystem, Content: "prompt"},
			{Role: llm.RoleUser, Content: "расскажи как работает API"},
		}

		result, err := InjectMemoryContext(context.Background(), messages, memory)
		require.NoError(t, err)
		require.Len(t, result, 3)
		assert.Equal(t, llm.RoleSystem, result[2].Role)
		assert.Contains(t, result[2].Content, "API принимает JSON")
	})

	t.Run("no memory returns original messages", func(t *testing.T) {
		memory := &mockMemoryProvider{
			searchFn: func(ctx context.Context, query string) ([]MemoryEntry, error) {
				return nil, nil
			},
		}

		messages := []llm.Message{
			{Role: llm.RoleSystem, Content: "prompt"},
			{Role: llm.RoleUser, Content: "question"},
		}

		result, err := InjectMemoryContext(context.Background(), messages, memory)
		require.NoError(t, err)
		assert.Len(t, result, 2)
	})

	t.Run("nil memory returns original messages", func(t *testing.T) {
		messages := []llm.Message{
			{Role: llm.RoleUser, Content: "question"},
		}

		result, err := InjectMemoryContext(context.Background(), messages, nil)
		require.NoError(t, err)
		assert.Len(t, result, 1)
	})

	t.Run("ignored when no user query", func(t *testing.T) {
		var searched bool
		memory := &mockMemoryProvider{
			searchFn: func(ctx context.Context, query string) ([]MemoryEntry, error) {
				searched = true
				return nil, nil
			},
		}

		messages := []llm.Message{
			{Role: llm.RoleSystem, Content: "only system"},
		}

		result, err := InjectMemoryContext(context.Background(), messages, memory)
		require.NoError(t, err)
		assert.Len(t, result, 1)
		assert.False(t, searched)
	})
}
