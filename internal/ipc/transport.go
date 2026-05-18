package ipc

import (
	"bufio"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"os"
	"os/exec"
	"sync"
)

// Transport управляет subprocess Python через stdin/stdout.
// Потокобезопасен (Send защищён мьютексом).
type Transport struct {
	cmd    *exec.Cmd
	stdin  io.WriteCloser
	stdout *bufio.Scanner
	mu     sync.Mutex
}

type logWriter struct{}

func (w *logWriter) Write(p []byte) (n int, err error) {
	log.Printf("[python-sidecar] %s", string(p))
	return len(p), nil
}

// NewTransport запускает Python subprocess с переданными аргументами.
// extraEnv — дополнительные переменные окружения (формат "KEY=VALUE").
func NewTransport(ctx context.Context, pythonPath string, extraEnv []string, args ...string) (*Transport, error) {
	cmd := exec.CommandContext(ctx, pythonPath, args...)
	cmd.Env = append(os.Environ(), extraEnv...)

	stdin, err := cmd.StdinPipe()
	if err != nil {
		return nil, fmt.Errorf("ipc: failed to create stdin pipe: %w", err)
	}

	stdout, err := cmd.StdoutPipe()
	if err != nil {
		stdin.Close()
		return nil, fmt.Errorf("ipc: failed to create stdout pipe: %w", err)
	}

	cmd.Stderr = &logWriter{}

	if err := cmd.Start(); err != nil {
		stdin.Close()
		stdout.Close()
		return nil, fmt.Errorf("ipc: failed to start subprocess: %w", err)
	}

	return &Transport{
		cmd:    cmd,
		stdin:  stdin,
		stdout: bufio.NewScanner(stdout),
	}, nil
}

// Send отправляет JSON-RPC запрос в stdin subprocess и читает ответ из stdout.
func (t *Transport) Send(ctx context.Context, req *Request) (*Response, error) {
	t.mu.Lock()
	defer t.mu.Unlock()

	data, err := json.Marshal(req)
	if err != nil {
		return nil, fmt.Errorf("ipc: failed to marshal request: %w", err)
	}

	if _, err := t.stdin.Write(data); err != nil {
		return nil, fmt.Errorf("ipc: failed to write to stdin: %w", err)
	}
	if _, err := t.stdin.Write([]byte("\n")); err != nil {
		return nil, fmt.Errorf("ipc: failed to write newline to stdin: %w", err)
	}

	type readResult struct {
		line string
		err  error
	}

	resultCh := make(chan readResult, 1)
	go func() {
		if t.stdout.Scan() {
			resultCh <- readResult{line: t.stdout.Text()}
		} else {
			err := t.stdout.Err()
			if err == nil {
				err = io.ErrUnexpectedEOF
			}
			resultCh <- readResult{err: err}
		}
	}()

	select {
	case <-ctx.Done():
		return nil, ctx.Err()
	case r := <-resultCh:
		if r.err != nil {
			return nil, fmt.Errorf("ipc: failed to read from stdout: %w", r.err)
		}

		var resp Response
		if err := json.Unmarshal([]byte(r.line), &resp); err != nil {
			return nil, fmt.Errorf("ipc: failed to unmarshal response: %w", err)
		}

		return &resp, nil
	}
}

// Close закрывает stdin и ожидает завершения процесса.
func (t *Transport) Close() error {
	err := t.stdin.Close()
	if waitErr := t.cmd.Wait(); waitErr != nil && err == nil {
		err = waitErr
	}
	return err
}
