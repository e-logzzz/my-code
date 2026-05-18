package cli

import (
	"fmt"
	"os"

	"github.com/spf13/cobra"

	"my-code/internal/ui"
)

var chatCmd = &cobra.Command{
	Use:   "chat",
	Short: "Запустить чат-сессию",
	Long: `Запускает интерактивную чат-сессию с AI-ассистентом в терминале.

Использует Bubble Tea TUI (если доступен) или консольный режим.
Поддерживаемые команды:
  /exit, /quit  — выход
  /reset        — сбросить диалог`,
	RunE: func(cmd *cobra.Command, args []string) error {
		if rootApp == nil {
			return fmt.Errorf("приложение не инициализировано")
		}

		// Если указан --file — читаем запрос из файла
		filePath, _ := cmd.Flags().GetString("file")
		if filePath != "" {
			return executeChatFromFile(filePath)
		}

		// Если передан текст напрямую — используем как однократный запрос
		if len(args) > 0 {
			userInput := args[0]
			fmt.Printf("> %s\n\n", userInput)
			_, err := rootApp.Agent.RunChatStream(rootCtx, userInput, func(token string) {
				fmt.Print(token)
			})
			fmt.Println()
			return err
		}

		// Интерактивный режим через TUI
		t := ui.NewTUI()
		t.SetAgent(rootApp.Agent)
		rootApp.UI = t
		return t.Run(rootCtx)
	},
}

func init() {
	// Добавляем флаг --file/-f для передачи файла с запросом
	chatCmd.Flags().StringP("file", "f", "", "файл с запросом")
}

// executeChatFromFile читает запрос из файла и выполняет его
func executeChatFromFile(filePath string) error {
	data, err := os.ReadFile(filePath)
	if err != nil {
		return fmt.Errorf("ошибка чтения файла %s: %w", filePath, err)
	}

	if rootApp == nil {
		return fmt.Errorf("приложение не инициализировано")
	}

	_, err = rootApp.Agent.RunChatStream(rootCtx, string(data), func(token string) {
		fmt.Print(token)
	})
	fmt.Println()
	return err
}
