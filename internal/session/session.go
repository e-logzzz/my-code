// Package session — управление сессиями чата (Go-обёртка над Python sidecar).
package session

import "context"

// Session — интерфейс одной сессии чата.
type Session interface {
	ID() string
	Model() string
	Provider() string
	Title() string
	AddMessage(ctx context.Context, role, content string) error
	History(ctx context.Context) ([]Message, error)
}

// Message — сообщение в сессии.
type Message struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}

// Manager — менеджер сессий.
type Manager interface {
	List(ctx context.Context, limit int) ([]Session, error)
	Create(ctx context.Context, model, provider string) (Session, error)
	Get(ctx context.Context, id string) (Session, error)
	Delete(ctx context.Context, id string) error
	Search(ctx context.Context, query string, limit int) ([]Session, error)
}
