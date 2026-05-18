package skill

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"gopkg.in/yaml.v3"
)

type Loader struct {
	userDir    string
	projectDir string
}

func NewLoader(projectRoot string) *Loader {
	home, _ := os.UserHomeDir()
	userDir := filepath.Join(home, ".my-code", "skills")
	projectDir := filepath.Join(projectRoot, ".my-code", "skills")
	return &Loader{
		userDir:    userDir,
		projectDir: projectDir,
	}
}

func (l *Loader) ListAll() ([]Def, error) {
	byName := make(map[string]Def)

	for _, s := range BuiltinSkills {
		cp := s
		byName[cp.Name] = cp
	}

	if userSkills, err := l.LoadFromDir(l.userDir); err == nil {
		for _, s := range userSkills {
			cp := s
			cp.Source = "user"
			byName[cp.Name] = cp
		}
	}

	if projectSkills, err := l.LoadFromDir(l.projectDir); err == nil {
		for _, s := range projectSkills {
			cp := s
			cp.Source = "project"
			byName[cp.Name] = cp
		}
	}

	result := make([]Def, 0, len(byName))
	for _, s := range byName {
		result = append(result, s)
	}
	return result, nil
}

func (l *Loader) LoadFromDir(dir string) ([]Def, error) {
	entries, err := os.ReadDir(dir)
	if err != nil {
		return nil, fmt.Errorf("skill: read dir %s: %w", dir, err)
	}

	var skills []Def
	for _, entry := range entries {
		if entry.IsDir() || !strings.HasSuffix(entry.Name(), ".md") {
			continue
		}
		path := filepath.Join(dir, entry.Name())
		def, err := ParseSkillFile(path)
		if err != nil {
			return nil, fmt.Errorf("skill: parse %s: %w", path, err)
		}
		skills = append(skills, *def)
	}
	return skills, nil
}

func ParseSkillFile(filePath string) (*Def, error) {
	data, err := os.ReadFile(filePath)
	if err != nil {
		return nil, fmt.Errorf("skill: read file %s: %w", filePath, err)
	}

	content := string(data)
	if !strings.HasPrefix(content, "---\n") {
		return nil, fmt.Errorf("skill: missing frontmatter delimiter in %s", filePath)
	}

	rest := content[4:]
	endIdx := strings.Index(rest, "\n---\n")
	if endIdx < 0 {
		return nil, fmt.Errorf("skill: missing closing frontmatter delimiter in %s", filePath)
	}

	yamlPart := rest[:endIdx]
	promptPart := rest[endIdx+5:]

	var def Def
	if err := yaml.Unmarshal([]byte(yamlPart), &def); err != nil {
		return nil, fmt.Errorf("skill: unmarshal frontmatter in %s: %w", filePath, err)
	}

	def.Prompt = strings.TrimSpace(promptPart)
	def.FilePath = filePath

	return &def, nil
}
