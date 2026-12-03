# AGENTS.md

Micro Apps: Home Assistant integration (`custom_components/microapps`), JS SDK (`custom_components/microapps/sdk/`) and spec (`docs/spec.md`). Written to be open-sourced: no personal details, house names or IPs anywhere in the repo.

## Rules

- `docs/spec.md` is the contract. Change it in the same PR as any behavior change; breaking changes bump the protocol version.
- The SDK has no dependencies and no build step. It ships as one ES module.
- File serving must stay inside an app's folder; keep the traversal and symlink tests.
- Branch and PR; never push to `main`. One risk label per PR; CI or merge-gate changes are `door-one-way`.

## Commands

- Setup: `uv venv -p 3.13 .venv && . .venv/bin/activate && uv pip install -r requirements-test.txt`
- Check: `scripts/verify.sh` (ruff, pytest, SDK tests with Node 22)
- Hooks: `git config core.hooksPath .githooks`
