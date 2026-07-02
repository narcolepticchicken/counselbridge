#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
env_file="$project_dir/.env"

if ! command -v pbpaste >/dev/null 2>&1; then
  echo "pbpaste is not available. This helper only works on macOS." >&2
  exit 1
fi

key="$(pbpaste | tr -d '[:space:]')"

if [[ -z "$key" ]]; then
  echo "Clipboard is empty." >&2
  exit 1
fi

if [[ "$key" != sk-* ]]; then
  echo "Clipboard does not look like an OpenAI API key. Expected it to start with sk-." >&2
  exit 1
fi

umask 077
printf 'OPENAI_API_KEY=%s\n' "$key" > "$env_file"
chmod 600 "$env_file"

echo "Wrote OPENAI_API_KEY to $env_file"
echo "The key was normalized onto one line and was not printed."
