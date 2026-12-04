#!/usr/bin/env bash
# Post an audit report as a PR comment, or update the one this auditor posted before.
# Usage: comment.sh <report.md> <provider>   (needs GH_TOKEN, PR, GITHUB_REPOSITORY)
set -euo pipefail
report="$1"
marker="<!-- audit:$2 -->"
[ -s "$report" ] || exit 0

existing=$(gh api "repos/$GITHUB_REPOSITORY/issues/$PR/comments" --paginate \
  --jq ".[] | select(.body | startswith(\"$marker\")) | .id" | tail -n 1)

if [ -n "$existing" ]; then
  gh api -X PATCH "repos/$GITHUB_REPOSITORY/issues/comments/$existing" -F body=@"$report" > /dev/null
else
  gh api -X POST "repos/$GITHUB_REPOSITORY/issues/$PR/comments" -F body=@"$report" > /dev/null
fi
