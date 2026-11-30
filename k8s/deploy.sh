#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
revision="${1:-HEAD}"

# A full SHA identifies the image tag even on a server with no Git checkout.
if [[ "$revision" =~ ^(sha-)?([[:xdigit:]]{40})$ ]]; then
  commit_sha="${BASH_REMATCH[2],,}"
elif command -v git >/dev/null 2>&1 && git -C "$script_dir" rev-parse --git-dir >/dev/null 2>&1; then
  if ! commit_sha="$(git -C "$script_dir" rev-parse --verify "${revision}^{commit}" 2>/dev/null)"; then
    printf 'Não foi possível resolver o commit: %s\n' "$revision" >&2
    exit 1
  fi
else
  printf 'Sem um repositório Git, informe o SHA completo de 40 caracteres da imagem publicada.\n' >&2
  printf 'Uso: %s <sha-completo>\n' "$0" >&2
  exit 1
fi

# Build an isolated Kustomize directory so the tracked files stay unchanged.
temporary_dir="$(mktemp -d)"
trap 'rm -rf -- "$temporary_dir"' EXIT
cp "$script_dir"/*.yaml "$temporary_dir/"
sed -i "s/sha-REPLACE_ME/sha-${commit_sha}/g" "$temporary_dir/kustomization.yaml"

printf 'Implantando imagens publicadas para o commit %s\n' "$commit_sha"
kubectl apply -k "$temporary_dir"
