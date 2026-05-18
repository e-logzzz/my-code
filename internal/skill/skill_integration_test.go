package skill

import (
	"testing"

	"github.com/stretchr/testify/assert"
)

func TestSkillLoaderNoUserDirs(t *testing.T) {
	loader := NewLoader(t.TempDir())
	skills, err := loader.ListAll()
	assert.NoError(t, err)
	assert.GreaterOrEqual(t, len(skills), 2)
}

func TestBuiltinSkillNames(t *testing.T) {
	names := []string{}
	for _, s := range BuiltinSkills {
		names = append(names, s.Name)
	}
	assert.Contains(t, names, "commit")
	assert.Contains(t, names, "review")
}

func TestSkillMatching(t *testing.T) {
	for _, s := range BuiltinSkills {
		assert.True(t, s.Matches(s.Name), "должен матчиться по имени")
		for _, trigger := range s.Triggers {
			assert.True(t, s.Matches(trigger), "должен матчиться по триггеру")
		}
		assert.False(t, s.Matches("nonexistent"), "не должен матчиться")
	}
}
