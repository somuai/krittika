#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
for skill_name in krittika krittika-how krittika-why krittika-architect krittika-arena krittika-scout; do
  SKILL_DST="${HOME}/.agents/skills/${skill_name}"
  mkdir -p "${SKILL_DST}"
  cp "${ROOT}/skills/${skill_name}/SKILL.md" "${SKILL_DST}/SKILL.md"
  echo "Installed ${skill_name} skill -> ${SKILL_DST}/SKILL.md"
done

if command -v uv >/dev/null 2>&1; then
  uv tool install --force "git+https://github.com/somuai/krittika-gate.git"
  uv tool install --force "${ROOT}"
elif command -v pip >/dev/null 2>&1; then
  pip install --upgrade "git+https://github.com/somuai/krittika-gate.git"
  pip install --upgrade "${ROOT}"
elif command -v python3 >/dev/null 2>&1; then
  python3 -m pip install --upgrade "git+https://github.com/somuai/krittika-gate.git"
  python3 -m pip install --upgrade "${ROOT}"
else
  echo "Error: neither 'uv' nor 'pip' was found in PATH." >&2
  exit 1
fi

echo "Done! Run 'krittika --help' and 'krittika-gate --help' to verify CLI installation."
