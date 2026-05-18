// Package ipc — дополнительные конструкторы для тестирования.
package ipc

// NewClientWithTransport создаёт IPC клиент с заданным транспортом.
// Используется в тестах для инъекции mock-транспорта.
func NewClientWithTransport(transport *Transport) *Client {
	return &Client{transport: transport}
}
