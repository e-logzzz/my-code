package cli

import (
	"context"
	"fmt"

	"github.com/spf13/cobra"

	"my-code/internal/app"
	"my-code/internal/config"
)

var (
	cfgFile   string
	rootApp   *app.App
	rootCtx   context.Context
	rootCancel context.CancelFunc
)

var rootCmd = &cobra.Command{
	Use:   "my-code",
	Short: "Локальный AI-ассистент для кода",
	Long: `my-code — локальный AI-ассистент для работы с кодом.
Выполняет команды, генерирует код, рефакторит и отвечает на вопросы.`,
	PersistentPreRunE: func(cmd *cobra.Command, args []string) error {
		if !requiresApp(cmd) {
			return nil
		}

		path := cfgFile
		if path == "" {
			path = config.FindConfig()
		}
		if path == "" {
			return fmt.Errorf("конфиг не найден. Выполните 'my-code config init' для создания")
		}

		cfg, err := config.LoadConfig(path)
		if err != nil {
			return fmt.Errorf("загрузка конфига: %w", err)
		}

		rootCtx, rootCancel = context.WithCancel(context.Background())
		a, err := app.New(rootCtx, cfg)
		if err != nil {
			return fmt.Errorf("создание приложения: %w", err)
		}
		rootApp = a

		return nil
	},
	PersistentPostRunE: func(cmd *cobra.Command, args []string) error {
		if rootApp != nil {
			return rootApp.Close()
		}
		return nil
	},
}

func requiresApp(cmd *cobra.Command) bool {
	for c := cmd; c != nil; c = c.Parent() {
		if c.Name() == "config" || c.Name() == "help" || c.Name() == "completion" {
			return false
		}
	}
	return true
}

func init() {
	rootCmd.PersistentFlags().StringVarP(&cfgFile, "config", "c", "", "путь к файлу конфигурации")
	rootCmd.AddCommand(chatCmd)
	rootCmd.AddCommand(versionCmd)
	rootCmd.AddCommand(configCmd)
}

func Execute() error {
	return rootCmd.Execute()
}

func ExecuteWith(args []string) error {
	rootCmd.SetArgs(args)
	return rootCmd.Execute()
}
