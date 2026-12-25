# Pull request plan

[Back to the summary](README.md)

The work has 25 numbered parts on top of an open pull request. Eight of them are split from the start, so that's 35 pull requests. In front of them goes a list of separate small fixes. Each one is useful if the next never comes. The sizes are [guesses with a stated basis](#how-big-and-what-depends-on-what).

- [How they go upstream](#how-they-go-upstream)
- [Before PR 1: one list](#before-pr-1-one-list)
- [How big, and what depends on what](#how-big-and-what-depends-on-what)
- [The base](#the-base-pull-request-52949) · [October's commits](#octobers-commits)
- [Stage 1: show the truth](#stage-1-show-the-truth) · [Stage 2: tell the agents](#stage-2-tell-the-agents) · [Stage 3: separate copies](#stage-3-separate-copies) · [Stage 4: Kiro Crew's own checkout](#stage-4-kiro-crews-own-checkout) · [Stage 5: other machines](#stage-5-other-machines) · [Last: the terminal](#last-the-terminal)
- [What the issue asks](#what-the-issue-asks) · [What the RFC has to settle](#what-the-rfc-has-to-settle)
- [Overlap with other work](#overlap-with-other-work)

## How they go upstream

**The order**

1. **The list [before PR 1](#before-pr-1-one-list):** the small fixes, PR 3 and PR 9. PR 3 and 9 don't start jj, so they can go before [#52949](#the-base-pull-request-52949).
2. **One issue about jj support.** It opens after the first four fixes, and before any code for it. [Three questions](#what-the-issue-asks) in it decide whether stage 1 can go ahead.
3. **The proposal (RFC) for everything that writes.** On this page, to write means that jj records something: a change, a bookmark, a workspace or an operation. The RFC is a pull request with only text. It opens early, so that the answer can be there when stage 2 ends. RFCs from forks are slow: the ones that merged took 2 to 34 days, and most are still open. **Before it opens, one test has to pass:** in the strict sandbox, jj makes a commit, and makes and removes a workspace. Nobody has tried that yet, and if it fails, [everything that writes](technical-design.md#not-proven-yet) needs another way to run jj.
4. **The pull requests that don't write.** They don't wait for the RFC, but they wait for #52949 and for the issue's answers.
5. **The ones that write,** once the RFC is accepted.

**The rules**

- **After the list, one at a time,** in the order of their numbers. A part that waits for something else is skipped, and the next one moves onto `main`. Upstream [doesn't review a fork's pull request](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/ci/ci-and-reviews.md?plain=1#L6585-L6588) that is based on anything but `main`. So the branches are stacked on the fork, and each one opens upstream only after the one below it has merged.
- **As small as they can be while still complete.** Of the pull requests from forks that were closed since 30 October, upstream merged 84% of those with 100 to 499 lines, 68% of those with 1,000 to 1,999, and 26% of those with 5,000 or more ([how that was counted](#merge-rates)). Every one that could pass 1,000 lines has a line below that says how to split it further.
- **Complete.** Each one carries:
  - its tests, its spec change, its help page and all 12 translations. A new view also joins the test that every view masks secrets.
  - **a check of every flow and every changed screen in a real browser,** against an isolated instance of Kiro Crew: in light, in dark and in a narrow window, with a screenshot of each.
  - **the text of its issue and of its pull request,** ready to post, from upstream's templates. Both have real evidence: the same command on a real machine, [before and after](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/CONTRIBUTING.md?plain=1#L273-L280), with what it printed.
- **Each names an issue.** PR 1 to 12, 22 and 25 are part of the issue about jj. PR 13 to 21, 23 and 24 are part of a second one, which opens with the RFC. A line `Part of #N` [keeps an issue open](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/CONTRIBUTING.md?plain=1#L266-L269) for the next one.
- **Tested here first.** Upstream's CI [starts for its own `main` and for pull requests into it](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/.github/workflows/ci.yml#L11-L14), so a branch on the fork gets no CI run. Before a branch counts as ready, it passes [upstream's gate for a commit](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/AGENTS.md?plain=1#L389-L404) on one Linux computer: format, lint, types, `local-gate.py` with the tests for the changed files, and for the website a build and its tests. That happens on top of all the branches below it. macOS and Windows are first tried by upstream's CI.
- **Nobody signs off their own work.** Someone who didn't write a branch reviews it before it goes up.
- **Answered quickly.** When an author has been quiet for a few days, a maintainer often [carries the work on](https://github.com/kirodotdev/KiroCrew/pull/31662#issuecomment-6798769041). Quiet drafts are [closed after 14 days](https://github.com/kirodotdev/KiroCrew/pull/17094#issuecomment-6452414461).
- **All of it is built and tested on the owner's forks,** with one branch for each pull request. After stage 2 there's a pause in what is sent upstream, and the maintainers decide about the rest. What would speak for it: someone other than this fork's owner and the author of #52949 uses what is there, or asks for more. If they turn it down, PR 13 to 25, between 6,100 and 23,200 lines, stay on the forks. Then their owner has to fit them to every new version of Kiro Crew.

**Who has to agree**

| What it takes | Which |
|---|---|
| An issue and a normal review | The small fixes, and everything that doesn't write: PR 1 to 12, 13a, 18, 21a, 22 and 25 |
| A maintainer agrees to [where it goes on screen](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/builtin_skills/kirocrew-dev/kirocrew-prepare-pr/references/preflight-checks.md?plain=1#L6) | PR 1 and 4 to 8 |
| A maintainer's [label for workflow files](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/.github/workflows/fork-workflow-guard.yml#L222), again after each push | PR 2 |
| An [accepted RFC](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/CONTRIBUTING.md?plain=1#L302-L322) | PR 13b to 17, 19, 20 and 21b |
| A new decision, [written by a maintainer](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/README.md?plain=1#L30-L32) | Stage 3. Today's decision says that an isolated copy [is a git worktree](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/2026-11-13-an-isolated-spawn-run-worker-gets-a-detached-worktree-beside-the-repository.md?plain=1#L8-L9) |
| The maintainers of [Dev Fleet](https://github.com/KiroCrewCaptain/kirocrew-app-dev-fleet), which is an app of its own | All of PR 20 |
| Someone who uses jj there, and asks for it | PR 17, 23 and 24 |

**What each one waits for, from PR 13 on,** besides the pull requests that it needs:

| Which | Waits for | If the answer is no |
|---|---|---|
| All of them | The maintainers want more, after stage 2 | All of it stays on the forks |
| 13a, 21a, 22 and 25 | Nothing else | |
| 18 | The answer about [looks](#what-the-issue-asks), because the build stamp needs one | It waits for the RFC too |
| 13b to 16 | The RFC, and the new decision | In a jj repository, Kiro Crew refuses a separate copy and says why |
| 17 | The same, and someone who asks for it | Nothing gets worse than today |
| 19 and 20 | The RFC's answer about two functions for apps | "Make live" goes up without them. Dev Fleet keeps its small fix |
| 21b | The RFC's answer about the update | The small fix stays: the update names jj's commands |
| 23 and 24 | Someone who asks for it, and for 24 the answer about looks | The small fixes stay |

None of them adds an approval card, because only [the upstream owner adds those](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/2026-12-22-only-the-owner-adds-an-approval-card.md?plain=1#L8). None of them edits the sandbox's own files, which are [closed to forks](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/ci/ci-and-reviews.md?plain=1#L5829-L5831).

## Before PR 1: one list

The small fixes are bugs found on the way. They need none of this design, and 12 of the 21 help git users too. All 21 are built. On 25 December 2026 they changed about 2,000 lines together, about 640 of them code and 1,250 tests. This is the order for them and for PR 3 and 9.

- **Two can be open at a time,** because one person can [hold two issues](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/CONTRIBUTING.md?plain=1#L36-L58).
- **Never two that edit the same file.** The last column names them. If the next one clashes with one that's open, the one after it goes first.
- **Each fix has an issue of its own.** Number 22 to 25 are part of the issue about jj.

| # | What it does | Helps | State | Not together with |
|---|---|---|---|---|
| | **First: what deletes work** | | | |
| 1 | Installing an app refuses when that would delete a git checkout, or the folder it installs from | git and jj | [`fix/app-install-keeps-checkout`](https://github.com/oabouelleil/KiroCrew/tree/fix/app-install-keeps-checkout) | 4 |
| 2 | The hourly clean-up of agents' scratch folders keeps a jj workspace. An open upstream pull request, [#59124](https://github.com/kirodotdev/KiroCrew/pull/59124), reworks the same check, so this one goes early | jj | [`fix/scratch-keeps-jj-workspaces`](https://github.com/oabouelleil/KiroCrew/tree/fix/scratch-keeps-jj-workspaces) | 5, 7, 14 |
| 3 | The warning before a remote machine is deleted counts commits on a detached HEAD | git and jj | [`fix/archive-warns-detached-head`](https://github.com/oabouelleil/KiroCrew/tree/fix/archive-warns-detached-head) | 6, 12, 17, 19 |
| 4 | Installing or updating an app refuses when its folder is a jj repository, and doesn't copy a `.jj` folder along. Today the folder is replaced | jj | [`fix/app-update-keeps-jj-repo`](https://github.com/oabouelleil/KiroCrew/tree/fix/app-update-keeps-jj-repo) | 1 |
| | **Now [the issue about jj](#what-the-issue-asks) opens** | | | |
| 5 | `kirocrew update` in a jj checkout names jj's commands. With `.git`, today it asks before it discards your edits, and advises `git stash`, which fails once jj has recorded a new file. Without `.git`, today it says that you're up to date, or gives advice for a pip install | jj | [`fix/update-prints-jj-commands`](https://github.com/oabouelleil/KiroCrew/tree/fix/update-prints-jj-commands) | 2, 14 |
| 6 | The Git view of a remote session names the jj repository. Today it offers to create a second one on top | jj | [`fix/remote-git-view-names-jj`](https://github.com/oabouelleil/KiroCrew/tree/fix/remote-git-view-names-jj) | 3, 12, 17, 19 |
| 7 | A Bot is told when it has no copy of its own, so it doesn't commit in yours | git and jj | [`fix/bot-told-when-no-own-copy`](https://github.com/oabouelleil/KiroCrew/tree/fix/bot-told-when-no-own-copy) | 2 |
| 8 | An empty commit no longer passes the work ledger's check | git and jj | [`fix/goal-conductor-empty-commit`](https://github.com/oabouelleil/KiroCrew/tree/fix/goal-conductor-empty-commit) | |
| 9 | A merge conflict shows up in "Changed", and once in the Git tab | git and jj | [`fix/git-conflict-rows`](https://github.com/oabouelleil/KiroCrew/tree/fix/git-conflict-rows) | 11, 13, 15, 17 |
| 10 | `kirocrew doctor` and About are right on a checkout with no branch | git and jj | [`fix/detached-head-is-no-branch`](https://github.com/oabouelleil/KiroCrew/tree/fix/detached-head-is-no-branch) | |
| 11 | A folder without a repository says so. Today it says "clean", or marks every line as new | git and jj | [`fix/folder-with-no-repository`](https://github.com/oabouelleil/KiroCrew/tree/fix/folder-with-no-repository) | 9, 13, 15, 17 |
| 12 | Two of Kiro Crew's own files stay out of your changes | jj | [`fix/jj-ignores-crew-settings`](https://github.com/oabouelleil/KiroCrew/tree/fix/jj-ignores-crew-settings) | 3, 6, 17, 19 |
| 13 | "Branch changes" compares with the remote's `main` when `origin/HEAD` is missing | git and jj | [`fix/branch-changes-remote-main`](https://github.com/oabouelleil/KiroCrew/tree/fix/branch-changes-remote-main) | 9, 11, 15, 17 |
| 14 | A second jj workspace can't take over the `kirocrew` command | jj | [`fix/launcher-in-second-jj-workspace`](https://github.com/oabouelleil/KiroCrew/tree/fix/launcher-in-second-jj-workspace) | 2, 5 |
| 15 | The diff works for a file that was just added to a new repository | git and jj | [`fix/diff-before-first-commit`](https://github.com/oabouelleil/KiroCrew/tree/fix/diff-before-first-commit) | 9, 11, 13, 17 |
| 16 | A jj repository without `.git` counts as a project for saved files and for instructions in parent folders | jj | [`fix/jj-project-root`](https://github.com/oabouelleil/KiroCrew/tree/fix/jj-project-root) | |
| 17 | File lists, `@` mentions and search skip `.jj` | jj | [`fix/leave-jj-out-of-file-lists`](https://github.com/oabouelleil/KiroCrew/tree/fix/leave-jj-out-of-file-lists) | 3, 6, 9, 11 to 13, 15, 19 |
| 18 | A lesson for one repository reaches a chat in every folder of it | jj | [`fix/jj-lesson-scope`](https://github.com/oabouelleil/KiroCrew/tree/fix/jj-lesson-scope) | 22 |
| 19 | The status letters in the Git tab have names for screen readers | everyone | [`fix/git-status-letter-names`](https://github.com/oabouelleil/KiroCrew/tree/fix/git-status-letter-names) | 3, 6, 12, 17, 21 |
| 20 | About's message after a failed update check loses its stray ".:" | everyone | [`fix/about-failed-check-sentence`](https://github.com/oabouelleil/KiroCrew/tree/fix/about-failed-check-sentence) | |
| 21 | The Git tab names the commit on a detached HEAD. Today it prints "HEAD" as if that were a branch | git and jj | Built, not on the fork yet | 19 |
| | **Then: jj support that doesn't start jj** | | | |
| 22 | [PR 3](#pr-3-recognise-a-jj-repository-everywhere) | jj | Not built | 18 |
| 23 | [PR 9](#pr-9-chat-labels-waiting-hints-and-commit-counts), the labels | jj | Not built | |
| 24 | PR 9, the waiting hint | jj | Not built | |
| 25 | PR 9, the commit count | jj | Not built | |

- **One more, at any time:** Dev Fleet's Rebase refuses in a jj workspace. It's built, in [the app's own repository](https://github.com/oabouelleil/kirocrew-app-dev-fleet/tree/fix/rebase-refuses-jj-workspace), where nothing has to be claimed.
- **Parked:** the in-app guide finds the Git tab.
- **#52949 shares a file with some of these.** Number 9, 11, 13, 15 and 17 edit the same spec page as it does, so each one that merges first can give its author one more conflict to solve.

**Left out on purpose:**

- **Steps lost at the end of a task run,** because someone else has claimed [the upstream issue](https://github.com/kirodotdev/KiroCrew/issues/59237).
- **Where new work starts, and About's update check,** because upstream chose today's behaviour for git. In a jj repository, PR 13, 15, 17 and 21 change them.

## How big, and what depends on what

<!-- sums -->
| Stage | Lines | Of which code |
|---|---|---|
| 1. Show the truth | 3,300 to 12,150 | 1,050 to 3,200 |
| 2. Tell the agents | 850 to 2,600 | 300 to 900 |
| 3. Separate copies | 3,050 to 11,900 | 1,100 to 3,250 |
| 4. Own checkout | 2,200 to 7,750 | 900 to 2,450 |
| 5. Other machines | 750 to 3,050 | 300 to 850 |
| Last: the terminal | 100 to 500 | 40 to 140 |
| **All of it** | **10,250 to 37,950** | **3,650 to 10,750** |
<!-- /sums -->

The sums are added up first and rounded after, so they can differ a little from the rows below.

The ranges are wide because nothing is built yet. They rest on five things that were counted:

- **#52949** shows one label. It takes 434 lines of code, 1,290 of tests and 40 of docs and CI.
- **Its four additions** take 127 lines of code and 211 of tests.
- **The October prototype** took 93 lines of code and 224 of tests for the Git tab, without any UI, and 895 lines for Dev Fleet.
- **A new text on screen costs about 15 lines,** because every language file needs it.
- **The small fixes** have about two lines of tests for each line of code. Nine of them, with the one for Dev Fleet, had a guess first. All their lines came out at 1.8 times that guess, 820 instead of 445. Their code alone came out at 2.3 times, partly because reviews found more cases.

So each guess is: lines of code, plus 1.5 to 2.5 lines of tests for each of them, plus 15 lines for each new text, plus docs. Because the small fixes came out larger than guessed, the upper end of the code is raised by half. With that, an upper end is about twice the middle of its guess. That would have been enough for all lines of the small fixes, and a little short for their code. **After PR 1 is built, all of it is counted again.**

**What depends on what**

| | Which |
|---|---|
| Every one that starts jj needs it | 1a |
| Others need them too | 1b, 3, 4a, 13, 14, 18 and 19, and the first parts of 16, 17, 20 and 21 |
| No other one needs them | 2, 4b, 5 to 12, 15, 22 to 25, and the last parts of 16, 17, 20 and 21 |

That says only what would stop working. It doesn't say what is wanted: the owner of this fork asked for all of it, and by name for a tested minimum version (2), the Git tab (4), the operation log and undo (5), diffs (6 and 8), About and updates (10 and 21), what agents are told and their tools (11), skills (12), copies for sub-agents (13 and 14), code channels (17), pods (18), Dev Fleet (20) and remote sessions (23). So nothing here goes without the owner's word.

**The branches** have the names in the table below. PR 9 has three, because it's three small pull requests. The ones of PR 20 are in the app's repository.

**The smallest useful set** is #52949, the [small fixes](#before-pr-1-one-list), and PR 1 to 4 and 9: 1,900 to 6,700 lines for those nine pull requests. It makes the chip, the project list, the chat labels, and the Git tab's header and list of changed files right. The small fixes take out what is false in Files.

<!-- sizes -->
| PR, and its branch | Lines | Of which code | What the guess rests on | Who needs it | Without it |
|---|---|---|---|---|---|
| 1a. Run jj from one place, and say why it can't<br>`feat/jj-runner` | 450 to 1,400 | 120 to 350 | Two of the four additions, the settings folder, and a text for each reason | Every one that starts jj | The chip stays silent when jj can't answer |
| 1b. Project chip: conflicts, distance, and "git moved last"<br>`feat/jj-chip` | 300 to 1,000 | 90 to 250 | One mark, two counts, one rule and one timer | PR 4, 13b, 21b | The chip shows a git user's old commit, and starts jj too often |
| 2. Test with the oldest and the newest jj<br>`feat/jj-ci-versions` | 30 to 120 | 30 to 100 | The CI step in #52949 has 31 lines | – | A new jj release can break things unnoticed |
| 3. Recognise a jj repository everywhere<br>`feat/jj-find-repositories` | 160 to 700 | 60 to 200 | Five places with 10 to 25 lines each | PR 4, 7, 11, 13, 18, 22, 24 | Projects without `.git` stay invisible |
| 4a. Git tab: header and changed files<br>`feat/jj-git-tab` | 500 to 1,700 | 150 to 450 | October had 93 lines for this on the server, 224 of tests and no UI | PR 4b to 8, 18, 23, 24 | The Git tab keeps naming the wrong commit |
| 4b. Git tab: conflicts and rare states<br>`feat/jj-git-tab-conflicts` | 300 to 1,000 | 90 to 250 | One row per conflict, and the states of the table in the design | – | A conflict shows as one plain row |
| 5. Git tab: history and operations<br>`feat/jj-history` | 400 to 1,550 | 120 to 400 | Two lists and one button, each like the list of commits today | – | Git's list stays, one change too low |
| 6. Git tab: changes since trunk<br>`feat/jj-since-trunk` | 200 to 750 | 60 to 200 | One jj command behind a panel that exists | – | "Branch changes" stays without your current change |
| 7. Files: the tree and "Changed"<br>`feat/jj-files` | 250 to 1,050 | 80 to 250 | Reuses the changed files from PR 4 | – | Files shows none of your edits without `.git` |
| 8. File diffs and "Compare with"<br>`feat/jj-file-diffs` | 350 to 1,400 | 110 to 350 | Two diff routes and one picker | – | An open file has nothing to compare with, without `.git` |
| 9. Chat labels, waiting hints and commit counts<br>`feat/jj-chat-labels` `feat/jj-editor-hint` `feat/jj-commit-count` | 180 to 800 | 70 to 200 | Three small ones: entries in three tables, two of which exist twice | – | Labels stay raw, and jj work counts as zero commits |
| 10. About, doctor and the start warning<br>`feat/jj-about` | 190 to 700 | 50 to 160 | October's About fix took 61 lines. This adds doctor and one warning | – | About and doctor name the commit below yours. Few people see it |
| 11. Prompts, tool texts and help<br>`feat/jj-prompts` | 400 to 1,050 | 120 to 350 | Ten texts, 13 schedule templates in every language, one help page | – | Agents keep getting git commands |
| 12. The pull request skill and conductors' checks<br>`feat/jj-pr-skill` | 450 to 1,600 | 180 to 550 | Six scripts that call git, their instructions, and one small `kirocrew` command | – | The skill keeps stopping in a jj repository |
| 13a. Your yes to a project counts in every jj workspace<br>`feat/jj-project-consent` | 250 to 950 | 90 to 250 | Two lookups that know git worktrees today | PR 13b | Each new copy asks again, and uses the default AWS profile |
| 13b. Follow-up card: "Start in a separate copy"<br>`feat/jj-follow-up-copy` | 650 to 2,350 | 250 to 650 | Brings the shared code for workspaces. Today's git version is one file of 1,590 lines, with 1,715 of tests | PR 14, 20b | None of this stage is possible |
| 14. Sub-agents with their own copy<br>`feat/jj-sub-agent-copy` | 400 to 1,450 | 130 to 400 | Mostly the checks before a removal. The git version has 127 lines and about 1,000 of tests | PR 15 to 17, 20c | Isolated sub-agents fail or can't use jj |
| 15. Bots<br>`feat/jj-bots` | 450 to 1,850 | 170 to 500 | The git version has 767 lines of checks. Most of its questions don't exist in jj | – | Bots share your checkout without `.git` |
| 16a. Task runs: a workspace, and one change for each step<br>`feat/jj-task-runs` | 400 to 1,600 | 150 to 450 | Three of six functions in one file. The git version has 1,237 lines | PR 16b | Task runs edit your own files without `.git` |
| 16b. Task runs: undo a step, and start again<br>`feat/jj-task-run-undo` | 300 to 1,150 | 110 to 300 | The other three | – | A step that failed stays in the run |
| 17a. Slack code channels: a workspace for each<br>`feat/jj-code-channels` | 350 to 1,400 | 130 to 400 | Five of eleven places, about 3,400 lines of git code around them | PR 17b | Nothing gets worse than today |
| 17b. Slack code channels: the Code tab and the notices<br>`feat/jj-code-tab` | 300 to 1,150 | 110 to 300 | The other six | – | Helpers that use jj are missing from the Code tab |
| 18. Pods and the build stamp<br>`feat/jj-pods` | 300 to 1,100 | 100 to 300 | One lookup and one stamp, each in two places | PR 19, 20 | Contributors need `.git` in every workspace |
| 19. "Make live", and two functions for apps<br>`feat/jj-make-live` | 300 to 1,200 | 100 to 300 | Two new functions, each with a reference entry and level bookkeeping | PR 20 | "Make live" keeps refusing |
| 20a. Dev Fleet: the list<br>`feat/jj-list` | 300 to 900 | 150 to 350 | October's version of all three was 895 lines, and it lost work in four ways | PR 20b | The app stays empty without `.git` |
| 20b. Dev Fleet: making and updating<br>`feat/jj-make-and-update` | 350 to 950 | 160 to 400 | As above | PR 20c | Workspaces are made by hand |
| 20c. Dev Fleet: removing<br>`feat/jj-remove` | 300 to 850 | 140 to 350 | As above, with the checks of PR 14 | – | Workspaces are removed by hand |
| 21a. The update check knows a jj checkout<br>`feat/jj-update-check` | 200 to 750 | 60 to 200 | Four places that ask git how far behind you are | PR 21b | The check fails every time |
| 21b. `kirocrew update` with jj<br>`feat/jj-update` | 350 to 1,400 | 120 to 400 | One new path through the updater, and its failures | – | The small fix stays: the update names jj's commands |
| 22. Contributor checks<br>`feat/jj-contributor-checks` | 170 to 600 | 60 to 200 | One helper used by about ten scripts | – | Contributors use a colocated checkout |
| 23. Remote sessions<br>`feat/jj-remote-sessions` | 500 to 2,100 | 190 to 550 | Status, history and diff once more, on the remote side, with checks of its own | – | The small fix stays: a sentence instead of the offer |
| 24. Cloud crews and images<br>`feat/jj-cloud-crews` | 200 to 950 | 90 to 300 | One list of files, and one download in each image | – | Launching stays refused without `.git` |
| 25. Tab completion for jj in the terminal<br>`feat/jj-tab-completion` | 100 to 500 | 40 to 140 | A list of 46 commands and 77 subcommands, and one more source beside the two that exist | – | No popup after `jj`, as today |
<!-- /sizes -->

### Merge rates

Counted on 25 December 2026, from pull requests that upstream labels `fork` and that were merged or closed since 30 October:

| Changed lines | Merged | Closed without merging | Share merged | Median time to merge |
|---|---|---|---|---|
| Under 100 | 516 | 65 | 89% | 32 hours |
| 100 to 499 | 527 | 102 | 84% | 25 hours |
| 500 to 999 | 136 | 35 | 80% | 61 hours |
| 1,000 to 1,999 | 82 | 38 | 68% | 5 days |
| 2,000 to 4,999 | 36 | 23 | 61% | 7 days |
| 5,000 or more | 12 | 34 | 26% | 17 days |

- **The searches:** `repo:kirodotdev/KiroCrew is:pr is:merged label:fork merged:>=2026-10-30` and `repo:kirodotdev/KiroCrew is:pr is:closed is:unmerged label:fork closed:>=2026-10-30`.
- **Closed doesn't always mean turned down.** Of the 95 closed ones with 1,000 lines or more, 29 had moved to a maintainer's branch or landed in another way.

## The base: pull request #52949

[This open pull request](https://github.com/kirodotdev/KiroCrew/pull/52949) shows the jj change in the project chip. It finds jj, checks that it's safe to use, runs it in the sandbox and reads the answer. PR 1a builds on exactly that, and every other one that starts jj builds on PR 1a.

- **Does it work as a base?** Yes, on one Linux computer. On upstream main its tests pass with four small additions, on jj 0.47.1 and 0.48.0. A read in the real sandbox took 0.26 to 0.33 seconds, and the limit is 1.5.
- **The four additions:** a reason when jj gives no answer, more facts about the change, skipping the small wrapper scripts that version managers install, and tests with real second workspaces. They come to 127 lines of code and 211 of tests. They go into PR 1a and 1b.
- **Why not start over?** Reviewers have been through 13 versions of it and raised 17 blocking findings. A second pull request for the same thing would start that again and [stall both](https://github.com/kirodotdev/KiroCrew/pull/23102#issuecomment-6962992842).
- **Between #52949 and PR 4a,** the chip names your change, and the Git tab still names the commit below it. If the maintainers say no to PR 4, it stays that way.

What happens next depends on how it ends:

| If #52949 | Then |
|---|---|
| **merges** | This stack moves onto `main` and uses its file. Nothing is copied |
| **is carried on by a maintainer** | The same, once their pull request has merged. Nothing opens beside it |
| **stalls:** no word from its author or a maintainer for 14 days, so from 5 January 2027 | The owner of this fork asks there who should finish it, and takes over only after a yes. Its six commits are carried over as they are. Every new commit [names its author as co-author](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/CONTRIBUTING.md?plain=1#L350-L354) |
| **is closed without merging** | First, why? If it was the process, take over as above, from three days after the close. If it was jj itself, stop, and put that question in the RFC |

Until then this stack sits on top of it, on the owner's forks only. Upstream asks that pull requests which need the same new code [share one owner and carry no copy](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/AGENTS.md?plain=1#L358-L362).

What its reviewers asked for is a [checklist in the technical design](technical-design.md#what-reviewers-asked-for). Five notes are still open, and none of them blocks it. PR 1 closes four. The fifth is a second copy of git's search. PR 3 removes it, or PR 1a if #52949 merges after PR 3.

## October's commits

Three changes for jj were written on this fork in October, before this plan. None of them can go up as it is.

| Change | Is it still needed? | Where it goes |
|---|---|---|
| jj workspaces in Dev Fleet and in pods | Only the part about pods. Dev Fleet has moved to a repository of its own since then | PR 18. The rest is a source of tests for PR 20 |
| The Git tab uses jj | Yes, but written again on the one runner. One piece [is on `main`](https://github.com/kirodotdev/KiroCrew/pull/47410) already. The old code merges without a conflict, and then the tab fails in every plain git repository | PR 4 to 6 |
| About shows the bookmark | Yes. The old code shows nothing without `.git`, and changes what git users see | PR 10 |

Two things are kept: how that code reads jj's output, and its tests on real jj repositories. The other commits on those branches are notes, a merge, or have nothing to do with jj.

## Stage 1: show the truth

I think this stage needs no RFC. Upstream asks for one when a change [is large in its sense](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/CONTRIBUTING.md?plain=1#L302-L322): it alters a contract that others depend on, moves a security, data or trust boundary, can't simply be undone, or decides what the product is. Nothing here records anything in your repository. But a [look](technical-design.md#when-kiro-crew-reads) leaves copies of edited files in jj's store, so the [issue](#what-the-issue-asks) asks about that first.

**For git users** a few texts change, and the answer in two rare cases that [PR 3](#pr-3-recognise-a-jj-repository-everywhere) names.

In all stages, "today" means upstream's `main` without any of the [small fixes](#before-pr-1-one-list). Where one of them already corrects part of a problem, the line says so. For PR 1 and 2, "today" means `main` with #52949.

### PR 1. Run jj from one place, and the project chip

- **Today:** when jj can't answer, the chip shows nothing, or git's view, and never says why. After a fetch the bookmark disappears from it. The code that runs jj sits beside the Git tab's code, where nothing outside the dashboard can use it.
- **After 1a, the runner:** the chip says why jj can't answer, with one text for each reason. Behind it is the [one runner](technical-design.md#finding-and-starting-jj) that every later pull request uses, except PR 23: in a shared place from the start, with [jj's own settings folder](technical-design.md#settings) and all the checks before jj starts.
- **After 1b, the chip:** a mark for a conflict, and how far you are from `trunk()` when no bookmark is near. It notices when [git moved last](technical-design.md#did-git-move-last). The change ID and the bookmark are two fields that look different, and a timer starts jj only when something changed.
- **What the tests for 1a have to show:** a file that only your global ignore file names stays out of a look and out of your change, also when a separate copy is made. Each setting that is passed in gives the answer that your own jj gives. And every setting that `jj util config-schema` prints has a decision.
- **Size:** 1a: 450 to 1,400 and 1b: 300 to 1,000 lines. **Needs:** the base for 1a, and 1a for 1b.
- **Risk:** 1a is code that everything else stands on, so its shape is hard to change later. The chip is small, and two marks may be too many on a phone.
- **If 1a gets too large:** first the move to the shared place with the settings folder. Then the texts.

### PR 2. Test with the oldest and the newest jj

- **Today:** #52949 installs one jj version in CI. A change in the next monthly release could break the chip unnoticed.
- **After:** the jj tests run on 0.47.1 and on the newest release. A missing jj fails the run.
- **Size:** 30 to 120 lines. **Needs:** the base, and a maintainer's label, because it edits a workflow file.
- **Risk:** one more thing for maintainers to keep up to date.

### PR 3. Recognise a jj repository everywhere

- **Today:** without `.git`, a project isn't offered in the project list, and inside another git repository, that one is shown instead.
- **After:** one rule in five places: the nearest `.jj` or `.git`. They are the project list and the four checks that ask "is this folder in a repository, and where is its top?". If #52949 has merged by then, its second copy of git's search goes too.
- **Size:** 160 to 700 lines. **Needs:** nothing. It doesn't start jj, so it can go upstream before #52949.
- **What it leaves alone:** the Git tab, and everything that makes a copy. They still need git at this point. For a jj repository without `.git` they say that there's no git repository, and none of them uses an outer one any more. The tab itself doesn't open there before PR 4. If it did, it would ask git, and show the outer repository's files under the inner one's name.
- **Risk:** git users run this code every day. In a plain git repository, each of the five places must still give today's answer, and a test checks that. Today's searches differ from each other in two rare cases, a worktree folder whose repository is gone and a search limited with `GIT_CEILING_DIRECTORIES`. One rule changes the answer for some of them there, and the pull request says for which.

### PR 4. Git tab: header and changed files

- **Today:** the header says "HEAD", and work that jj has already recorded is called "uncommitted". One conflict in the parent change turned 19 of 22 rows into file names that jj made up for git. Without `.git` the tab never opens.
- **After 4a:** the tab opens in every jj repository, and is called "jj" there. It shows the change, its description, the nearest bookmark and the changed files. Your newest edits are there too, without jj recording them, and so is the time of the last [look](technical-design.md#when-kiro-crew-reads). The chip uses the same look from then on.
- **After 4b:** conflicts come first, each with what's in conflict, and the rare states get their own texts: two versions of one change, two newest operations, an out-of-date workspace.
- **Size:** 4a: 500 to 1,700 and 4b: 300 to 1,000 lines. **Needs:** 1a, 1b and 3 for 4a, and 4a for 4b.
- **First step:** try a look in the strict sandbox, where only a read has been tried, and count how many tries a large one needs there. If it fails, the tab [shows less, and says so](technical-design.md#if-a-look-fails).
- **Risk:** two open upstream pull requests [edit the same files](#overlap-with-other-work), and a third is coming.
- **If 4a gets too large:** first the header, with git's list of files below it as today. Then jj's list.

### PR 5. Git tab: history and operations

- **Today:** the list of commits starts one change too low. If you go back to edit an older change, the later ones vanish from it. Nothing shows what jj did.
- **After:** history shows your current change, the later ones above it and the older ones below. Under that, closed until you open it, is the list of operations, with a button that asks the agent to undo one. The ones that Kiro Crew made say so, by [their mark](technical-design.md#writing).
- **Size:** 400 to 1,550 lines. **Needs:** 1a and 4a.
- **Risk:** few people read a list of operations today. So it's closed at first, and starts jj only when it's opened.
- **If it gets too large:** first the history. Then the list of operations with its undo.

### PR 6. Git tab: changes since trunk

- **Today:** "Branch changes" leaves out the change you're working on.
- **After:** everything from `trunk()` to your current change. Without a remote, `trunk()` is the empty first commit. Then the panel says that there's no main branch to compare with.
- **Size:** 200 to 750 lines. **Needs:** 1a and 4a.
- **Risk:** `trunk()` can be set wrong in a repository. The panel names the branch it compares with.

### PR 7. Files: the tree and "Changed"

- **Today:** without `.git`, "Changed" says "Working tree clean" when it isn't. A small fix turns that into "Not a Git repository", which is true but still shows none of your edits.
- **After:** the files and their marks come from jj.
- **Size:** 250 to 1,050 lines. **Needs:** 1a, 3 and 4a.
- **Risk:** the tree refreshes every 10 seconds, so it has to follow the rule for [timers](technical-design.md#when-kiro-crew-reads). With `.git`, nothing may get slower than it is today.
- **If it gets too large:** first the tree. Then "Changed".

### PR 8. File diffs and "Compare with"

- **Today:** without `.git`, every line of an open file looks new. The same small fix says instead that there's nothing to compare with. With `.git`, a merge is compared with one parent only.
- **After:** a file is compared with the parent change. In a merge it's compared with both parents merged, [as `jj diff` does it](technical-design.md#what-each-screen-reads). "Compare with" offers the parent and your bookmarks. Typing a jj expression there is left out, because it's for experts.
- **Size:** 350 to 1,400 lines. **Needs:** 1a and 4a.
- **Risk:** when the two parents of a merge conflict in a file, the left side has conflict markers in it. The page has to say why.
- **If it gets too large:** first the diff against the parent. Then "Compare with".

### PR 9. Chat labels, waiting hints and commit counts

Three small pull requests that share no code. They go up [before PR 1](#before-pr-1-one-list).

- **Today:** `jj st` shows as a raw command. A chat stuck in an editor that `jj describe` opened gives no hint. The Spend tab counts jj work as zero commits.
- **After:** readable labels, the same hint as for git, and one count for each finished change. The count reads the chat's own text and starts nothing, as it does for git.
- **Size:** 180 to 800 lines for all three. **Needs:** nothing.
- **Risk:** low. The labels exist twice in the code, and both must change.

### PR 10. About, doctor and the start warning

- **Today:** About says "HEAD" or nothing. `kirocrew doctor` says "not a git checkout", or treats "HEAD" as the name of a branch. A small fix corrects "HEAD", and then both name the commit below yours.
- **After:** both name the bookmark and the change. The warning when Kiro Crew runs from a checkout names the jj commands that change files.
- **Size:** 190 to 700 lines. **Needs:** 1a.
- **Risk:** helps only people who run Kiro Crew from a jj checkout.

## Stage 2: tell the agents

No RFC needed.

### PR 11. Prompts, tool texts and help

- **Today:** agents are told to use `git worktree`, `git stash` and `git rebase`. Without `.git` these fail. With it, they work behind jj's back.
- **After:** the text names the tool the project uses, and says what never to do in a repository that others share: rewrite a change that isn't yours, or restore or undo someone else's operation. That includes the descriptions of the [MCP tools that take a repository or make a copy](version-control-table.md#what-agents-are-told). Where [git moved last](technical-design.md#did-git-move-last), the text names git. One new help page: "Using Kiro Crew with jj". It also says when to run `jj util gc`, because [looks add up](technical-design.md#when-kiro-crew-reads).
- **Size:** 400 to 1,050 lines. **Needs:** 3.
- **Risk:** every line in a prompt costs tokens in every chat, also for everyone who doesn't use jj. So the jj text is added only in a jj repository.
- **If it gets too large:** first the prompts and tool texts. Then the schedule templates and the help page.

### PR 12. The pull request skill and conductors' checks

- **Today:** the skill stops at "detached HEAD" or "not a git repository". Checks on a worker's folder refuse a jj repository.
- **After:** both work from the change and its bookmark, and give `gh` the repository and branch by name. The skill says that jj runs no git hooks, so a pre-push hook of your own doesn't run.
- **Size:** 450 to 1,600 lines. **Needs:** 1a. The scripts can't import Kiro Crew's code, so this also brings one small `kirocrew` command that runs a jj read through the runner.
- **Risk:** the skill's scripts are long and change often upstream.
- **If it gets too large:** first the skill. Then the conductors' checks.

## Stage 3: separate copies

**The RFC must be accepted first,** and a maintainer has to write a new decision. The table under [how they go upstream](#how-they-go-upstream) says why. Only 13a can go without them.

### PR 13. Follow-up card: "Start in a separate copy"

- **Today:** with `.git` it makes a git worktree where jj doesn't work, and leaves an extra bookmark. Without `.git` it's refused, and both chats share one folder.
- **After 13a, your yes:** what you agreed to for a project, and its AWS profile, count in all of the repository's jj workspaces. Today your yes counts in every git worktree, and the profile only in those that Kiro Crew made.
- **After 13b, the card:** a jj workspace that starts from `trunk()`. Without a remote it starts from your local `main`, or else from your last finished change, and [the card says which](technical-design.md#making-a-workspace). If jj doesn't know your name and email yet, the card says so first, and what to run. Two rules hold here and for the rest of the stage. Where [jj doesn't answer](technical-design.md#writing), the copy is a git worktree, as today, and the card says so. And if nothing is finished yet, no copy is made, and the card says why.
- **Size:** 13a: 250 to 950 and 13b: 650 to 2,350 lines. 13b brings the shared code that makes and checks a workspace. **Needs:** 1a and 3 for 13a. For 13b: 1b, because a copy has to know which tool moved last, 13a and the RFC.
- **Why first in this stage:** it's the simplest writer. It never deletes a folder that has anything in it.
- **If 13b gets too large:** first the shared code with its tests. Then the card.

### PR 14. Sub-agents with their own copy

- **Today:** without `.git` the run fails. With it, the copy has no jj.
- **After:** one jj workspace per run, starting from your last finished change. The note at the end names the workspace and [every change that was made in it](technical-design.md#removing-a-workspace).
- **Size:** 400 to 1,450 lines. **Needs:** 1a and 13.
- **Risk:** the first one that deletes folders. It follows the [order of checks](technical-design.md#removing-a-workspace), and any doubt keeps the folder.
- **If it gets too large:** first make the workspace, write the note and remove nothing. Then the removal.

### PR 15. Bots

- **Today:** without `.git` every Bot works in your own checkout, and nobody is told. A small fix tells the Bot, so that it doesn't commit there. With `.git`, a jj command of yours can move the ground under a running Bot.
- **After:** one jj workspace per Bot, and a bookmark only when it publishes. When no copy can be made, you're told why. The Bot is told that a pre-push hook of yours doesn't run, because jj runs no git hooks.
- **Size:** 450 to 1,850 lines. **Needs:** 1a and 14.
- **Risk:** Bots live long, so their folders hold more that could be lost.
- **If it gets too large:** first make a Bot's workspace and remove nothing. Then the removal.

### PR 16. Task runs

- **Today:** without `.git` nothing is saved, undone or reviewed between steps, and the run edits your own files. With it, finished steps can be lost if you rewrite a change while it runs.
- **After 16a:** the run has its own workspace, and one change for each step. It says at the start that a git pre-commit hook won't run, because jj has none. The changes have no `Signed-off-by` line, also if your own jj adds one, and they [aren't signed](technical-design.md#settings).
- **After 16b:** a step that failed is taken back with `jj abandon`, and a stopped run goes on where it was.
- **Size:** 16a: 400 to 1,600 and 16b: 300 to 1,150 lines. **Needs:** 1a and 14 for 16a, and 16a for 16b.
- **Risk:** the most code and the most states. A team that relies on a pre-commit hook loses that check on each step.
- **If one gets too large:** in 16a, first the workspace, then a change for each step. In 16b, first undoing a step, then going on after a stop.

### PR 17. Slack code channels

- **Today:** without `.git` every channel shares your checkout. With it, helpers that use jj are missing from the Code tab.
- **After 17a:** one jj workspace per channel. When it publishes, it says that a pre-push hook of yours doesn't run, because jj runs no git hooks.
- **After 17b:** the Code tab shows one diff for each helper, and the notices name the bookmark or the change.
- **Size:** 17a: 350 to 1,400 and 17b: 300 to 1,150 lines. **Needs:** 1a and 14 for 17a, and 17a for 17b.
- **Risk:** I found nobody who uses jj with code channels. It goes upstream only if someone asks.
- **If one gets too large:** in 17a, first make the workspace and remove nothing, then the removal. In 17b, first the Code tab, then the notices.

## Stage 4: Kiro Crew's own checkout

For people who run Kiro Crew from its source in a jj repository. PR 18, 21a and 22 don't write, so they don't wait for the RFC. PR 19 and 20 wait for its answer about two functions for apps, and 21b for its answer about the update.

### PR 18. Pods and the build stamp

- **Today:** without `.git`, pods find no checkout, and their check says "current" when the build is old.
- **After:** jj workspaces are found by name. The build stamp stays a git tree ID. jj [gives the commit](technical-design.md#what-each-screen-reads) with your newest edits, and git reads its tree from the store inside `.jj`. The skill for working on Kiro Crew's own source can then name jj workspaces.
- **Size:** 300 to 1,100 lines. **Needs:** 1a, 3 and 4a. If 4a stays on the fork, this one brings the look.
- **Risk:** a change with a conflict gives an ID that looks normal, so conflicts are checked first.
- **If it gets too large:** first finding a checkout. Then the stamp.

### PR 19. "Make live", and two functions for apps

- **Today:** without `.git`, a checkout is refused. Apps can't ask what kind of repository a folder is.
- **After:** a workspace is accepted when the repository's own list names it. Apps get [two functions](technical-design.md#what-apps-can-call): `repository_kind` says what a folder is, and `run_jj_isolated` runs one jj command with all the checks. Apps that run in a Python of their own get the first one only.
- **Size:** 300 to 1,200 lines. **Needs:** 1a and 18, and the RFC's answer about the two functions. Making a workspace joins what apps can run with 13b, and removing one with 14.
- **Risk:** what apps can call has to be kept working for years. The first app that uses them is in another repository, so this goes to review together with a draft of PR 20a, to show that they fit.
- **If it gets too large, or if the RFC takes long:** "make live" goes alone. Then the two functions.

### PR 20. Dev Fleet

- **Today:** without `.git` the page is empty. With it, Rebase rewrites a change behind jj's back, until a small fix.
- **After:** the app lists jj workspaces (20a), makes and updates them (20b), and removes them (20c).
- **Size:** 20a: 300 to 900, 20b: 350 to 950, 20c: 300 to 850 lines, in [the app's own repository](https://github.com/KiroCrewCaptain/kirocrew-app-dev-fleet). **Needs:** 18 and 19 in a release, and through them 1a and the RFC. Making a workspace also needs 13b, and removing one needs the checks of PR 14.
- **Risk:** the October prototype for this app lost work in four ways. It's a source of tests, not of code.

What Kiro Crew has to offer before the app can do this:

| For the app to | Kiro Crew needs |
|---|---|
| stop doing harm | Nothing. The app can see `.jj` and refuse Rebase. That's a [small fix](#before-pr-1-one-list) |
| read a jj repository | A call that says what kind of repository a folder is, and one that runs a checked jj command (PR 19). The app reaches Kiro Crew [through one file](https://github.com/KiroCrewCaptain/kirocrew-app-dev-fleet/blob/f8d6b65a298ff488dc2846ec257c628f73eede2c/backend/_host.py#L40), and its own copy of the checks would go out of date |
| use workspaces without `.git` | [Pod names](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/pod/runtime.py#L458-L532) and [the build check](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/pod/provision.py#L416-L477) (PR 18), and ["make live"](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/gateway_cutover/target.py#L266-L274) (PR 19) |

The app must still start on an older Kiro Crew. So it checks which calls exist while it runs, and stays with git when the jj ones are missing.

### PR 21. `kirocrew update`

- **Today:** with `.git` it works when you have no edits. With edits, it lists them, asks before it discards them, and advises `git stash`. The check that says how far behind you are fails every time. Without `.git`, a source checkout is taken for a pip install. A small fix gives jj's commands in place of `git stash`, and says what the checkout is.
- **After 21a, the check:** Kiro Crew knows how far a jj checkout is behind, and tells you about a new version.
- **After 21b, the update:** git fetches as it does today. Then jj [takes the result over](technical-design.md#finding-and-starting-jj) and starts a new change on the remote bookmark. Your work stays as its own change, so there's nothing to discard and nothing to ask. The update skill says how to go back with jj: it finds the update's own operations by [their mark](technical-design.md#writing). Where [jj doesn't answer](technical-design.md#writing), the update stays git's, as today.
- **Size:** 21a: 200 to 750 and 21b: 350 to 1,400 lines. **Needs:** 1a for 21a. For 21b: 1b, 21a, and the RFC, because it moves your working copy.
- **Risk:** an update that fails half way must leave a running Kiro Crew.
- **If 21b gets too large:** first the update. Then the way back, with the skill's text.
- **If the maintainers don't want it:** the small fix stays, and people update as they do today.

### PR 22. Contributor checks

- **Today:** without `.git`, the local gate and the checks against `main` stop.
- **After:** they work, and the guide has the jj commands.
- **Size:** 170 to 600 lines. **Needs:** 1a and 3.
- **Risk:** helps only contributors who use jj.

## Stage 5: other machines

Ask before sending these upstream. They have the fewest users, and I couldn't try either of them on a real remote machine.

### PR 23. Remote sessions

- **Today:** without `.git`, the page offers to create a second repository on top of yours, until a small fix. Nothing warns about unpushed changes before a workspace is deleted. With `.git`, another small fix adds that warning.
- **After:** the same view as at home, or a sentence that says why not, and the warning in both cases. On a second computer of your own, which you connect to Kiro Crew, agents can use one trusted jj. The list of what they may read there isn't one of the closed sandbox files.
- **Size:** 500 to 2,100 lines. **Needs:** 4a.
- **To settle first:** Kiro Crew's rule is that its own jj runs only in a sandbox. What takes its place on a remote machine has to be agreed before this is built.
- **It can't use the runner of PR 1a.** The program on the remote side is [one file that needs only Python 3.9](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/remote_session/workspace_tools.py#L1-L6), so it can't import Kiro Crew's code. It carries [a short list of checks of its own](technical-design.md#finding-and-starting-jj), and a test gives both the same repositories and compares the answers.
- **Risk:** the remote machine needs a jj, and most won't have one.
- **If it gets too large:** first the warning. Then the view.

### PR 24. Cloud crews and images

- **Today:** without `.git`, launching from a checkout is always refused. With it, a new file can be missing, or a conflict packed, without a word. Agents in the cloud have no jj.
- **After:** the files to pack come from jj, and a conflict or a missing file stops the launch. The images carry one pinned jj.
- **Size:** 200 to 950 lines. **Needs:** 1a, 3 and 4a. If 4a stays on the fork, this one brings the look.
- **Risk:** one more program to keep up to date in every image.

## Last: the terminal

### PR 25. Tab completion for jj in the terminal

- **Today:** while you type after `git`, a popup in Kiro Crew's terminal offers git's subcommands, and Tab takes one. After `jj` there's no popup. Tab then goes to your own shell, which knows jj only if you have set that up.
- **After:** the popup offers jj's subcommands, and after `jj git` or `jj bookmark` the ones below it. They come from a fixed list in Kiro Crew: 46 commands and 77 subcommands, some of them two levels down, as in `jj git remote add`. No jj starts on a key press. For options, bookmarks and changes the popup stays closed, so Tab still reaches your shell. It doesn't offer git's options either, because [asking git for them could run an alias](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/dashboard/terminal_commands.py#L118-L121). A test compares the list with `jj help` on the oldest and the newest jj. Today both have the same commands.
- **Size:** 100 to 500 lines. **Needs:** nothing. It doesn't start jj, so it could also go early, as PR 3 and 9 do.
- **Why last:** it's a convenience. Nothing false is shown without it, and you can run jj in the terminal today.
- **Risk:** a new jj can bring a subcommand that the list doesn't have. Then the popup doesn't offer it, and the test says so. It doesn't know your own aliases either.

## What the issue asks

One issue opens before any code of stage 1. It asks the maintainers three things:

1. **Does jj belong in the core Git tab?** Upstream's rule is that ["everything is an app"](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/TENETS.md?plain=1#L19). My answer: correcting what the tab says is core work, and new jj pages aren't. If they say no, PR 4 to 8 stay on the forks. PR 18 and 24 then bring the look themselves.
2. **May Kiro Crew run a jj from your home folder** for more than the chip? Most people have it there, but other programs can write there too. A ruling exists [for `gh`, `glab` and `az` only](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/2026-12-03-pull-request-monitors-run-a-user-owned-gh-glab-or-az-by-default.md?plain=1#L8). If they say no, only a jj in a system folder counts, such as the one from Debian 14.
3. **May looks go in without an RFC?** A [look](technical-design.md#when-kiro-crew-reads) records nothing, but it leaves copies of edited files in jj's store: about ten small files for each look after an edit. If they want an RFC for that, PR 4 to 8, 18 and 24 wait for it. PR 1 to 3, 9 and 10 only read, so they go ahead.

If upstream sorts it as design work, [nobody can claim it](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/CONTRIBUTING.md?plain=1#L55-L56). Then stage 1 waits for a maintainer's answer there, and the small fixes go on.

## What the RFC has to settle

1. **May an isolated copy be a jj workspace?** This needs a new decision, written by a maintainer.
2. **Does `isolate: "worktree"` keep its name** when it makes a jj workspace? I'd keep it.
3. **May `kirocrew update` start a new change in your checkout?** Today's update resets the checkout. This one leaves your work where it is, as its own change.
4. **Are `repository_kind` and `run_jj_isolated` the right two functions for apps, under the right names?** [This is what they do](technical-design.md#what-apps-can-call). Once an app calls them, they have to keep working. Dev Fleet needs both.

It should ask to be merged as `accepted`, as [an earlier one was](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-sandbox-gateway-checkout-git-seal.md?plain=1#L17-L23). The one for the branch switcher merged as `draft`, and has waited two months for a decision.

**Upstream proposals that touch this work**

| Proposal | What it says | What it means here |
|---|---|---|
| [Git's control files in Kiro Crew's own checkout](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-sandbox-gateway-checkout-git-seal.md?plain=1#L55-L77), accepted | Agents can't change them. Commits, branches and new worktrees keep working | Stage 4. In that one checkout, a jj command that writes `.git/config`, such as adding a remote, should fail for an agent. That's intended |
| [Branch switcher](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-git-branch-switcher.md?plain=1#L88-L105), draft | Switching from the page is refused while an agent may still change files. It [asks](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-git-branch-switcher.md?plain=1#L373-L376) whether every such button should follow that rule | No pull request here adds such a button. "Ask the agent to undo this" only writes a message for the agent. A later button for `jj new` or `jj edit` would have to follow the same rule |
| [Clean-up of agents' temporary files](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-agent-temp-reclaim.md?plain=1#L162-L167), draft | A folder that holds a repository is never deleted. It names git only | The [small fix](#before-pr-1-one-list) for scratch folders. The proposal needs one more word |
| [Updates](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-update-architecture.md?plain=1#L233-L240), partly built | A source checkout updates itself only where there is a `.git` | PR 21 |
| [Setup scripts for new worktrees](https://github.com/kirodotdev/KiroCrew/pull/57673), open | A person's consent is tied to git's folder | Stage 3 needs that consent to cover jj |

## Overlap with other work

- **Someone else's #52949:** see [above](#the-base-pull-request-52949).
- **Open upstream changes to the Git tab:** [#17628](https://github.com/kirodotdev/KiroCrew/pull/17628), [#23102](https://github.com/kirodotdev/KiroCrew/pull/23102), and a fix that is coming for [#54704](https://github.com/kirodotdev/KiroCrew/issues/54704). PR 4 waits for whichever is close to merging.
- **Upstream proposals:** see [above](#what-the-rfc-has-to-settle).
- **The multi-harness work on the owner's fork.** Its branches edit some of the same files: the chat composer, 13 translation files, the sub-agent spec, the dashboard spec and the settings baseline. The two don't change the same behaviour. To keep conflicts small, this stack is built on upstream `main` and never on a multi-harness branch, adds its own translation keys and writes its own spec sections.
