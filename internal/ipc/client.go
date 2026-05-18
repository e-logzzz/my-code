package ipc

import (
	"context"
	"encoding/json"
	"fmt"
	"os/exec"
	"sync/atomic"
)

// Client представляет JSON-RPC клиент, общающийся с Python sidecar через stdio.
type Client struct {
	transport *Transport
	id        atomic.Int64
}

// NewClient создаёт новый IPC клиент.
// Ищет python3 в PATH, запускает "python3 -m my_code_python" с PYTHONPATH=src.
func NewClient(ctx context.Context) (*Client, error) {
	pythonPath, err := exec.LookPath("python3")
	if err != nil {
		return nil, fmt.Errorf("ipc: python3 not found in PATH: %w", err)
	}

	env := []string{"PYTHONPATH=src"}

	transport, err := NewTransport(ctx, pythonPath, env, "-m", "my_code_python")
	if err != nil {
		return nil, fmt.Errorf("ipc: failed to create transport: %w", err)
	}

	return &Client{
		transport: transport,
	}, nil
}

// Call отправляет JSON-RPC запрос и десериализует результат в result.
// Если result == nil, результат игнорируется (для void-методов).
func (c *Client) Call(ctx context.Context, method string, params, result interface{}) error {
	var rawParams json.RawMessage
	if params != nil {
		data, err := json.Marshal(params)
		if err != nil {
			return fmt.Errorf("ipc: failed to marshal params for %s: %w", method, err)
		}
		rawParams = data
	}

	id := c.id.Add(1)

	req := &Request{
		JSONRPC: JSONRPCVersion,
		Method:  method,
		Params:  rawParams,
		ID:      id,
	}

	resp, err := c.transport.Send(ctx, req)
	if err != nil {
		return fmt.Errorf("ipc: transport send failed for %s: %w", method, err)
	}

	if resp.Error != nil {
		return fmt.Errorf("ipc: RPC error for %s: code=%d message=%s", method, resp.Error.Code, resp.Error.Message)
	}

	if result != nil && len(resp.Result) > 0 && string(resp.Result) != "null" {
		if err := json.Unmarshal(resp.Result, result); err != nil {
			return fmt.Errorf("ipc: failed to unmarshal result for %s: %w", method, err)
		}
	}

	return nil
}

// Ping отправляет ping-запрос для health check.
func (c *Client) Ping(ctx context.Context) (string, error) {
	var result string
	if err := c.Call(ctx, "ping", nil, &result); err != nil {
		return "", err
	}
	return result, nil
}

// Close закрывает транспорт и ожидает завершения процесса.
func (c *Client) Close() error {
	return c.transport.Close()
}
