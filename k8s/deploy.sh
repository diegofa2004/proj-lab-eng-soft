#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo_dir="$(git -C "$script_dir" rev-parse --show-toplevel)"
revision="${1:-HEAD}"
commit_sha="$(git -C "$repo_dir" rev-parse --verify "${revision}^{commit}")"

# Build an isolated Kustomize directory so the tracked files stay unchanged.
temporary_dir="$(mktemp -d)"
trap 'rm -rf -- "$temporary_dir"' EXIT
cp "$script_dir"/*.yaml "$temporary_dir/"
sed -i "s/sha-REPLACE_ME/sha-${commit_sha}/g" "$temporary_dir/kustomization.yaml"

printf 'Implantando imagens publicadas para o commit %s\n' "$commit_sha"
kubectl apply -k "$temporary_dir"
