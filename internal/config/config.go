package config

import (
	"fmt"
	"os"
	"path/filepath"

	"github.com/spf13/viper"
)

type Config struct {
	LLMProvider    string       `mapstructure:"llm_provider"`
	LLMModel       string       `mapstructure:"llm_model"`
	Temperature    float64      `mapstructure:"temperature"`
	MaxTokens      int          `mapstructure:"max_tokens"`
	PermissionMode string       `mapstructure:"permission_mode"`
	OpenAI         OpenAIConfig `mapstructure:"openai"`
	Ollama         OllamaConfig `mapstructure:"ollama"`
	LogLevel       string       `mapstructure:"log_level"`
}

type OpenAIConfig struct {
	APIKey  string `mapstructure:"api_key"`
	BaseURL string `mapstructure:"base_url"`
}

type OllamaConfig struct {
	URL string `mapstructure:"url"`
}

func Default() *Config {
	return &Config{
		LLMProvider:    "ollama",
		LLMModel:       "llama3",
		Temperature:    0.3,
		MaxTokens:      8192,
		PermissionMode: "always_allow",
		OpenAI: OpenAIConfig{
			BaseURL: "https://api.openai.com/v1",
		},
		Ollama: OllamaConfig{
			URL: "http://localhost:11434",
		},
		LogLevel: "info",
	}
}

func FindConfig() string {
	if p := os.Getenv("MY_CODE_CONFIG"); p != "" {
		return p
	}

	home, _ := os.UserHomeDir()

	// Папка рядом с бинарём (для запуска из любой директории)
	binDir := executableDir()

	for _, p := range []string{
		"config.yaml",
		".my-code.yaml",
		filepath.Join(home, ".config", "my-code", "config.yaml"),
	} {
		if _, err := os.Stat(p); err == nil {
			return p
		}
	}

	// Проверяем рядом с бинарём
	if binDir != "" {
		for _, name := range []string{"config.yaml", ".my-code.yaml"} {
			p := filepath.Join(binDir, name)
			if _, err := os.Stat(p); err == nil {
				return p
			}
		}
	}

	return ""
}

// executableDir возвращает директорию текущего исполняемого файла.
func executableDir() string {
	exe, err := os.Executable()
	if err != nil {
		return ""
	}
	return filepath.Dir(exe)
}

func LoadConfig(path string) (*Config, error) {
	v := viper.New()
	v.SetConfigFile(path)
	v.SetEnvPrefix("MY_CODE")
	v.AutomaticEnv()

	if err := v.ReadInConfig(); err != nil {
		return nil, fmt.Errorf("read config: %w", err)
	}

	// Маппинг вложенных ключей (llm.provider -> llm_provider)
	mapNestedToFlat(v)

	var cfg Config
	if err := v.Unmarshal(&cfg); err != nil {
		return nil, fmt.Errorf("unmarshal config: %w", err)
	}

	return &cfg, nil
}

// mapNestedToFlat переносит значения из вложенного YAML (llm: {provider, model...})
// в плоские ключи, ожидаемые структурой Config.
func mapNestedToFlat(v *viper.Viper) {
	mappings := map[string]string{
		"llm.provider":     "llm_provider",
		"llm.model":        "llm_model",
		"llm.temperature":  "temperature",
		"llm.max_tokens":   "max_tokens",
		"llm.base_url":     "ollama.url",
		"permissions.mode": "permission_mode",
	}
	for nested, flat := range mappings {
		if val := v.Get(nested); val != nil {
			v.Set(flat, val)
		}
	}
}

func CreateDefaultConfig(path string) error {
	cfg := Default()

	v := viper.New()
	v.Set("llm_provider", cfg.LLMProvider)
	v.Set("llm_model", cfg.LLMModel)
	v.Set("temperature", cfg.Temperature)
	v.Set("max_tokens", cfg.MaxTokens)
	v.Set("permission_mode", cfg.PermissionMode)
	v.Set("openai.api_key", cfg.OpenAI.APIKey)
	v.Set("openai.base_url", cfg.OpenAI.BaseURL)
	v.Set("ollama.url", cfg.Ollama.URL)
	v.Set("log_level", cfg.LogLevel)

	dir := filepath.Dir(path)
	if dir != "." {
		if err := os.MkdirAll(dir, 0755); err != nil {
			return fmt.Errorf("create config dir: %w", err)
		}
	}

	return v.WriteConfigAs(path)
}

func ValidateConfig(path string) error {
	cfg, err := LoadConfig(path)
	if err != nil {
		return err
	}

	if cfg.LLMProvider != "openai" && cfg.LLMProvider != "ollama" {
		return fmt.Errorf("llm_provider must be 'openai' or 'ollama', got %q", cfg.LLMProvider)
	}

	return nil
}
