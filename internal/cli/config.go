package cli

import (
	"fmt"
	"os"
	"path/filepath"

	"github.com/spf13/cobra"

	"my-code/internal/config"
)

var configCmd = &cobra.Command{
	Use:   "config",
	Short: "Управление конфигурацией",
	Long:  "Управление конфигурацией: создание, просмотр, проверка.",
}

var configInitCmd = &cobra.Command{
	Use:   "init",
	Short: "Создать config.yaml по умолчанию",
	Long:  "Создаёт файл конфигурации с настройками по умолчанию.",
	RunE: func(cmd *cobra.Command, args []string) error {
		path := cfgFile
		if path == "" {
			home, err := os.UserHomeDir()
			if err != nil {
				return err
			}
			path = filepath.Join(home, ".config", "my-code", "config.yaml")
		}

		if err := config.CreateDefaultConfig(path); err != nil {
			return fmt.Errorf("создание конфига: %w", err)
		}

		fmt.Printf("Конфиг создан: %s\n", path)
		return nil
	},
}

var configShowCmd = &cobra.Command{
	Use:   "show",
	Short: "Показать текущий конфиг",
	Long:  "Выводит содержимое текущего файла конфигурации.",
	RunE: func(cmd *cobra.Command, args []string) error {
		path := config.FindConfig()
		if path == "" {
			return fmt.Errorf("конфиг не найден")
		}

		data, err := os.ReadFile(path)
		if err != nil {
			return fmt.Errorf("чтение конфига: %w", err)
		}

		fmt.Print(string(data))
		return nil
	},
}

var configPathCmd = &cobra.Command{
	Use:   "path",
	Short: "Показать путь к конфигу",
	Long:  "Показывает путь к текущему файлу конфигурации.",
	RunE: func(cmd *cobra.Command, args []string) error {
		path := config.FindConfig()
		if path == "" {
			return fmt.Errorf("конфиг не найден")
		}

		fmt.Println(path)
		return nil
	},
}

var configValidateCmd = &cobra.Command{
	Use:   "validate",
	Short: "Проверить конфиг",
	Long:  "Валидирует текущий файл конфигурации.",
	RunE: func(cmd *cobra.Command, args []string) error {
		path := config.FindConfig()
		if path == "" {
			return fmt.Errorf("конфиг не найден")
		}

		if err := config.ValidateConfig(path); err != nil {
			return fmt.Errorf("конфиг некорректен: %w", err)
		}

		fmt.Println("Конфиг корректен")
		return nil
	},
}

func init() {
	configCmd.AddCommand(configInitCmd)
	configCmd.AddCommand(configShowCmd)
	configCmd.AddCommand(configPathCmd)
	configCmd.AddCommand(configValidateCmd)
}
