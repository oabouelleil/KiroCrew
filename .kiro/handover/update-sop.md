# SOP: updating Omar's KiroCrew checkout

Trigger: Omar says "update" (kirocrew). Checkout: your clone of the fork (on Omar's own machine the live gateway runs from its checkout,
`.venv/bin/kirocrew gateway`). Update this file whenever an update teaches something new (see "Gotchas").

Tools: `JJ=jj`. Use jj for every history operation, never git
rebase/cherry-pick/stash. Do not push anything unless Omar asks. Never add AI attribution to commits.

## Layout (from `.kiro/steering/omar-dev-workflow.md` on the dev branch)
- `main@origin` = upstream (kirodotdev/KiroCrew, fetch only). `fork` = oabouelleil/KiroCrew (only push target).
- Local work = the commits in `main@origin..omar/dev`. `omar/dev` is a jj merge of `main@origin` + each live
  branch + `omar/dev-local`. Working copy `@` sits on top of `omar/dev` and carries only the untracked
  `.claude/settings.local.json` (keep it; it is not part of any commit).
- Fix a conflict in the commit that owns it; fixes that only exist because branches meet go in the `omar/dev` merge.

## Steps
1. **State**: `$JJ st`, `$JJ log -r 'main@origin..omar/dev'`. If `omar/dev` is conflicted (local vs `@fork`), pick
   the newer side with `$JJ bookmark set omar/dev -r <id> --allow-backwards` and `$JJ abandon` the stale copies
   (`(::old) ~ ::new ~ ::main@origin`). Check `kirocrew --version` and `ps aux | grep "kirocrew gateway"`.
2. **Fetch**: `$JJ git fetch` (plain; `--all-remotes` takes over 2 minutes because of the many `autobuild/*` and
   `backup/*` bookmarks. Run it in the background if needed). `main` moves several PRs an hour, so
   fetch again right before the final rebase.
3. **Triage each local commit against upstream before rebasing**: `git log origin/main --since=<commit date> --grep`
   and `git grep -n <symbol> origin/main -- src`. If upstream shipped it: abandon the commit or cut it down to
   what is still missing. If upstream moved the code it patched (a file split, a deleted app, a moved table):
   port the change to the new home; do not re-create the old file.
4. **Rebase**: `$JJ rebase -b omar/dev -d main@origin --ignore-immutable` (approved for rebase/squash).
   Then `$JJ log -r 'conflicts()'`.
5. **Resolve** (conflicts in `jj` show up as 2-4 sided diff blocks):
   - `$JJ new <conflicted commit>`, edit, `$JJ squash --ignore-immutable`; repeat for the next root conflict.
   - Never trust a clean textual merge: a tool that auto-merges (git merge-file) silently dropped a constant and
     reverted upstream lines. Always run the tests below and compare `git diff origin/main <tip> -- <file>`
     for every file a local commit touches; a hunk in the diff that deletes an upstream line is a regression.
   - Locale JSON (`website/src/i18n/locales/*.json`): take the upstream file, re-add only our keys by parsing JSON
     (dump with `indent=2, ensure_ascii=False`; upstream files round-trip byte for byte).
   - Docs have the same-commit rule; keep the doc lines of the commit being ported.
6. **Verify**: `uv pip install --python .venv/bin/python -e .` and `cd website && npm ci` only when `pyproject.toml`
   or `website/package*.json` changed; then `cd website && npm run build` (output to `src/kiro_crew/static/dist`).
   Backend: run the tests for every file the local commits touch plus the contract tests, with `-n 3`:
   `.venv/bin/python -m pytest -q -p no:cacheprovider -n 3 test/metrics test/test_usage_limit_*.py
   test/test_acp_backend_failover*.py test/test_spawn_backend.py test/test_mcp_tool_titles.py
   test/test_mcp_dashboard_registration.py test/test_env.py test/test_session_control_set_backend.py
   test/test_slot_harness_switch.py test/test_chat_handlers_composition_contract.py
   test/test_validation_parts_facade.py test/test_agent_refactor_contracts.py test/test_json_object_body_guard.py`
   (about 80 s). Check `free -g` first (needs about 3 GB free). Do not run the full suite.
7. **Restart** (the gateway hosts this chat): use the `gateway-restart` skill. The agent shell refuses
   `kirocrew restart` directly. If it cannot be done, give Omar: `kirocrew restart`.
8. **Report**: what was kept, dropped (and why), what changed in conflict, test results, the restart command.

## Gotchas learned
- 2026-12-23 first run. Dev Fleet source was removed from core upstream (apps moved to their own repos): the two
  jj commits that patched it ("manage jj workspaces in Dev Fleet", "use jj for the Git tab") were dropped.
  The jj Git tab needs a new home in core if Omar still wants it (it needs no Dev Fleet, only a trusted `jj` runner).
- `website/src/test/ApiClient.refactor.surface.test.ts` no longer holds the API key order list; commit
  "list chatSlotBackend in the api key order" was dropped as moot.
- Upstream now ships run-time `agent.acp_failover` triggers (`usage_limit`, `auth`) for sub-agent runs. Our chat
  usage-limit switch only moves a chat when `usage_limit` is NAMED in `triggers` (the default now includes it).
- Upstream already recognises Codex's "hit your usage limit"; ours still adds the "try again at" reset parser.
- MCP dashboard tool text lives in `mcp_dashboard_tool_list.py` (use `**listed("name")` in
  `mcp_dashboard_session_tools.py`); `_list_tools` tests also patch `remote_dispatch`.
- `git worktree add`/`jj workspace add` fail in the agent sandbox (`.git/config` read only), so do conflict
  work in the main checkout. `.git/info/exclude` is read only too, so `.claude/` cannot be ignored.
- A background shell job returns a task notification when the shell exits, not when its work ends; read the log.
- A stale snapshot is fine: `jj` snapshots the working copy on every command.
- 2026-12-25: `omar/dev` and `omar/jj-support` carry `.kiro/handover/*.md` (context for another agent, which
  works on jj support). `omar/dev` has that commit on top of the merge; keep it when rebasing. Check the fork
  for the other agent's pushes before rewriting or pushing either branch.
- `jj config get user.email` is a personal address, not the noreply one the workflow doc requires. Raise it with Omar.
