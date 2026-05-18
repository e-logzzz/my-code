package cli

import (
	"fmt"

	"github.com/spf13/cobra"
)

var (
	Version = "dev"
	Commit  = "none"
	Date    = "unknown"
)

var versionCmd = &cobra.Command{
	Use:   "version",
	Short: "Показать версию",
	Long:  "Показывает версию приложения, commit и дату сборки.",
	RunE: func(cmd *cobra.Command, args []string) error {
		fmt.Printf("my-code %s (commit: %s, built: %s)\n", Version, Commit, Date)
		return nil
	},
}
