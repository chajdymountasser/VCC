#!/usr/bin/env bash
# Usage : ./create-container.sh NOM [IMAGE]
set -euo pipefail

NAME="${1:?Usage: $0 NOM [IMAGE]}"
IMAGE="${2:-ubuntu:24.04}"

if lxc info "$NAME" >/dev/null 2>&1; then
  echo "L'instance $NAME existe déjà, rien à faire."
  exit 0
fi

lxc launch "$IMAGE" "$NAME"
lxc list "$NAME"
