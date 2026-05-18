package cli

import (
	"fmt"

	"github.com/spf13/cobra"
)

var sessionCmd = &cobra.Command{
	Use:   "session",
	Short: "Управление сессиями",
}

var sessionListCmd = &cobra.Command{
	Use:   "list",
	Short: "Список сессий",
	RunE: func(cmd *cobra.Command, args []string) error {
		if rootApp == nil {
			return fmt.Errorf("приложение не инициализировано")
		}

		sessions, err := rootApp.Python.SessionList(rootCtx, 20)
		if err != nil {
			return fmt.Errorf("ошибка получения списка сессий: %w", err)
		}

		if len(sessions) == 0 {
			fmt.Println("Нет сохранённых сессий.")
			return nil
		}

		for _, s := range sessions {
			fmt.Printf("%s  %s  %s\n", s.ID, s.Title, s.CreatedAt)
		}
		return nil
	},
}

var sessionLoadCmd = &cobra.Command{
	Use:   "load <session-id>",
	Short: "Загрузить сессию",
	Args:  cobra.ExactArgs(1),
	RunE: func(cmd *cobra.Command, args []string) error {
		if rootApp == nil {
			return fmt.Errorf("приложение не инициализировано")
		}

		sessionID := args[0]
		if err := rootApp.Agent.LoadSession(rootCtx, sessionID); err != nil {
			return fmt.Errorf("ошибка загрузки сессии: %w", err)
		}
		rootApp.SessionID = sessionID
		fmt.Printf("Сессия %s загружена (%d сообщений).\n", sessionID, len(rootApp.Agent.History()))
		return nil
	},
}

var sessionSaveCmd = &cobra.Command{
	Use:   "save",
	Short: "Сохранить текущую сессию",
	RunE: func(cmd *cobra.Command, args []string) error {
		if rootApp == nil {
			return fmt.Errorf("приложение не инициализировано")
		}

		id, err := rootApp.Agent.SaveSession(rootCtx)
		if err != nil {
			return fmt.Errorf("ошибка сохранения сессии: %w", err)
		}
		rootApp.SessionID = id
		fmt.Printf("Сессия сохранена: %s\n", id)
		return nil
	},
}

func init() {
	sessionCmd.AddCommand(sessionListCmd)
	sessionCmd.AddCommand(sessionLoadCmd)
	sessionCmd.AddCommand(sessionSaveCmd)
	rootCmd.AddCommand(sessionCmd)
}
