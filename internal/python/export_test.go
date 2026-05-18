// Package python — тестовые экспорты.
// Этот файл позволяет тестам создавать Python Client с заданным IPC клиентом.
package python

import "my-code/internal/ipc"

// NewClientWithIPC создаёт Python клиент с заданным IPC клиентом.
// Используется только в тестах для инъекции mock-транспорта.
func NewClientWithIPC(ipcClient *ipc.Client) *Client {
	return &Client{ipc: ipcClient}
}
