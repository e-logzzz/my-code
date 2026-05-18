package config

import (
	"os"
	"path/filepath"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestDefault(t *testing.T) {
	t.Parallel()

	cfg := Default()
	require.NotNil(t, cfg)
	assert.Equal(t, "ollama", cfg.LLMProvider)
	assert.Equal(t, "llama3", cfg.LLMModel)
	assert.Equal(t, 0.3, cfg.Temperature)
	assert.Equal(t, 8192, cfg.MaxTokens)
	assert.Equal(t, "info", cfg.LogLevel)
	assert.Equal(t, "https://api.openai.com/v1", cfg.OpenAI.BaseURL)
	assert.Equal(t, "http://localhost:11434", cfg.Ollama.URL)
	assert.Empty(t, cfg.OpenAI.APIKey)
}

func TestLoadConfig(t *testing.T) {
	t.Parallel()

	dir := t.TempDir()
	configPath := filepath.Join(dir, "config.yaml")

	configContent := `
llm_provider: openai
llm_model: gpt-4
temperature: 0.7
max_tokens: 4096
log_level: debug
openai:
  api_key: sk-test123
  base_url: https://custom.openai.com/v1
ollama:
  url: http://custom.ollama:11434
`
	err := os.WriteFile(configPath, []byte(configContent), 0644)
	require.NoError(t, err)

	cfg, err := LoadConfig(configPath)
	require.NoError(t, err)
	require.NotNil(t, cfg)

	assert.Equal(t, "openai", cfg.LLMProvider)
	assert.Equal(t, "gpt-4", cfg.LLMModel)
	assert.Equal(t, 0.7, cfg.Temperature)
	assert.Equal(t, 4096, cfg.MaxTokens)
	assert.Equal(t, "debug", cfg.LogLevel)
	assert.Equal(t, "sk-test123", cfg.OpenAI.APIKey)
	assert.Equal(t, "https://custom.openai.com/v1", cfg.OpenAI.BaseURL)
	assert.Equal(t, "http://custom.ollama:11434", cfg.Ollama.URL)
}

func TestCreateDefaultConfig(t *testing.T) {
	t.Parallel()

	dir := t.TempDir()
	configPath := filepath.Join(dir, "config.yaml")

	err := CreateDefaultConfig(configPath)
	require.NoError(t, err)

	_, err = os.Stat(configPath)
	assert.NoError(t, err, "config file should exist")

	cfg, err := LoadConfig(configPath)
	require.NoError(t, err)
	require.NotNil(t, cfg)
	assert.Equal(t, Default().LLMProvider, cfg.LLMProvider)
	assert.Equal(t, Default().LLMModel, cfg.LLMModel)
}

func TestCreateDefaultConfigCreatesDir(t *testing.T) {
	t.Parallel()

	dir := t.TempDir()
	configPath := filepath.Join(dir, "sub", "nested", "config.yaml")

	err := CreateDefaultConfig(configPath)
	require.NoError(t, err)

	_, err = os.Stat(configPath)
	assert.NoError(t, err, "config file should be created in nested dir")
}

func TestFindConfig(t *testing.T) {
	t.Run("from env var", func(t *testing.T) {
		dir := t.TempDir()
		configPath := filepath.Join(dir, "custom.yaml")
		err := os.WriteFile(configPath, []byte("llm_provider: ollama\nllm_model: test\n"), 0644)
		require.NoError(t, err)

		t.Setenv("MY_CODE_CONFIG", configPath)

		found := FindConfig()
		assert.Equal(t, configPath, found)
	})
}

func TestValidateConfig(t *testing.T) {
	t.Parallel()

	t.Run("valid openai", func(t *testing.T) {
		dir := t.TempDir()
		configPath := filepath.Join(dir, "valid.yaml")
		err := os.WriteFile(configPath, []byte("llm_provider: openai\nllm_model: gpt-4\n"), 0644)
		require.NoError(t, err)

		err = ValidateConfig(configPath)
		assert.NoError(t, err)
	})

	t.Run("valid ollama", func(t *testing.T) {
		dir := t.TempDir()
		configPath := filepath.Join(dir, "valid2.yaml")
		err := os.WriteFile(configPath, []byte("llm_provider: ollama\nllm_model: llama3\n"), 0644)
		require.NoError(t, err)

		err = ValidateConfig(configPath)
		assert.NoError(t, err)
	})

	t.Run("invalid provider", func(t *testing.T) {
		dir := t.TempDir()
		configPath := filepath.Join(dir, "invalid.yaml")
		err := os.WriteFile(configPath, []byte("llm_provider: invalid\nllm_model: test\n"), 0644)
		require.NoError(t, err)

		err = ValidateConfig(configPath)
		assert.Error(t, err)
		assert.Contains(t, err.Error(), "llm_provider must be 'openai' or 'ollama'")
	})

	t.Run("nonexistent file", func(t *testing.T) {
		err := ValidateConfig("/nonexistent/path/config.yaml")
		assert.Error(t, err)
	})
}

func TestDefaultValuesMatchConfig(t *testing.T) {
	t.Parallel()

	dir := t.TempDir()
	configPath := filepath.Join(dir, "partial.yaml")
	err := os.WriteFile(configPath, []byte("llm_provider: ollama\nllm_model: test\n"), 0644)
	require.NoError(t, err)

	cfg, err := LoadConfig(configPath)
	require.NoError(t, err)

	// Values not in the file should use zero values (viper unmarshals to zero)
	assert.Equal(t, 0.0, cfg.Temperature)
	assert.Equal(t, 0, cfg.MaxTokens)
	assert.Equal(t, "", cfg.LogLevel)
}
