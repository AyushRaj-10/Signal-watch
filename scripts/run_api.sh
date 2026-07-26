#!/bin/bash
# SignalWatch — Start the REST API server
# Usage: ./scripts/run_api.sh
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

echo "=== SignalWatch API Server ==="

# Set JAVA_HOME (not needed for API, but set for consistency)
if [ -d "/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home" ]; then
    export JAVA_HOME="/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home"
fi

# Activate virtual environment if it exists
if [ -d ".venv" ]; then
    source .venv/bin/activate
fi

# Check if pipeline outputs exist
if [ ! -f "outputs/final_dataset.parquet" ]; then
    echo "ERROR: outputs/final_dataset.parquet not found."
    echo "Run './scripts/run_pipeline.sh' first to generate it."
    exit 1
fi

echo "Starting API server on http://localhost:8000"
echo "Swagger docs: http://localhost:8000/docs"
echo "ReDoc:        http://localhost:8000/redoc"
echo ""

uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload
