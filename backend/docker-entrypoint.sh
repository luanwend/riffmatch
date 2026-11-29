#!/bin/sh
set -eu

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  flask --app app db upgrade
fi

exec "$@"
