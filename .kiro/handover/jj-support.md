# Handover: Jujutsu (jj) support in Kiro Crew

Written 2026-12-25 for the agent picking this up. Fork-only notes, not for an upstream PR.

## What Omar asked for, in his words (2026-10-10)

1. "Please create a personal dev branch for myself that I can keep rebasing on main. I want you to
   update the dev fleet app so that it can use jujutsu vcs jj as its backend and work with jj
   workspaces instead of just git worktrees. Please don't overcomplicate this, I want a quick
   efficient job done properly and cleanly and in a maintainable fashion."
2. "The about page doesn't show the branch properly when I'm using jj, it just says head, jj doesn't
   always work perfectly with git commands."
3. "The workspace name isn't necessarily the folder name, jj lets you set a different name, so that's
   what should be used, not the folder name." He asked for this to be squashed into the one
   "manage jj workspaces" commit.
4. "Work directly in the main repo, not in a worktree. Make this Git tab also use JJ when it's there."
   The Git tab is the chat's right-hand side panel. His screenshot showed it reading `HEAD` as the
   branch with a Commits list under it.

Standing preference: history operations are done with jj, never git rebase or cherry-pick.

## Where the code is

Branch `omar/jj-support` on the fork. It sits on an October 2026 `main`, from before upstream
removed Dev Fleet from core, so it will not rebase cleanly. Treat it as the reference implementation.

| Commit | What |
|---|---|
| `a2435759a4` feat: manage jj workspaces in Dev Fleet | `jj_workspaces.py`, dispatch in `repository.py` / `worktree_ops.py` / `fleet_state.py`, pod CLI lookup, spec section, real-jj tests |
| `bbcba8feb5` fix: About page bookmark name | `git_build_info()` in `src/kiro_crew/env.py` |
| `68c24edab1` feat: jj in the Git tab | status and log routes in `dashboard/file_api/git_panel.py`, `checkout_*` in `jj_workspaces.py`, `_dev_fleet_jj` in `dashboard/handlers/files.py` |

Read the commit messages and these docs on the branch: `docs/system-specs/modules/dev-fleet.md`
(jj section, including how jj facts map to git vocabulary) and `learn-cron-dashboard.md`
("Git panel on a Jujutsu checkout").

## State on 2026-12-25

- **About page fix: still carried** on `omar/dev`, rebased onto current `main`. Nothing to port.
- **Dev Fleet jj workspaces: dropped from `omar/dev`.** Upstream commit `cc7ca7e634` (#54194) deleted
  Dev Fleet from core. The app now lives in
  <https://github.com/KiroCrewCaptain/kirocrew-app-dev-fleet> (see
  `src/kiro_crew/apps/adoption-pins.json`). The port belongs in that repository.
- **Git tab jj: dropped from `omar/dev`.** It imported its jj runner from Dev Fleet. It needs a new
  home in core: the panel code, plus its own trusted `jj` resolver and sandboxed runner. It needs
  nothing else from Dev Fleet. Core never imports an app (see `AGENTS.md`, "No built-in apps").
- Upstream `main` had no jj support when checked.

## Design decisions and behaviour to keep

- The main checkout must be colocated (`jj git init --colocate`). Ancestry, `gh` and base-branch
  resolution stay on git, because jj commits are git commits in the shared store.
- jj is resolved like `gh`, through `KIROCREW_DEVFLEET_BIN_JJ` (absolute path). The trusted-binary
  check refuses anything under `$HOME`. It is read once and cached, so a change needs a gateway restart.
- jj 0.45 makes a secondary workspace a git worktree with a `.git` file unless colocation is turned
  off in config. Handle both.
- "Dirty" means `@` has changes that no bookmark covers. jj has no untracked files.
- A rebase that conflicts is undone with an op restore.
- A fleet row for a jj workspace is named by its jj workspace name; a git worktree by its folder.
- Git tab: in a colocated checkout the branch label is the newest bookmark at or behind `@`, and the
  file list stays git's. A `.jj`-only directory is answered fully by jj. The log skips an
  undescribed `@`. If jj cannot run, the tab behaves exactly as without this feature.
- About page: with a detached HEAD, take the first local branch pointing at the commit (sorted by
  name). No jj binary needed.

## Not verified, and known gaps

- `kirocrew pod up` / provision from a jj workspace was only partly tried: Omar got the pod up after
  installing an AppArmor `userns` profile for that workspace's launcher
  (`kirocrew sandbox install-profile --path <workspace>/.venv/bin/kirocrew`). That is host setup, not
  a jj bug. One profile holds one path.
- The pod token mint must run from a non-sandboxed host shell (or the Dev Fleet UI).
- When jj cannot be resolved, Dev Fleet drops jj rows with only a log line, no banner. Omar hit this.
- The Git tab change was never confirmed in Omar's running dashboard.

## Working rules

- Read `.kiro/steering/omar-dev-workflow.md` on `omar/dev` for branch layout and push rules.
- Push only to the fork. The fork is public: no work email, internal names, hosts or paths.
- Do not open upstream PRs or issues without Omar's explicit approval.
- No AI attribution in commits, PRs or files.
