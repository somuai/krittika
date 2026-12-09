#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
SKILL_DST="${HOME}/.agents/skills/krittika"
mkdir -p "${SKILL_DST}"
cp "${ROOT}/skills/krittika/SKILL.md" "${SKILL_DST}/SKILL.md"
echo "Installed krittika skill -> ${SKILL_DST}/SKILL.md"

if command -v uv >/dev/null 2>&1; then
  uv tool install --force "git+https://github.com/somuai/krittika-gate.git" || true
elif command -v pip >/dev/null 2>&1; then
  pip install --upgrade "git+https://github.com/somuai/krittika-gate.git" || true
fi

echo "Done! Run 'krittika-gate --help' to verify CLI installation."
