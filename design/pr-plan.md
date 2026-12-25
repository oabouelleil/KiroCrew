# Pull request plan

[Back to the summary](README.md)

25 pull requests on top of an open one, plus separate small fixes. Each is useful if the next one never comes. Line counts include tests and translations. They are guesses, because nothing is built yet. Together they come to about 14,000 lines.

- [How they go upstream](#how-they-go-upstream)
- [The base](#the-base-pull-request-52949)
- [Stage 1: show the truth](#stage-1-show-the-truth) · [Stage 2: tell the agents](#stage-2-tell-the-agents) · [Stage 3: separate copies](#stage-3-separate-copies) · [Stage 4: Kiro Crew's own checkout](#stage-4-kiro-crews-own-checkout) · [Stage 5: other machines](#stage-5-other-machines)
- [What the RFC has to settle](#what-the-rfc-has-to-settle)
- [Small fixes](#small-fixes-outside-this-plan)
- [Overlap with other work](#overlap-with-other-work)

## How they go upstream

- **One at a time.** Upstream [doesn't review a fork's pull request](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/ci/ci-and-reviews.md?plain=1#L6585-L6588) that is based on anything but `main`. So the branches are stacked on this fork, and each one opens upstream only after the one below it has merged.
- **Small.** Of the outside pull requests opened since 30 October, 84% of those with 100 to 499 lines were merged, and 26% of those with 5,000 or more.
- **Discussed first.** One issue comes before any code, because [upstream asks for that](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/CONTRIBUTING.md). A maintainer also agrees to [where things go on screen](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/builtin_skills/kirocrew-dev/kirocrew-prepare-pr/references/preflight-checks.md?plain=1#L6) before the Git tab changes.
- **Complete.** Each one carries its tests, its spec change, its help page and all 12 translations.
- **Two places to stop.** After stage 1, no screen says anything false about a jj repository. After stage 2, agents know how to work in one. Everything later waits for the maintainers' answer.

## The base: pull request #52949

[This open pull request](https://github.com/kirodotdev/KiroCrew/pull/52949) shows the jj change in the project chip. It finds jj, checks that it's safe to use, runs it in the sandbox and reads the answer. Every later pull request needs exactly that.

- **Does it work as a base?** Yes, on one Linux computer. On upstream main its tests pass with four small additions, on jj 0.47.1 and 0.48.0. A read in the real sandbox took 0.26 to 0.33 seconds, and the limit is 1.5.
- **The four additions:** a reason when jj gives no answer, more facts about the change, skipping the small wrapper scripts that version managers install, and tests with real second workspaces. They come to 127 lines of code and 211 of tests.
- **If it merges,** the additions go into PR 1. **If its authors stop,** its commits are carried over with their names kept. **If they keep working,** this waits.

## Stage 1: show the truth

No RFC needed, because git users see no change.

### PR 1. Project chip: say why, and warn

- **Today:** when jj can't answer, the chip shows nothing, or git's view, and never says why. After a fetch the bookmark disappears from it.
- **After:** a short reason for each case, a mark for a conflict, and how far you are from `trunk()` when no bookmark is near. It notices when git moved last.
- **Size:** about 450 lines. **Needs:** the base.
- **Risk:** the chip is small. Two marks may be too many on a phone.

### PR 2. Test with the oldest and the newest jj

- **Today:** #52949 installs one jj version in CI. A change in the next monthly release could break the chip unnoticed.
- **After:** the jj tests run on 0.47.1 and on the newest release. A missing jj fails the run.
- **Size:** about 60 lines. **Needs:** the base, and a maintainer's label, because it edits a workflow file.
- **Risk:** one more thing for maintainers to keep up to date.

### PR 3. Recognise a jj repository everywhere

- **Today:** without `.git`, a project isn't offered in the project list, instructions in parent folders are silently ignored, and saved files become dead copies. Inside another git repository, that one is shown instead.
- **After:** one rule for all of them: the nearest `.jj` or `.git`.
- **Size:** about 350 lines. **Needs:** nothing. It could even go first.
- **Risk:** low. It touches many files with one or two lines each.

### PR 4. Git tab: header and changed files

- **Today:** the header says "HEAD", and work that jj has already recorded is called "uncommitted". One conflict in the parent change turned 19 of 22 rows into file names that jj made up for git. Without `.git` the tab never opens.
- **After:** the tab is called "jj" in a jj repository. It shows the change, its description, the nearest bookmark and the changed files, with conflicts first. It says when edits may be missing.
- **Size:** about 900 lines. **Needs:** 1 and 3.
- **Risk:** three open upstream pull requests edit the same files.

### PR 5. Git tab: history and operations

- **Today:** the list of commits starts one change too low, and nothing shows what jj did.
- **After:** history starts at your current change. Below it, closed until you open it, is the list of operations, with a button that asks the agent to undo one.
- **Size:** about 600 lines. **Needs:** 4.
- **Risk:** the list of operations is the weakest piece of this stage. Few people read one. It can be dropped without harm.

### PR 6. Git tab: changes since trunk

- **Today:** "Branch changes" leaves out the change you're working on.
- **After:** everything from `trunk()` to your current change.
- **Size:** about 350 lines. **Needs:** 4.
- **Risk:** `trunk()` can be set wrong in a repository. The panel names the branch it compares with.

### PR 7. Files: the tree and "Changed"

- **Today:** without `.git`, "Changed" says "Working tree clean" when it isn't.
- **After:** the files and their marks come from jj.
- **Size:** about 450 lines. **Needs:** 3 and 4.
- **Risk:** the tree refreshes every 10 seconds, so it has to follow the rule for [timers](technical-design.md#when-kiro-crew-reads).

### PR 8. File diffs and "Compare with"

- **Today:** without `.git`, every line of an open file looks new. With it, a merge is compared with one parent only.
- **After:** a file is compared with the parent change. "Compare with" offers another change or a bookmark.
- **Size:** about 600 lines. **Needs:** 4.
- **Risk:** typing a jj expression into "Compare with" is for experts. Offering only the parent and bookmarks would be enough to start.

### PR 9. Chat labels, waiting hints and commit counts

- **Today:** `jj st` shows as a raw command. A chat stuck in an editor that `jj describe` opened gives no hint. The Spend tab counts jj work as zero commits.
- **After:** readable labels, the same hint as for git, and one count for each finished change.
- **Size:** about 350 lines. **Needs:** nothing.
- **Risk:** low. The labels exist twice in the code, and both must change.

### PR 10. About, doctor and the start warning

- **Today:** About says "HEAD" or nothing. `kirocrew doctor` says "not a git checkout".
- **After:** both name the bookmark and the change.
- **Size:** about 400 lines. **Needs:** the base.
- **Risk:** helps only people who run Kiro Crew from a jj checkout.

## Stage 2: tell the agents

No RFC needed, unless a new push rule is added.

### PR 11. Prompts, tool texts and help

- **Today:** agents are told to use `git worktree`, `git stash` and `git rebase`. Without `.git` these fail. With it, they work behind jj's back.
- **After:** the text names the tool the project uses, and says what never to do in a repository that others share: restore or undo someone else's operation. One new help page: "Using Kiro Crew with jj".
- **Size:** about 400 lines. **Needs:** 3.
- **Risk:** every line in a prompt costs tokens in every chat, for the 97% who don't use jj. So the jj text is added only in a jj repository.

### PR 12. The pull request skill and conductors' checks

- **Today:** the skill stops at "detached HEAD" or "not a git repository". Checks on a worker's folder refuse a jj repository.
- **After:** both work from the change and its bookmark, and give `gh` the repository and branch by name.
- **Size:** about 500 lines. **Needs:** 11.
- **Risk:** the skill's scripts are long and change often upstream.

### PR 13. Push check

- **Today:** Kiro Crew's push check already treats `jj git push` as a push.
- **After:** no new rule and no new default. The details are held for the owner of this fork, with the other safety findings.
- **Size:** about 250 lines. **Needs:** nothing.
- **Risk:** people get annoyed when a command they need is held. New rules, if any, need the RFC and [ship switched off](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/AUTOSDE.yaml#L1346).

## Stage 3: separate copies

**The RFC must be accepted first.** An accepted decision says that an isolated copy [is a git worktree](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/2026-11-13-an-isolated-spawn-run-worker-gets-a-detached-worktree-beside-the-repository.md?plain=1#L8-L9). Only a maintainer can add a new one.

### PR 14. Follow-up card: "Start in a separate copy"

- **Today:** with `.git` it makes a git worktree where jj doesn't work, without your current change, and leaves an extra bookmark. Without `.git` it's refused, and both chats share one folder.
- **After:** a jj workspace that starts from `trunk()`.
- **Size:** about 900 lines, because it brings the shared code that makes and checks a workspace. **Needs:** 3 and the RFC.
- **Why first in this stage:** it's the simplest writer. It never deletes a folder by itself.

### PR 15. Sub-agents with their own copy

- **Today:** without `.git` the run fails. With it, the copy has no jj.
- **After:** one jj workspace per run, starting from your last finished change. The note at the end names the workspace and its changes.
- **Size:** about 600 lines. **Needs:** 14.
- **Risk:** the first one that deletes folders. It follows the [order of checks](technical-design.md#removing-a-workspace), and any doubt keeps the folder.

### PR 16. Bots

- **Today:** without `.git` every Bot works in your own checkout, and nobody is told. With it, a jj command of yours can move the ground under a running Bot.
- **After:** one jj workspace per Bot, and a bookmark only when it publishes.
- **Size:** about 700 lines. **Needs:** 15.
- **Risk:** Bots live long, so their folders hold more that could be lost.

### PR 17. Task runs

- **Today:** without `.git` nothing is saved, undone or reviewed between steps, and the run edits your own files. With it, finished steps can be lost if you rewrite a change while it runs.
- **After:** one change per step. A step is taken back with `jj abandon`, and the run says at the start that a git pre-commit hook won't run, because jj has none.
- **Size:** about 900 lines. **Needs:** 15.
- **Risk:** the most code and the most states. A team that relies on a pre-commit hook loses that check on each step.

### PR 18. Slack code channels

- **Today:** without `.git` every channel shares your checkout. With it, helpers that use jj are missing from the Code tab.
- **After:** one jj workspace per channel, and one diff for each helper.
- **Size:** about 900 lines. **Needs:** 15.
- **Risk:** I found nobody who uses jj with code channels. Build it only if someone asks.

## Stage 4: Kiro Crew's own checkout

For people who run Kiro Crew from its source in a jj repository. Only 22 needs a proposal.

### PR 19. Pods and the build stamp

- **Today:** without `.git`, pods find no checkout, and their check says "current" when the build is old.
- **After:** jj workspaces are found by name. The build stamp stays a git tree ID, read from the git store inside `.jj`.
- **Size:** about 450 lines. **Needs:** 3.
- **Risk:** a change with a conflict gives an ID that looks normal, so conflicts are checked first.

### PR 20. "Make live", and three new names for apps

- **Today:** without `.git`, a checkout is refused. Apps can't ask what kind of repository a folder is.
- **After:** a workspace is accepted when the repository's own list names it. Apps get `repository_kind`, `trusted_jj_bin` and `run_jj_isolated`.
- **Size:** about 700 lines. **Needs:** 19.
- **Risk:** what apps can call has to be kept working for years.

### PR 21. Dev Fleet

- **Today:** without `.git` the page is empty. With it, Rebase rewrites a change behind jj's back.
- **After:** the app lists, makes, updates and removes jj workspaces.
- **Size:** about 900 lines, in [the app's own repository](https://github.com/KiroCrewCaptain/kirocrew-app-dev-fleet). **Needs:** 20 in a release.
- **Risk:** the October prototype for this app lost work in four ways. It's a source of tests, not of code.

### PR 22. `kirocrew update`

- **Today:** with `.git` it does a hard reset, and edits that jj hasn't recorded are gone. Without it, a source checkout is taken for a pip install.
- **After:** it fetches and starts a new change on the remote bookmark. Your work stays as its own change.
- **Size:** about 700 lines. **Needs:** 10. **Ask first:** an RFC about updates is open.
- **Risk:** an update that fails half way must leave a running Kiro Crew.

### PR 23. Contributor checks

- **Today:** without `.git`, the local gate and the checks against `main` stop.
- **After:** they work, and the guide has the jj commands.
- **Size:** about 350 lines. **Needs:** 3.
- **Risk:** helps only contributors who use jj.

## Stage 5: other machines

Ask before building. These have the fewest users, and I couldn't try either of them on a real remote machine.

### PR 24. Remote sessions

- **Today:** without `.git`, the page offers to create a second repository on top of yours. With it, unpushed changes aren't counted before a workspace is deleted.
- **After:** the same view as at home, or a sentence that says why not.
- **Size:** about 700 lines. **Needs:** 4.
- **Risk:** the remote machine needs a jj, and most won't have one.

### PR 25. Cloud crews and images

- **Today:** without `.git`, launching from a checkout is always refused. Agents in the cloud have no jj.
- **After:** the files to pack come from jj, and the images carry one pinned jj.
- **Size:** about 450 lines. **Needs:** 3.
- **Risk:** one more program to keep up to date in every image.

## What the RFC has to settle

1. **May an isolated copy be a jj workspace?** This needs a new decision, written by a maintainer.
2. **Does `isolate: "worktree"` keep its name** when it makes a jj workspace? I'd keep it.
3. **Does jj belong in the core Git tab?** Upstream's rule is that ["everything is an app"](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/TENETS.md?plain=1#L19). My answer: correcting what the tab says is core work, and new jj pages aren't.
4. **May Kiro Crew run a jj from your home folder** for more than the chip? A ruling exists [for `gh`, `glab` and `az` only](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/2026-12-03-pull-request-monitors-run-a-user-owned-gh-glab-or-az-by-default.md?plain=1#L8).
5. **Do jj pushes to a protected branch follow git's rule:** off by default, and held for a person once it's on?
6. **Who finishes #52949** if its authors can't?

It should also name the open proposals that assume git: [the branch switcher](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-git-branch-switcher.md), [the clean-up of agents' temporary files](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-agent-temp-reclaim.md) and [updates](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-update-architecture.md).

## Small fixes, outside this plan

Bugs found on the way that need no jj design. Each is its own pull request, and most help git users too. Links appear here when a branch exists.

| Fix | Helps | Branch |
|---|---|---|
| The hourly clean-up of agents' scratch folders keeps a jj workspace | jj | [`fix/scratch-keeps-jj-workspaces`](https://github.com/oabouelleil/KiroCrew/tree/fix/scratch-keeps-jj-workspaces) |
| Warn about commits on a detached HEAD before a remote session's folder is deleted | git and jj | |
| Installing an app refuses to replace a folder that holds a repository | git and jj | |
| Updating an app refuses when its folder is a jj repository | jj | |
| A task run keeps its copy when finished steps aren't on its branch | git and jj | |
| New work starts from the remote's main branch when `origin/HEAD` is missing | git and jj | |
| A merge conflict shows up in "Changed" and in the Git tab | git and jj | |
| A folder without a repository says so, instead of "clean" | git and jj | |
| `kirocrew doctor`, About and the update check work on a checkout with no branch | git and jj | |
| A Bot, channel or task run says so when it has no copy of its own | git and jj | |
| A temporary jj workspace can't take over the `kirocrew` command | jj | |
| Kiro Crew's own settings files stay out of your changes | git and jj | |
| File lists, `@` mentions and search skip `.jj` | jj | |
| The work ledger's commit check accepts a jj change and refuses an empty commit | git and jj | |
| Dev Fleet's Rebase refuses in a jj workspace | jj | |

## Overlap with other work

- **Someone else's #52949:** see [above](#the-base-pull-request-52949).
- **Open upstream changes to the Git tab:** [#17628](https://github.com/kirodotdev/KiroCrew/pull/17628), [#23102](https://github.com/kirodotdev/KiroCrew/pull/23102), and a fix that is coming for [#54704](https://github.com/kirodotdev/KiroCrew/issues/54704). PR 4 waits for whichever is close to merging.
- **The proposal for setup scripts:** [#57673](https://github.com/kirodotdev/KiroCrew/pull/57673) ties a person's consent to git's folder. Stage 3 needs it to cover jj.
- **The multi-harness work on this fork.** Its branches edit some of the same files: the chat composer, 13 translation files, the sub-agent spec, the dashboard spec and the settings baseline. The two don't change the same behaviour. To keep conflicts small, every branch here starts from upstream `main`, adds its own translation keys and writes its own spec sections.
