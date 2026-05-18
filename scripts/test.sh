#!/bin/bash
set -euo pipefail

echo "=== Go unit tests ==="
go test ./internal/... -v -count=1 -short 2>&1 | head -100

echo ""
echo "=== Go integration tests ==="
echo '{"jsonrpc":"2.0","id":1,"method":"ping","params":{}}' | PYTHONPATH=src python3 -m my_code_python > /dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "Python sidecar OK, running integration tests..."
    go test ./internal/... -v -count=1 -run Integration 2>&1
else
    echo "Python sidecar not available, skipping integration tests"
fi

echo ""
echo "=== Python tests ==="
PYTHONPATH=src python3 -m pytest src/my_code_python/ -v --tb=short 2>&1 | tail -20

echo ""
echo "=== Go vet ==="
go vet ./... 2>&1
