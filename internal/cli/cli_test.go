package cli

import (
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestCommandsRegistration(t *testing.T) {
	assert.NotNil(t, rootCmd)
	assert.True(t, rootCmd.HasSubCommands())
	assert.Equal(t, "my-code", rootCmd.Use)

	expected := []string{"chat", "version", "config"}
	for _, name := range expected {
		cmd, _, err := rootCmd.Find([]string{name})
		require.NoError(t, err, "subcommand %q should exist", name)
		assert.Equal(t, name, cmd.Name())
	}
}

func TestVersionCommand(t *testing.T) {
	rootCmd.SetArgs([]string{"version"})

	err := rootCmd.Execute()
	require.NoError(t, err)
}

func TestConfigHasSubcommands(t *testing.T) {
	cmd, _, err := rootCmd.Find([]string{"config"})
	require.NoError(t, err)
	assert.True(t, cmd.HasSubCommands())

	expected := []string{"init", "show", "path", "validate"}
	for _, name := range expected {
		sub, _, err := cmd.Find([]string{name})
		require.NoError(t, err, "config subcommand %q should exist", name)
		assert.Equal(t, name, sub.Name())
	}
}

func TestRootHasConfigFlag(t *testing.T) {
	flag := rootCmd.PersistentFlags().Lookup("config")
	require.NotNil(t, flag)
	assert.Equal(t, "c", flag.Shorthand)
	assert.Equal(t, "путь к файлу конфигурации", flag.Usage)
}

func TestChatHasFileFlag(t *testing.T) {
	cmd, _, err := rootCmd.Find([]string{"chat"})
	require.NoError(t, err)

	flag := cmd.Flags().Lookup("file")
	require.NotNil(t, flag)
	assert.Equal(t, "f", flag.Shorthand)
}
