// Package session — моки для тестирования компонентов, зависящих от Session.
package session

import "context"

// MockSession — мок одной сессии чата.
type MockSession struct {
	IDFn        func() string
	ModelFn     func() string
	ProviderFn  func() string
	TitleFn     func() string
	AddMessageFn func(ctx context.Context, role, content string) error
	HistoryFn   func(ctx context.Context) ([]Message, error)
}

func (m *MockSession) ID() string {
	if m.IDFn == nil {
		return "mock-session-id"
	}
	return m.IDFn()
}

func (m *MockSession) Model() string {
	if m.ModelFn == nil {
		return "mock-model"
	}
	return m.ModelFn()
}

func (m *MockSession) Provider() string {
	if m.ProviderFn == nil {
		return "mock-provider"
	}
	return m.ProviderFn()
}

func (m *MockSession) Title() string {
	if m.TitleFn == nil {
		return "Mock Session"
	}
	return m.TitleFn()
}

func (m *MockSession) AddMessage(ctx context.Context, role, content string) error {
	if m.AddMessageFn == nil {
		return nil
	}
	return m.AddMessageFn(ctx, role, content)
}

func (m *MockSession) History(ctx context.Context) ([]Message, error) {
	if m.HistoryFn == nil {
		return nil, nil
	}
	return m.HistoryFn(ctx)
}

// MockManager — мок менеджера сессий.
type MockManager struct {
	ListFn   func(ctx context.Context, limit int) ([]Session, error)
	CreateFn func(ctx context.Context, model, provider string) (Session, error)
	GetFn    func(ctx context.Context, id string) (Session, error)
	DeleteFn func(ctx context.Context, id string) error
	SearchFn func(ctx context.Context, query string, limit int) ([]Session, error)
}

func (m *MockManager) List(ctx context.Context, limit int) ([]Session, error) {
	if m.ListFn == nil {
		return nil, nil
	}
	return m.ListFn(ctx, limit)
}

func (m *MockManager) Create(ctx context.Context, model, provider string) (Session, error) {
	if m.CreateFn == nil {
		return &MockSession{}, nil
	}
	return m.CreateFn(ctx, model, provider)
}

func (m *MockManager) Get(ctx context.Context, id string) (Session, error) {
	if m.GetFn == nil {
		return &MockSession{}, nil
	}
	return m.GetFn(ctx, id)
}

func (m *MockManager) Delete(ctx context.Context, id string) error {
	if m.DeleteFn == nil {
		return nil
	}
	return m.DeleteFn(ctx, id)
}

func (m *MockManager) Search(ctx context.Context, query string, limit int) ([]Session, error) {
	if m.SearchFn == nil {
		return nil, nil
	}
	return m.SearchFn(ctx, query, limit)
}
