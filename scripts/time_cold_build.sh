#!/usr/bin/env bash
set -euo pipefail

docker builder prune -af
time docker build -t bondpx .
time docker run --rm bondpx python -c "import bondpx._core as c; print(c.version())"
