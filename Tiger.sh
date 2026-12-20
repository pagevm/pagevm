#!/bin/sh
set -eu
exec sh "$(dirname "$0")/light/desktop/launch.sh" "$@"
