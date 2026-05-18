package memory

import (
	"context"
	"path/filepath"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestMemoryStorePersistence(t *testing.T) {
	dir := t.TempDir()
	store := &Store{
		userDir:    filepath.Join(dir, "user"),
		projectDir: filepath.Join(dir, "project"),
	}
	ctx := context.Background()

	err := store.Save(ctx, Entry{
		Name:    "test-note",
		Content: "test content",
		Type:    "user",
		Scope:   "user",
	})
	require.NoError(t, err)

	entries, err := store.List(ctx, "user")
	require.NoError(t, err)
	assert.Equal(t, 1, len(entries))

	entry, err := store.Get(ctx, "test-note", "user")
	require.NoError(t, err)
	require.NotNil(t, entry)
	assert.Equal(t, "test content", entry.Content)

	deleted, err := store.Delete(ctx, "test-note", "user")
	require.NoError(t, err)
	assert.True(t, deleted)

	entries, err = store.Search(ctx, "test content")
	require.NoError(t, err)
	assert.Equal(t, 0, len(entries))
}

func TestMemoryStoreProjectScopePersistence(t *testing.T) {
	dir := t.TempDir()
	store := NewStore(dir)
	ctx := context.Background()

	err := store.Save(ctx, Entry{
		Name:    "project-note",
		Content: "project data",
		Type:    "config",
		Scope:   "project",
	})
	require.NoError(t, err)

	entry, err := store.Get(ctx, "project-note", "project")
	require.NoError(t, err)
	require.NotNil(t, entry)
	assert.Equal(t, "project data", entry.Content)

	entries, err := store.List(ctx, "project")
	require.NoError(t, err)
	assert.Equal(t, 1, len(entries))
}

func TestMemoryStoreReload(t *testing.T) {
	dir := t.TempDir()
	store := NewStore(dir)
	ctx := context.Background()

	err := store.Save(ctx, Entry{
		Name:    "persist-check",
		Content: "survives reload",
		Type:    "test",
		Scope:   "project",
	})
	require.NoError(t, err)

	store2 := NewStore(dir)
	entry, err := store2.Get(ctx, "persist-check", "project")
	require.NoError(t, err)
	require.NotNil(t, entry)
	assert.Equal(t, "survives reload", entry.Content)
}
