package skill

import "strings"

type Def struct {
	Name          string   `yaml:"name"`
	Description   string   `yaml:"description"`
	Prompt        string   `yaml:"prompt"`
	Triggers      []string `yaml:"triggers,omitempty"`
	Tools         []string `yaml:"tools,omitempty"`
	WhenToUse     string   `yaml:"when_to_use,omitempty"`
	ArgumentHint  string   `yaml:"argument_hint,omitempty"`
	Arguments     []string `yaml:"arguments,omitempty"`
	Model         string   `yaml:"model,omitempty"`
	UserInvocable bool     `yaml:"user_invocable"`
	Context       string   `yaml:"context"`
	Source        string   `yaml:"source"`
	FilePath      string   `yaml:"file_path,omitempty"`
}

func (d *Def) Matches(nameOrTrigger string) bool {
	if strings.EqualFold(d.Name, nameOrTrigger) {
		return true
	}
	for _, t := range d.Triggers {
		if strings.EqualFold(t, nameOrTrigger) {
			return true
		}
	}
	return false
}
