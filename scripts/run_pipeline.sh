#!/bin/bash
# SignalWatch — Run the full data pipeline
# Usage: ./scripts/run_pipeline.sh [--no-api]
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

echo "=== SignalWatch Pipeline ==="
echo "Project root: $PROJECT_ROOT"

# Set JAVA_HOME for PySpark
if [ -d "/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home" ]; then
    export JAVA_HOME="/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home"
elif [ -d "/opt/homebrew/opt/openjdk/libexec/openjdk.jdk/Contents/Home" ]; then
    export JAVA_HOME="/opt/homebrew/opt/openjdk/libexec/openjdk.jdk/Contents/Home"
fi
export PATH="$JAVA_HOME/bin:$PATH"

# Activate virtual environment if it exists
if [ -d ".venv" ]; then
    source .venv/bin/activate
fi

# Run the pipeline
python -m src.pipeline_runner "$@"

echo ""
echo "=== Pipeline complete ==="
echo "Outputs:"
echo "  outputs/final_dataset.parquet"
echo "  outputs/final_dataset.csv"
echo "  outputs/quarantine.csv"
echo "  outputs/dedup_report.json"
echo "  outputs/charts/"
ls -la outputs/charts/ 2>/dev/null || true
