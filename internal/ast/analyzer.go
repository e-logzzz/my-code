package ast

import (
	"bytes"
	"errors"
	"go/ast"
	"go/parser"
	"go/printer"
	"go/token"
	"os"
	"path/filepath"
	"strings"
)

type FileInfo struct {
	FilePath   string          `json:"file_path"`
	Functions  []FunctionInfo  `json:"functions"`
	Structs    []StructInfo    `json:"structs"`
	Interfaces []InterfaceInfo `json:"interfaces"`
	Imports    []string        `json:"imports"`
	Lines      int             `json:"lines"`
}

func AnalyzeFile(filePath string) (*FileInfo, error) {
	if !strings.HasSuffix(filePath, ".go") {
		return nil, errors.New("not a Go file")
	}

	src, err := os.ReadFile(filePath)
	if err != nil {
		return nil, err
	}

	if len(strings.TrimSpace(string(src))) == 0 {
		return &FileInfo{FilePath: filePath}, nil
	}

	fset := token.NewFileSet()
	file, err := parser.ParseFile(fset, filePath, src, parser.ParseComments)
	if err != nil {
		return nil, err
	}

	info := &FileInfo{
		FilePath: filePath,
		Lines:    countLines(src),
	}

	info.Imports = extractImports(file)

	for _, decl := range file.Decls {
		switch d := decl.(type) {
		case *ast.FuncDecl:
			info.Functions = append(info.Functions, extractFunction(fset, d))
		case *ast.GenDecl:
			for _, spec := range d.Specs {
				ts, ok := spec.(*ast.TypeSpec)
				if !ok {
					continue
				}
				switch st := ts.Type.(type) {
				case *ast.StructType:
					info.Structs = append(info.Structs, extractStruct(fset, ts, st))
				case *ast.InterfaceType:
					info.Interfaces = append(info.Interfaces, extractInterface(fset, ts, st))
				}
			}
		}
	}

	return info, nil
}

func AnalyzeDir(dirPath string) ([]FileInfo, error) {
	entries, err := os.ReadDir(dirPath)
	if err != nil {
		return nil, err
	}

	var results []FileInfo
	for _, entry := range entries {
		if entry.IsDir() || !strings.HasSuffix(entry.Name(), ".go") {
			continue
		}
		path := filepath.Join(dirPath, entry.Name())
		info, err := AnalyzeFile(path)
		if err != nil {
			continue
		}
		results = append(results, *info)
	}

	return results, nil
}

func extractImports(file *ast.File) []string {
	var imports []string
	for _, imp := range file.Imports {
		path := strings.Trim(imp.Path.Value, `"`)
		imports = append(imports, path)
	}
	return imports
}

func extractFunction(fset *token.FileSet, fn *ast.FuncDecl) FunctionInfo {
	info := FunctionInfo{
		Name:       fn.Name.Name,
		LineStart:  fset.Position(fn.Pos()).Line,
		LineEnd:    fset.Position(fn.End()).Line,
		Args:       extractArgs(fn.Type.Params),
		Returns:    extractReturns(fn.Type.Results),
		Complexity: CalculateComplexity(fn),
		IsAsync:    false,
		Docstring:  extractDoc(fn.Doc),
	}
	if fn.Recv != nil && len(fn.Recv.List) > 0 {
		info.Receiever = exprString(fn.Recv.List[0].Type)
	}
	return info
}

func extractArgs(params *ast.FieldList) []string {
	if params == nil {
		return nil
	}
	var args []string
	for _, field := range params.List {
		for _, name := range field.Names {
			args = append(args, name.Name)
		}
	}
	return args
}

func extractReturns(results *ast.FieldList) []string {
	if results == nil {
		return nil
	}
	var rets []string
	for _, field := range results.List {
		rets = append(rets, exprString(field.Type))
	}
	return rets
}

func extractStruct(fset *token.FileSet, ts *ast.TypeSpec, st *ast.StructType) StructInfo {
	si := StructInfo{
		Name:      ts.Name.Name,
		LineStart: fset.Position(ts.Pos()).Line,
		LineEnd:   fset.Position(ts.End()).Line,
		Docstring: extractDoc(ts.Doc),
	}
	if st.Fields != nil {
		for _, field := range st.Fields.List {
			if len(field.Names) == 0 {
				si.Fields = append(si.Fields, FieldInfo{
					Name: exprString(field.Type),
					Type: exprString(field.Type),
					Tag:  extractTag(field.Tag),
				})
			} else {
				for _, name := range field.Names {
					si.Fields = append(si.Fields, FieldInfo{
						Name: name.Name,
						Type: exprString(field.Type),
						Tag:  extractTag(field.Tag),
					})
				}
			}
		}
	}
	return si
}

func extractInterface(fset *token.FileSet, ts *ast.TypeSpec, it *ast.InterfaceType) InterfaceInfo {
	ii := InterfaceInfo{
		Name:      ts.Name.Name,
		LineStart: fset.Position(ts.Pos()).Line,
		LineEnd:   fset.Position(ts.End()).Line,
		Docstring: extractDoc(ts.Doc),
	}
	if it.Methods != nil {
		for _, method := range it.Methods.List {
			for _, name := range method.Names {
				ii.Methods = append(ii.Methods, name.Name)
			}
		}
	}
	return ii
}

func extractDoc(cg *ast.CommentGroup) string {
	if cg == nil {
		return ""
	}
	return strings.TrimSpace(cg.Text())
}

func extractTag(bl *ast.BasicLit) string {
	if bl == nil {
		return ""
	}
	return strings.Trim(bl.Value, "`")
}

func exprString(expr ast.Expr) string {
	var buf bytes.Buffer
	err := printer.Fprint(&buf, token.NewFileSet(), expr)
	if err != nil {
		return "?"
	}
	return buf.String()
}

func countLines(src []byte) int {
	lines := bytes.Count(src, []byte{'\n'})
	if len(src) > 0 && src[len(src)-1] != '\n' {
		lines++
	}
	return lines
}
