package python

import "my-code/internal/ipc"

// NewClientWithIPC creates a Python client with a given IPC client.
// Used in tests to inject a mock transport.
func NewClientWithIPC(ipcClient *ipc.Client) *Client {
	return &Client{ipc: ipcClient}
}
