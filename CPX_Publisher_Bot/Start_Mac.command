#!/bin/sh
set -eu
cd "$(dirname "$0")"
PUBLISHER_MODE=demo exec python3 publisher.py serve
