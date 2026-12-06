#!/bin/bash
# Reference solution for task: click-choice-descriptions-completion
# Applies solution/solution.patch (source + docs only; no test files) to the base commit.
set -euo pipefail
cd "/testbed"
PATCH=/solution/solution.patch
git apply --check --whitespace=nowarn "$PATCH"
git apply --whitespace=nowarn "$PATCH"
echo "[solve.sh] applied $(git diff --stat | tail -n 1)"
