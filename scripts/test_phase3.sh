#!/bin/bash
set -euo pipefail

echo "=== Phase 3: Unit Tests ==="
for pkg in ast memory mcp skill; do
    echo ""
    echo "--- $pkg ---"
    go test "./internal/$pkg/..." -v -count=1 -short 2>&1 | tail -10
done

echo ""
echo "=== Phase 3: Integration Tests ==="
go test ./internal/app/... -v -count=1 -tags=integration 2>&1 | tail -20

echo ""
echo "=== Phase 3: Go Vet ==="
go vet ./internal/ast/... ./internal/memory/... ./internal/mcp/... ./internal/skill/... ./internal/app/... 2>&1

echo ""
echo "=== Phase 3: Full Stats ==="
echo "Go files: $(find . -name '*.go' -not -path './.*' | wc -l)"
echo "Go lines: $(find . -name '*.go' -not -path './.*' -exec wc -l {} + | tail -1 | awk '{print $1}')"
echo "Test files: $(find . -name '*_test.go' -not -path './.*' | wc -l)"
