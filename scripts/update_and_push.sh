#!/usr/bin/env bash
set -euo pipefail

cd /home/ubuntu/x-reply-roulette

# Always sync remote PR merges/commits first so git push never gets rejected
git pull --rebase --autostash origin main || true

# Load cloudflare_key from ~/.bashrc if not already in env (for bare crontab runs)
if [ -z "${cloudflare_key:-}" ] && [ -f "$HOME/.bashrc" ]; then
    cf_line="$(grep -E '^(export )?cloudflare_key=' "$HOME/.bashrc" | head -n 1 || true)"
    if [ -n "$cf_line" ]; then
        eval "$cf_line"
        export cloudflare_key
    fi
fi

/usr/bin/python3 scripts/fetch_and_enrich.py

if ! git diff --quiet public/data/feed.json public/data/new_members.json; then
    git add public/data/feed.json public/data/new_members.json
    git commit -m "chore: update feed $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    git push origin main || (git pull --rebase --autostash origin main && git push origin main)
fi
