package llm

import (
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestNewProvider(t *testing.T) {
	t.Parallel()

	t.Run("creates openai provider", func(t *testing.T) {
		p := NewProvider("openai", "sk-test", "https://api.openai.com/v1", "gpt-4")
		require.NotNil(t, p)
		assert.Equal(t, "openai", p.Name())

		openAIProvider, ok := p.(*OpenAIProvider)
		require.True(t, ok, "should be *OpenAIProvider")
		assert.Equal(t, "sk-test", openAIProvider.apiKey)
		assert.Equal(t, "https://api.openai.com/v1", openAIProvider.baseURL)
		assert.Equal(t, "gpt-4", openAIProvider.model)
	})

	t.Run("creates ollama provider", func(t *testing.T) {
		p := NewProvider("ollama", "", "http://localhost:11434", "llama3")
		require.NotNil(t, p)
		assert.Equal(t, "ollama", p.Name())

		ollamaProvider, ok := p.(*OllamaProvider)
		require.True(t, ok, "should be *OllamaProvider")
		assert.Equal(t, "http://localhost:11434", ollamaProvider.baseURL)
		assert.Equal(t, "llama3", ollamaProvider.model)
	})

	t.Run("unknown type defaults to ollama", func(t *testing.T) {
		p := NewProvider("unknown", "", "", "model")
		require.NotNil(t, p)
		assert.Equal(t, "ollama", p.Name())
	})
}

func TestOpenAIProviderInitialization(t *testing.T) {
	t.Parallel()

	t.Run("empty baseURL uses default", func(t *testing.T) {
		p := NewOpenAIProvider("sk-key", "", "gpt-4")
		require.NotNil(t, p)
		assert.Equal(t, "https://api.openai.com/v1", p.baseURL)
	})

	t.Run("trailing slash is trimmed", func(t *testing.T) {
		p := NewOpenAIProvider("sk-key", "https://custom.com/v1/", "gpt-4")
		assert.Equal(t, "https://custom.com/v1", p.baseURL)
	})

	t.Run("name returns openai", func(t *testing.T) {
		p := NewOpenAIProvider("", "", "")
		assert.Equal(t, "openai", p.Name())
	})
}

func TestOllamaProviderInitialization(t *testing.T) {
	t.Parallel()

	t.Run("empty baseURL uses default", func(t *testing.T) {
		p := NewOllamaProvider("", "llama3")
		require.NotNil(t, p)
		assert.Equal(t, "http://localhost:11434", p.baseURL)
	})

	t.Run("trailing slash is trimmed", func(t *testing.T) {
		p := NewOllamaProvider("http://custom:11434/", "model")
		assert.Equal(t, "http://custom:11434", p.baseURL)
	})

	t.Run("name returns ollama", func(t *testing.T) {
		p := NewOllamaProvider("", "")
		assert.Equal(t, "ollama", p.Name())
	})
}

func TestMockProviderDefaults(t *testing.T) {
	t.Parallel()

	p := &MockProvider{}
	assert.Equal(t, "mock-provider", p.Name())

	resp, err := p.Complete(nil, CompletionRequest{})
	require.NoError(t, err)
	assert.Equal(t, RoleAssistant, resp.Message.Role)
	assert.Equal(t, "mock response", resp.Message.Content)

	ch, err := p.CompleteStream(nil, CompletionRequest{})
	require.NoError(t, err)
	events := make([]StreamEvent, 0)
	for e := range ch {
		events = append(events, e)
	}
	require.Len(t, events, 1)
	assert.Equal(t, "mock stream response", events[0].Content)
	assert.True(t, events[0].Done)
}
