#!/bin/bash
set -euo pipefail

echo "=== Phase 2: Unit Tests ==="
go test ./internal/tools/... -v -count=1 -short 2>&1 | tail -30
go test ./internal/agent/... -v -count=1 -short 2>&1 | tail -20
go test ./internal/permissions/... -v -count=1 -short 2>&1 | tail -20
go test ./internal/subagent/... -v -count=1 -short 2>&1 | tail -20

echo ""
echo "=== Phase 2: Integration Tests ==="
echo '{"jsonrpc":"2.0","id":1,"method":"ping","params":{}}' | PYTHONPATH=src python3 -m my_code_python > /dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "Python sidecar OK"
    go test ./internal/tools/... -v -count=1 -tags=integration -run Integration 2>&1 | tail -30
    go test ./internal/tools/... -v -count=1 -tags=integration -run TestToolRegistry 2>&1 | tail -20
    go test ./internal/app/... -v -count=1 2>&1 | tail -20
else
    echo "Python sidecar not available, skipping integration tests"
fi

echo ""
echo "=== Phase 2: Go Vet ==="
go vet ./... 2>&1

echo ""
echo "=== Phase 2: Python tests ==="
PYTHONPATH=src python3 -m pytest src/my_code_python/ -v --tb=short 2>&1 | tail -10
