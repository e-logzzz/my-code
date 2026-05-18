package permissions

import "strings"

func validateReadParams(params map[string]any) []string {
	var problems []string

	filePath, _ := params["file_path"].(string)
	if filePath == "" {
		problems = append(problems, "file_path is required")
	} else if containsPathTraversal(filePath) {
		problems = append(problems, "file_path must not contain '..'")
	}

	return problems
}

func validateWriteParams(params map[string]any) []string {
	var problems []string

	filePath, _ := params["file_path"].(string)
	if filePath == "" {
		problems = append(problems, "file_path is required")
	} else if containsPathTraversal(filePath) {
		problems = append(problems, "file_path must not contain '..'")
	}

	content, _ := params["content"].(string)
	if content == "" {
		problems = append(problems, "content is required")
	}

	return problems
}

func validateEditParams(params map[string]any) []string {
	var problems []string

	filePath, _ := params["file_path"].(string)
	if filePath == "" {
		problems = append(problems, "file_path is required")
	} else if containsPathTraversal(filePath) {
		problems = append(problems, "file_path must not contain '..'")
	}

	return problems
}

func validateBashParams(params map[string]any) []string {
	var problems []string

	command, _ := params["command"].(string)
	if command == "" {
		problems = append(problems, "command is required")
	} else if isDangerousCommand(command) {
		problems = append(problems, "command is potentially dangerous and has been blocked")
	}

	return problems
}

func containsPathTraversal(path string) bool {
	return strings.Contains(path, "..")
}

func isDangerousCommand(cmd string) bool {
	lower := strings.TrimSpace(strings.ToLower(cmd))

	dangerous := []string{
		"rm -rf /",
		"rm -rf /*",
		"dd if=",
		"mkfs.",
		"format",
		":(){ :|:& };:",
		"chmod -r 0",
		"chmod 0",
		"chown -r 0",
		"chown 0",
		"mv /",
		"wget ",
		"curl ",
		"bash -i >&",
		"exec 9<>",
	}

	for _, d := range dangerous {
		if strings.Contains(lower, d) {
			return true
		}
	}

	return false
}
