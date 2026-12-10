---
sessionId: session-261210-192852-13y6
---

# Requirements

### Overview & Goals
The request was a question about Junie's mode settings, not a code change. It was answered in chat.

### Scope
- In scope: explaining the approval levels (Safe, Auto, Brave) and the work modes (Default, Plan, Goal).
- Out of scope: any change to `src/fearless_playbook/`, `tests/`, `scripts/` or the docs.

### Functional Requirements
- No project files are modified.
- Suggested usage for this repo: Plan mode for larger changes, with Safe or Auto approvals rather than Brave. This keeps the GRID data and `cache/` rules enforceable.

# Delivery Steps

###   Step 1: Confirm no code changes are needed
No project files change, and the explanation of Junie's modes stands as given in chat.

- Leave `src/`, `tests/`, `scripts/` and the docs untouched.
- Do not run `pytest` or `scripts/check_no_data.sh`, since nothing changed.

###   Step 2: Wait for a concrete project task
The next task the user sends will be planned against the Fearless Playbook codebase.

- Follow `RULES.md`, `ARCHITECTURE.md` and `PRD.md` when planning it.
- Use Plan mode with Safe or Auto approvals for any larger change.