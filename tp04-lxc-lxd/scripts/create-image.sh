#!/usr/bin/env bash
# Usage : ./create-image.sh [ALIAS]
# Crée ct-template, installe les paquets communs, nettoie, publie l'image.
set -euo pipefail

ALIAS="${1:-bd2c-ubuntu}"
TEMPLATE="ct-template"

if lxc image info "$ALIAS" >/dev/null 2>&1; then
  echo "L'image $ALIAS existe déjà, rien à faire."
  exit 0
fi

lxc info "$TEMPLATE" >/dev/null 2>&1 || lxc launch ubuntu:24.04 "$TEMPLATE"
lxc exec "$TEMPLATE" -- cloud-init status --wait
lxc exec "$TEMPLATE" -- sh -c "apt-get update && apt-get install -y python3 curl git openssh-server"

# Nettoyage : état Cloud-Init, clés d'hôte SSH, machine-id, historiques, caches, journaux
lxc exec "$TEMPLATE" -- sh -c '
  cloud-init clean --logs --seed
  rm -f /etc/ssh/ssh_host_*
  truncate -s 0 /etc/machine-id
  rm -f /var/lib/dbus/machine-id
  rm -rf /root/.ssh /root/.bash_history /home/*/.bash_history /home/*/.ssh
  apt-get clean
  rm -rf /var/lib/apt/lists/*
  find /var/log -type f -exec truncate -s 0 {} \;
'

lxc stop "$TEMPLATE"
lxc publish "$TEMPLATE" --alias "$ALIAS"
lxc image list "$ALIAS"
