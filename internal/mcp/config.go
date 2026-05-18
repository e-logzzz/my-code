package mcp

import (
	"encoding/json"
	"fmt"
	"os"
)

type configFile struct {
	Servers map[string]Config `json:"servers"`
}

func LoadConfig(path string) (map[string]Config, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("mcp: failed to read config %s: %w", path, err)
	}

	var cfg configFile
	if err := json.Unmarshal(data, &cfg); err != nil {
		return nil, fmt.Errorf("mcp: failed to parse config %s: %w", path, err)
	}

	for name, srv := range cfg.Servers {
		if srv.Name == "" {
			srv.Name = name
			cfg.Servers[name] = srv
		}
	}

	return cfg.Servers, nil
}
