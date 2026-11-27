#!/bin/sh
set -eu
test "$1" = postgres
shift
exec setpriv --reuid postgres --regid postgres --init-groups -- "$@"
