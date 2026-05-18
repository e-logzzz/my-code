package python

const (
	// SidecarModule — имя Python модуля sidecar.
	SidecarModule = "my_code_python"

	// SidecarDir — путь к директории с Python модулем.
	SidecarDir = "src/my_code_python"

	// PythonPathEnv — имя переменной окружения для PYTHONPATH.
	PythonPathEnv = "PYTHONPATH"

	// PythonPathValue — значение PYTHONPATH.
	PythonPathValue = "src"

	// PythonCmd — имя исполняемого файла Python.
	PythonCmd = "python3"

	// InitialPingTimeout — таймаут для первоначального ping (в секундах).
	InitialPingTimeout = 10
)
