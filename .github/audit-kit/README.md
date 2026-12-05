# audit-kit (copy)

A copy of the private BrysonGreer95/audit-kit. A public repo can't use a private action,
so it carries its own. The audit always runs main's copy, never the copy in the pull
request it judges. To update it, copy `audit.mjs`, `comment.sh`, `instructions.md` from
audit-kit into this folder in a normal PR. Its tests live in audit-kit.
