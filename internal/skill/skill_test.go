package skill

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestBuiltinSkills(t *testing.T) {
	if len(BuiltinSkills) != 2 {
		t.Fatalf("expected 2 builtin skills, got %d", len(BuiltinSkills))
	}

	names := make(map[string]bool)
	for _, s := range BuiltinSkills {
		names[s.Name] = true

		if s.Prompt == "" {
			t.Errorf("skill %q: prompt is empty", s.Name)
		}
		if s.Context == "" {
			t.Errorf("skill %q: context is empty", s.Name)
		}
		if s.Source != "builtin" {
			t.Errorf("skill %q: source should be builtin, got %q", s.Name, s.Source)
		}
		if len(s.Triggers) == 0 {
			t.Errorf("skill %q: triggers is empty", s.Name)
		}
	}

	if !names["commit"] {
		t.Error("missing builtin skill: commit")
	}
	if !names["review"] {
		t.Error("missing builtin skill: review")
	}
}

func TestParseSkillFile(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "test-skill.md")
	content := `---
name: test-skill
description: A test skill
triggers: ["trigger1", "trigger2"]
tools: ["bash", "read"]
context: inline
source: user
---
This is the prompt content.
With multiple lines.
`
	if err := os.WriteFile(path, []byte(content), 0644); err != nil {
		t.Fatal(err)
	}

	def, err := ParseSkillFile(path)
	if err != nil {
		t.Fatalf("ParseSkillFile failed: %v", err)
	}

	if def.Name != "test-skill" {
		t.Errorf("expected name 'test-skill', got %q", def.Name)
	}
	if def.Description != "A test skill" {
		t.Errorf("expected description 'A test skill', got %q", def.Description)
	}
	if len(def.Triggers) != 2 {
		t.Errorf("expected 2 triggers, got %d", len(def.Triggers))
	}
	if len(def.Tools) != 2 {
		t.Errorf("expected 2 tools, got %d", len(def.Tools))
	}
	if def.Context != "inline" {
		t.Errorf("expected context 'inline', got %q", def.Context)
	}
	if def.Source != "user" {
		t.Errorf("expected source 'user', got %q", def.Source)
	}
	if !strings.Contains(def.Prompt, "This is the prompt content") {
		t.Errorf("unexpected prompt content: %q", def.Prompt)
	}
	if def.FilePath != path {
		t.Errorf("expected file path %q, got %q", path, def.FilePath)
	}
}

func TestLoaderListAll(t *testing.T) {
	projectRoot := t.TempDir()
	loader := NewLoader(projectRoot)

	skills, err := loader.ListAll()
	if err != nil {
		t.Fatalf("ListAll failed: %v", err)
	}

	if len(skills) < 2 {
		t.Fatalf("expected at least 2 skills from builtin only, got %d", len(skills))
	}

	byName := make(map[string]Def)
	for _, s := range skills {
		byName[s.Name] = s
	}

	if _, ok := byName["commit"]; !ok {
		t.Error("missing skill: commit")
	}
	if _, ok := byName["review"]; !ok {
		t.Error("missing skill: review")
	}
}

func TestLoaderOverrides(t *testing.T) {
	projectRoot := t.TempDir()

	projectSkillsDir := filepath.Join(projectRoot, ".my-code", "skills")
	if err := os.MkdirAll(projectSkillsDir, 0755); err != nil {
		t.Fatal(err)
	}

	overrideContent := `---
name: commit
description: Overridden commit skill
tools: ["bash"]
context: fork
source: project
---
Overridden prompt.
`
	overridePath := filepath.Join(projectSkillsDir, "commit.md")
	if err := os.WriteFile(overridePath, []byte(overrideContent), 0644); err != nil {
		t.Fatal(err)
	}

	loader := NewLoader(projectRoot)
	skills, err := loader.ListAll()
	if err != nil {
		t.Fatalf("ListAll failed: %v", err)
	}

	byName := make(map[string]Def)
	for _, s := range skills {
		byName[s.Name] = s
	}

	commitSkill, ok := byName["commit"]
	if !ok {
		t.Fatal("missing skill: commit")
	}

	if commitSkill.Source != "project" {
		t.Errorf("expected source 'project', got %q", commitSkill.Source)
	}
	if commitSkill.Context != "fork" {
		t.Errorf("expected context 'fork', got %q", commitSkill.Context)
	}
}

func TestMatchName(t *testing.T) {
	def := &Def{Name: "commit", Triggers: []string{"git commit", "make commit"}}

	if !def.Matches("commit") {
		t.Error("should match by name 'commit'")
	}
	if !def.Matches("COMMIT") {
		t.Error("should match by name case-insensitively")
	}
}

func TestMatchTrigger(t *testing.T) {
	def := &Def{Name: "commit", Triggers: []string{"git commit", "make commit"}}

	if !def.Matches("git commit") {
		t.Error("should match trigger 'git commit'")
	}
	if !def.Matches("make commit") {
		t.Error("should match trigger 'make commit'")
	}
	if !def.Matches("Git Commit") {
		t.Error("should match trigger case-insensitively")
	}
	if def.Matches("unknown") {
		t.Error("should not match unknown trigger")
	}
}

func TestSkillLoaderNoDir(t *testing.T) {
	projectRoot := t.TempDir()
	loader := NewLoader(projectRoot)

	skills, err := loader.ListAll()
	if err != nil {
		t.Fatalf("ListAll failed: %v", err)
	}

	if len(skills) != 2 {
		t.Fatalf("expected exactly 2 builtin skills when no user/project dirs, got %d", len(skills))
	}
}

func TestParseSkillFileInvalid(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "invalid.md")

	if err := os.WriteFile(path, []byte("no frontmatter"), 0644); err != nil {
		t.Fatal(err)
	}

	_, err := ParseSkillFile(path)
	if err == nil {
		t.Error("expected error for file without frontmatter")
	}
}

func TestParseSkillFileMissingClose(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "missing-close.md")

	content := "---\nname: test\nno closing delimiter here\n"
	if err := os.WriteFile(path, []byte(content), 0644); err != nil {
		t.Fatal(err)
	}

	_, err := ParseSkillFile(path)
	if err == nil {
		t.Error("expected error for missing closing delimiter")
	}
}

func TestLoadFromDirNonExistent(t *testing.T) {
	loader := NewLoader(t.TempDir())

	_, err := loader.LoadFromDir("/nonexistent/path")
	if err == nil {
		t.Error("expected error for non-existent directory")
	}
}
