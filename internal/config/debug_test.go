package config

import (
	"fmt"
	"testing"
)

func TestDebugLoadConfig(t *testing.T) {
	cfg, err := LoadConfig("../../config.yaml")
	if err != nil {
		t.Fatalf("error: %v", err)
	}
	fmt.Printf("LLMProvider: %q\n", cfg.LLMProvider)
	fmt.Printf("LLMModel: %q\n", cfg.LLMModel)
	fmt.Printf("Temperature: %v\n", cfg.Temperature)
	fmt.Printf("MaxTokens: %d\n", cfg.MaxTokens)
	fmt.Printf("OpenAI.BaseURL: %q\n", cfg.OpenAI.BaseURL)
	fmt.Printf("OpenAI.APIKey: %q\n", cfg.OpenAI.APIKey)
	fmt.Printf("Ollama.URL: %q\n", cfg.Ollama.URL)
}
