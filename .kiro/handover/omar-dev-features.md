# Handover: everything else Omar carries on `omar/dev`

Written 2026-12-25. Companion to `jj-support.md`. Fork-only notes.

The intent below comes from the commit messages; the original chat requests for the harness and
usage-limit features were not found. `git log main..omar/dev` has the full reasoning per commit.

## Features

- **Switch an existing chat onto another harness.** `POST /api/chat/slots/{slot}/backend` through
  `switch_slot_harness()`, a Harness row in the composer's model picker, and the
  `session_set_backend` MCP tool. Behind the `session_harness` preview. Refused for running turns,
  attached sub-agents, and sessions whose harness a channel, cron, workflow or Bot decides.
- **Usage limits.** Hold automation wakes while a chat waits for its limit reset (plus the margin);
  read reset times from Claude's rate-limit data and Codex's "try again at"; offer "Switch to
  <harness> and continue" on the error card; `POST /api/chat/slots/{slot}/limit-switch`; automatic
  move only when `usage_limit` is named in `agent.acp_failover.triggers`, at most once per message.
- **About page** shows the bookmark name on jj-colocated checkouts (see `jj-support.md`).

## Updating this branch (Omar says "update")

1. `jj git fetch`, then check each local commit against upstream; drop or cut down what upstream now
   ships, and port what patched code upstream moved.
2. `jj rebase -b omar/dev -d main@origin --ignore-immutable` (Omar approved the flag).
3. Resolve conflicts in the commit that owns them. Do not trust a clean textual merge: one silently
   dropped a constant and upstream lines. Compare `git diff main..tip` per touched file for deleted
   upstream lines.
4. Locale JSON: take upstream's file and re-add only our keys.
5. `cd website && npm run build`; run the backend tests for touched files plus contract tests with
   `-n 3`. Never the full suite. Check there is about 3 GB free first.
6. Restart the gateway (`kirocrew restart`), and report what was kept, dropped and why.
7. Push only when Omar asks.

## Open items on 2026-12-25

- One sentence about failover triggers from the usage-limit switch commit is missing from
  `docs/system-specs/modules/subagent.md`.
- The full backend suite and mypy were not run after the last rebase.
- Commit authors on this branch use the GitHub noreply address, but the committer field is a personal
  address because `jj config get user.email` differs from what `omar-dev-workflow.md` says.
