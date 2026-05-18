// Package ipc реализует JSON-RPC 2.0 клиент поверх stdio транспорта.
package ipc

import "encoding/json"

const (
	// JSONRPCVersion — версия протокола JSON-RPC 2.0
	JSONRPCVersion = "2.0"

	// Стандартные коды ошибок JSON-RPC 2.0
	ErrParse          = -32700
	ErrInvalidRequest = -32600
	ErrMethodNotFound = -32601
	ErrInvalidParams  = -32602
	ErrInternal       = -32603
)

// Request представляет JSON-RPC 2.0 запрос.
type Request struct {
	JSONRPC string          `json:"jsonrpc"`
	Method  string          `json:"method"`
	Params  json.RawMessage `json:"params,omitempty"`
	ID      int64           `json:"id"`
}

// Response представляет JSON-RPC 2.0 ответ.
type Response struct {
	JSONRPC string          `json:"jsonrpc"`
	Result  json.RawMessage `json:"result,omitempty"`
	Error   *RPCError       `json:"error,omitempty"`
	ID      int64           `json:"id"`
}

// RPCError представляет ошибку JSON-RPC 2.0.
type RPCError struct {
	Code    int              `json:"code"`
	Message string           `json:"message"`
	Data    json.RawMessage  `json:"data,omitempty"`
}

func (e *RPCError) Error() string {
	return e.Message
}
