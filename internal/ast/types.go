package ast

type FunctionInfo struct {
	Name       string   `json:"name"`
	LineStart  int      `json:"line_start"`
	LineEnd    int      `json:"line_end"`
	Args       []string `json:"args"`
	Returns    []string `json:"returns"`
	Complexity int      `json:"cyclomatic_complexity"`
	IsAsync    bool     `json:"is_async"`
	Docstring  string   `json:"docstring"`
	Receiever  string   `json:"receiver,omitempty"`
}

type StructInfo struct {
	Name      string      `json:"name"`
	LineStart int         `json:"line_start"`
	LineEnd   int         `json:"line_end"`
	Fields    []FieldInfo `json:"fields"`
	Docstring string      `json:"docstring"`
}

type FieldInfo struct {
	Name string `json:"name"`
	Type string `json:"type"`
	Tag  string `json:"tag,omitempty"`
}

type InterfaceInfo struct {
	Name      string   `json:"name"`
	Methods   []string `json:"methods"`
	LineStart int      `json:"line_start"`
	LineEnd   int      `json:"line_end"`
	Docstring string   `json:"docstring"`
}
