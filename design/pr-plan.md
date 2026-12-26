# Pull request plan

[Back to the summary](README.md)

The work has 25 numbered parts on top of an open pull request. Twelve of them are split from the start, so that's 42 pull requests. In front of them goes a list of separate small fixes. Each one is useful if the next never comes, except PR 1a and 13b, which only carry what the next ones share. The sizes are [guesses with a stated basis](#how-big-and-what-depends-on-what).

- [What is built](#what-is-built)
- [How they go upstream](#how-they-go-upstream) · [What the RFC asks](#what-the-rfc-asks)
- [Before PR 1: one list](#before-pr-1-one-list)
- [How big, and what depends on what](#how-big-and-what-depends-on-what)
- [The base](#the-base-pull-request-52949) · [October's commits](#octobers-commits)
- [Stage 1: show the truth](#stage-1-show-the-truth) · [Stage 2: tell the agents](#stage-2-tell-the-agents) · [Stage 3: separate copies](#stage-3-separate-copies) · [Stage 4: Kiro Crew's own checkout](#stage-4-kiro-crews-own-checkout) · [Stage 5: other machines](#stage-5-other-machines) · [Last: the terminal](#last-the-terminal)
- [Overlap with other work](#overlap-with-other-work)

## What is built

On 26 December 2026:

| State | Which |
|---|---|
| **Built, and on the fork** | [PR 3](https://github.com/oabouelleil/KiroCrew/tree/feat/recognise-jj-repositories), the three of [PR 9](#pr-9-chat-labels-waiting-hints-and-commit-counts), [PR 25](https://github.com/oabouelleil/KiroCrew/tree/feat/jj-terminal-completion), and 24 of the 25 [small fixes](#before-pr-1-one-list). A check of PR 3 asked for [changes](#pr-3-recognise-a-jj-repository-everywhere). Its first version, `8a9f3ced5777`, doesn't have them |
| **Built, but not on the fork yet** | PR 2 and small fix 23 |
| **Being built** | PR 1a |
| **Not begun** | PR 1b, 1c, 4 to 8 and 10 to 24 |

Nothing of it has been opened upstream.

## How they go upstream

**The order**

1. **The list [before PR 1](#before-pr-1-one-list):** the small fixes, PR 3 and PR 9. None of them starts jj, so they can go before [#52949](#the-base-pull-request-52949).
2. **The proposal (RFC), with its issue,** right away and before any code that needs its answer. It's a pull request with only text. It [asks for phase 1](#what-the-rfc-asks), which is reading with jj on more screens. Phase 2, writing with jj, gets an RFC of its own later, so that reading doesn't wait for it. To write means here that jj records something: a change, a bookmark, a workspace or an operation. The test that had to pass first is done: a [look](technical-design.md#when-kiro-crew-reads), a commit and a second workspace [worked in the strict sandbox](technical-design.md#not-proven-yet), on one Linux computer and in small repositories.
3. **PR 1, 11 and 2,** once #52949 has merged. They don't wait for the RFC, because Kiro Crew starts jj there only for the chip, as #52949 does already.
4. **The ones that read,** once phase 1 is accepted.
5. **The RFC for phase 2,** once people have used phase 1. Then **the ones that write,** once it's accepted.

**Nine pull requests need no RFC:** PR 1a, 1b, 1c, 2, 3 and 11, and the three of PR 9. They have 2,700 to 6,600 lines, and all but 1a are useful if nothing follows. A yes to phase 1 adds twelve, with 3,200 to 11,750 lines: PR 4 to 8, 10 and 12a before the pause after stage 2, and PR 18 and 21a after it.

**Why an RFC, and why so early?**

- **An issue can't carry this.** Upstream sorts a change of an existing experience and a new concept as design work, and [nobody can claim that](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/CONTRIBUTING.md?plain=1#L55-L56). Two ideas of that kind are parked: [Bitbucket as a second host](https://github.com/kirodotdev/KiroCrew/issues/10661) and [a branch picker](https://github.com/kirodotdev/KiroCrew/issues/22670). On both, the maintainers' answer invites an RFC. On the first it also says: ["The team designs these itself, so we keep this issue as the proposal and will not merge an outside pull request for it."](https://github.com/kirodotdev/KiroCrew/issues/10661#issuecomment-6052984847) So the RFC also asks who builds it.
- **Code without one is blocked.** For a change of what the product is, [upstream's review](https://github.com/kirodotdev/KiroCrew/blob/4e24a09f69f67a271552c6e2de1b6916faee34e8/.github/review-prompts/first-principles.md?plain=1#L321-L349) wants an RFC on `main` that is at least `accepted`, or a maintainer's decision about that very commit.
- **It has to ask for `accepted`.** Of 50 new RFCs from forks since 30 October, 39 merged as `draft`, and that decides nothing. A file has one status, but upstream can accept a part of it: on 22 December it [accepted just "Phase 1"](https://github.com/kirodotdev/KiroCrew/pull/57188) of another RFC, hours after that one had merged as `draft`.
- **It isn't slow.** Since 30 October, forks opened 147 pull requests for RFCs: 63 are merged, 34 were closed and 50 are open. Half of the merged ones took 3.7 days or less, the longest 41. Of the 91 that are older than two weeks, 36 were merged within two weeks. Ten merged as `accepted` since then, some of them opened before: five took 1 to 5 days, and five took 13 to 68.
- **If it takes long,** the Git tab can go up with jj's view switched off at first. Upstream accepts a switch like that only with a plan for turning it on.

**The rules**

- **One at a time after the list, in this order:** 1a, 11, 2, 1b, 1c, 4a, 4b, 4c, 5a, 7, 8, 10, 12a, 6, 5b. Then stage 3 and 4 by number. So the numbers say what belongs together, and this line says what comes first. PR 11 is early, because agents type git commands into jj repositories today, and that does harm. PR 6 and 5b are last before the pause, because they add least: the list of changed files has your current change already, and for most files Kiro Crew shows today what a turn changed.
- **Always on `main`.** Upstream [doesn't review a fork's pull request](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/ci/ci-and-reviews.md?plain=1#L6585-L6588) that is based on anything else. So the branches are stacked on the fork, and each one opens upstream only after the one below it has merged. A part that waits for something else is skipped.
- **As small as they can be while still complete.** Small ones [merge more often](#merge-rates). Every one that could pass 1,000 lines has a line below that says how to split it further.
- **Complete.** Each one carries:
  - its tests, its spec change, its help page and all 12 translations. A new view also joins the test that every view masks secrets.
  - **a check of every flow and every changed screen in a real browser,** against an isolated instance of Kiro Crew: in light, in dark, in windows of 320, 360, 375, 390, 412, 768 and 1,280 px, with the keyboard alone, and with every name that a screen reader would say. With a screenshot of each. At 320 px nothing scrolls sideways.
  - **for each command that people copy or agents get:** the names in it go through [one function](technical-design.md#finding-and-starting-jj), which PR 4c brings, and the word is quoted for a shell. A test has a file called `x|login.py`. The command is run once as it stands in the text. On screen, every command has a copy button. Tab reaches it, its name contains the command, and it copies the command with its quotes.
  - **the text of its issue and of its pull request,** ready to post, from upstream's templates. Both have real evidence: the same command on a real machine, [before and after](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/CONTRIBUTING.md?plain=1#L273-L280), with what it printed.
- **Each names an issue.** Each small fix, PR 2, 3, 11, 22 and 25 and the three of PR 9 have one of their own. The three of PR 1 share one. If upstream sorted a shared one as design work, nobody could claim it, and all of them would wait. All others are part of the RFC's issue. A line `Part of #N` [keeps an issue open](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/CONTRIBUTING.md?plain=1#L266-L269) for the next one.
- **Tested here first.** Upstream's CI [starts for its own `main` and for pull requests into it](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/.github/workflows/ci.yml#L11-L14), so a branch on the fork gets no CI run. Before a branch counts as ready, it passes [upstream's gate for a commit](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/AGENTS.md?plain=1#L389-L404) on one Linux computer: format, lint, types, `local-gate.py` with the tests for the changed files, and for the website a build and its tests. That happens on top of all the branches below it. macOS and Windows are first tried by upstream's CI.
- **Nobody signs off their own work.** Someone who didn't write a branch reviews it before it goes up.
- **Answered quickly.** When an author has been quiet for a few days, a maintainer often [carries the work on](https://github.com/kirodotdev/KiroCrew/pull/31662#issuecomment-6798769041). Quiet drafts are [closed after 14 days](https://github.com/kirodotdev/KiroCrew/pull/17094#issuecomment-6452414461).
- **All of it is built and tested on the owner's forks,** with one branch for each pull request. After stage 2 there's a pause in what is sent upstream, so that people can use what is there. What would speak for going on: someone other than this fork's owner and the author of #52949 uses it, or asks for more.

**Who has to agree**

| What it takes | Which |
|---|---|
| An issue and a normal review | The small fixes, and PR 1, 2, 3, 9, 11, 22 and 25 |
| Phase 1, in the RFC | PR 4 to 8, 10, 12, 18, 21a, 23 and 24 |
| Phase 2, in an RFC of its own, and a new decision [written by a maintainer](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/README.md?plain=1#L30-L32) | PR 13 to 17. Today's decision says that an isolated copy [is a git worktree](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/2026-11-13-an-isolated-spawn-run-worker-gets-a-detached-worktree-beside-the-repository.md?plain=1#L8-L9) |
| Phase 2 alone | PR 19a, 20 and 21b |
| Phase 2, and an addition to its RFC, with a draft of PR 20a beside it | PR 19b |
| A maintainer agrees to [where it goes on screen](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/builtin_skills/kirocrew-dev/kirocrew-prepare-pr/references/preflight-checks.md?plain=1#L6) | PR 1b, 1c and 4 to 8 |
| A maintainer's [label for workflow files](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/.github/workflows/fork-workflow-guard.yml#L222), again after each push | PR 2 |
| The maintainers of [Dev Fleet](https://github.com/KiroCrewCaptain/kirocrew-app-dev-fleet), which is an app of its own | All of PR 20 |
| A release in between | PR 14b, so that nothing is deleted before people have seen the cards of 14a. And PR 20, because the app needs a Kiro Crew that has what it calls |
| Someone who asks for it | PR 12b, 17, 23, 24 and 25. They're built on the fork either way |

None of them adds an approval card, because only [the upstream owner adds those](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/2026-12-22-only-the-owner-adds-an-approval-card.md?plain=1#L8). None of them edits the sandbox's own files, which are [closed to forks](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/ci/ci-and-reviews.md?plain=1#L5829-L5831).

## What the RFC asks

**It asks four questions:** three about phase 1, and who builds it. Phase 2 gets an RFC of its own, once people have used phase 1, because writing can lose work. Its six questions are here too, so that everyone sees where this goes.

| | Question | My answer | If the answer is no |
|---|---|---|---|
| | **Now: reading, and who builds it** | | |
| 1 | Does jj belong in the core Git tab? Upstream's rule is that ["everything is an app"](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/TENETS.md?plain=1#L19) | Correcting what the tab says about a jj repository is core work. New jj pages aren't | PR 4 to 8 stay on the forks. The chip, the small fixes and PR 11 are there all the same |
| 2 | May Kiro Crew run a jj from your home folder there, as it does for the chip? Most people have it there, but other programs can write there too. The ruling that exists is [for `gh`, `glab` and `az` only](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/2026-12-03-pull-request-monitors-run-a-user-owned-gh-glab-or-az-by-default.md?plain=1#L8) | Yes, with the same checks | Only a jj in a system folder counts. No released Debian or Ubuntu has one that is new enough, so few people would see any of this |
| 3 | May it [look](technical-design.md#when-kiro-crew-reads)? A look records nothing. It leaves copies of edited files in jj's store, as your own `jj status` does | Yes, never on a timer alone. New files are only named and not copied, with one exception: when a person starts a pod ([PR 18](#pr-18-pods-and-the-build-stamp)) | PR 4a stays as it is: jj's names over git's list. Without `.git`, the list shows what jj recorded last, and says so |
| 4 | Who builds it? Of another new concept, upstream said that [the team designs these itself](https://github.com/kirodotdev/KiroCrew/issues/10661#issuecomment-6052984847) and won't merge an outside pull request for it | This fork's owner, one pull request at a time | "Accepted, but the team builds it." Then the branches here are an offer: to take from, or just to read. The small fixes and PR 1 to 3, 9 and 11 don't depend on this |
| | **Later, in the RFC for phase 2: writing** | | |
| 5 | May a separate copy be a jj workspace? | Yes, where jj answers | It stays a git worktree, as today, with one sentence: "This copy is made with git, so jj doesn't work in it." Without `.git` there's none, as today |
| 6 | May Kiro Crew also remove one? | Yes, after [ten steps](technical-design.md#removing-a-workspace) and a day | It makes them and never deletes one. The card names the command |
| 7 | Does `isolate: "worktree"` keep its name when it makes a jj workspace? | Yes | It gets the name they choose |
| 8 | Does your yes to a project's settings for Claude Code, Codex and the like count in its jj workspaces, as it does in its git worktrees? | Yes, for the same files at the same place. A folder's own hooks and a project's MCP servers are asked about again, as today | Each new copy asks again |
| 9 | May `kirocrew update` move your change onto the new version? Today's update resets the checkout, after asking when there are edits | Yes, after a trial | The small fix stays: the update names jj's commands |
| 10 | Is [`repository_kind`](technical-design.md#what-apps-can-call) the right function for apps, under the right name? Once an app calls it, it has to keep working | Yes | "Make live" goes up without it. Dev Fleet keeps its small fix |

**The RFC also says**

- what changes for someone who uses only git
- how to turn jj's view off
- what jj costs each month: 29 entries under "Breaking changes" in its last six releases, a job that finds out early, and [who reads what it finds](#pr-2-test-with-two-jj-versions)
- how large each part is, what worked in the strict sandbox, and where the case is weak

It can merge as `draft`. Once a maintainer has accepted phase 1, its status becomes `accepted`, with a link to that answer, as [another RFC's did](https://github.com/kirodotdev/KiroCrew/pull/57188) on 22 December. The one for the branch switcher merged as `draft` too, and has waited two months for a decision.

**Upstream proposals that touch this work**

| Proposal | What it says | What it means here |
|---|---|---|
| [Git's control files in Kiro Crew's own checkout](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-sandbox-gateway-checkout-git-seal.md?plain=1#L55-L77), accepted | Agents can't change them. Commits, branches and new worktrees keep working | Stage 4. In that one checkout, a jj command that writes `.git/config`, such as adding a remote, should fail for an agent. That's intended |
| [Branch switcher](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-git-branch-switcher.md?plain=1#L88-L105), draft | Switching from the page is refused while an agent may still change files. It [asks](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-git-branch-switcher.md?plain=1#L373-L376) whether every such button should follow that rule | No pull request here adds such a button. "Ask the agent to undo" only writes a message for the agent. A later button for `jj new` or `jj edit` would have to follow the same rule |
| [Undo an agent's edit from its card in the chat](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-chat-file-revert.md?plain=1#L17-L20), accepted | A button puts back the text from before the edit. It refuses if the file has changed since. It still needs a security review | [PR 5b](#pr-5-git-tab-history-turns-and-undo) adds what that button can't do: files that a shell command changed, and single jj operations. It adds no second button beside it |
| [Clean-up of agents' temporary files](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-agent-temp-reclaim.md?plain=1#L162-L167), draft | A folder that holds a repository is never deleted. It names git only | The [small fix](#before-pr-1-one-list) for scratch folders. The proposal needs one more word |
| [Updates](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-update-architecture.md?plain=1#L233-L240), partly built | A source checkout updates itself only where there is a `.git` | PR 21 |
| [Setup scripts for new worktrees](https://github.com/kirodotdev/KiroCrew/pull/57673), open | A person's consent is tied to git's folder | PR 13a gives a jj workspace the same consent |

## Before PR 1: one list

The small fixes are bugs found on the way. They need none of this design, and 14 of the 25 help people who use only git too. All 25 are built, and 24 of them are on the fork. On 26 December 2026 those 24 changed about 3,200 lines, about 1,000 of them code and 2,000 tests. This is the order for them and for PR 3 and 9: first what deletes work, then what git users meet, then jj. Number 24 and 25 were found last.

- **Two can be open at a time,** because one person can [hold two issues](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/CONTRIBUTING.md?plain=1#L36-L58).
- **The last column** names the ones that have to merge first, because both edit the same lines. If the next one has to wait, the one after it goes first.
- **Someone who didn't write it checks each one.** On 26 December, number 4 and 20 were corrected after such a check.

| # | What it does | Helps | State | Waits for |
|---|---|---|---|---|
| 1 | The hourly clean-up of agents' scratch folders keeps a jj workspace. An open upstream pull request, [#59124](https://github.com/kirodotdev/KiroCrew/pull/59124), reworks the same check, so this one goes first | jj | [`fix/scratch-keeps-jj-workspaces`](https://github.com/oabouelleil/KiroCrew/tree/fix/scratch-keeps-jj-workspaces) | |
| 2 | Installing an app refuses when that would delete a git checkout, or the folder it installs from | git and jj | [`fix/app-install-keeps-checkout`](https://github.com/oabouelleil/KiroCrew/tree/fix/app-install-keeps-checkout) | |
| 3 | A merge conflict shows up in "Changed", and once in the Git tab | git and jj | [`fix/git-conflict-rows`](https://github.com/oabouelleil/KiroCrew/tree/fix/git-conflict-rows) | |
| 4 | The files that jj makes up for a conflict stay out of the Git tab and "Branch changes" | jj | [`fix/jj-conflict-files-in-git-tab`](https://github.com/oabouelleil/KiroCrew/tree/fix/jj-conflict-files-in-git-tab) | 3 |
| 5 | The diff works for a file that was just added to a new repository | git and jj | [`fix/diff-before-first-commit`](https://github.com/oabouelleil/KiroCrew/tree/fix/diff-before-first-commit) | |
| 6 | The in-app guide finds the Git tab | everyone | [`fix/guide-finds-git-tab`](https://github.com/oabouelleil/KiroCrew/tree/fix/guide-finds-git-tab) | |
| 7 | `kirocrew doctor` and About are right on a checkout with no branch | git and jj | [`fix/detached-head-is-no-branch`](https://github.com/oabouelleil/KiroCrew/tree/fix/detached-head-is-no-branch) | |
| 8 | About's message after a failed update check loses its stray ".:" | everyone | [`fix/about-failed-check-sentence`](https://github.com/oabouelleil/KiroCrew/tree/fix/about-failed-check-sentence) | |
| 9 | A Bot is told when it has no copy of its own, so it doesn't commit in yours | git and jj | [`fix/bot-told-when-no-own-copy`](https://github.com/oabouelleil/KiroCrew/tree/fix/bot-told-when-no-own-copy) | |
| 10 | The warning before a remote machine is deleted counts commits on a detached HEAD | git and jj | [`fix/archive-warns-detached-head`](https://github.com/oabouelleil/KiroCrew/tree/fix/archive-warns-detached-head) | |
| 11 | An empty commit no longer passes the work ledger's check | git and jj | [`fix/goal-conductor-empty-commit`](https://github.com/oabouelleil/KiroCrew/tree/fix/goal-conductor-empty-commit) | |
| 12 | The status letters in the Git tab have names for screen readers | everyone | [`fix/git-status-letter-names`](https://github.com/oabouelleil/KiroCrew/tree/fix/git-status-letter-names) | |
| 13 | "Branch changes" compares with the remote's `main` when `origin/HEAD` is missing | git and jj | [`fix/branch-changes-remote-main`](https://github.com/oabouelleil/KiroCrew/tree/fix/branch-changes-remote-main) | 3, 4 |
| 14 | Installing or updating an app refuses when its folder is a jj repository, and doesn't copy a `.jj` folder along. Today the folder is replaced | jj | [`fix/app-update-keeps-jj-repo`](https://github.com/oabouelleil/KiroCrew/tree/fix/app-update-keeps-jj-repo) | 2 |
| 15 | File lists, `@` mentions and search skip `.jj` | jj | [`fix/leave-jj-out-of-file-lists`](https://github.com/oabouelleil/KiroCrew/tree/fix/leave-jj-out-of-file-lists) | 3 |
| 16 | Two of Kiro Crew's own files stay out of your changes | jj | [`fix/jj-ignores-crew-settings`](https://github.com/oabouelleil/KiroCrew/tree/fix/jj-ignores-crew-settings) | |
| 17 | A second jj workspace can't take over the `kirocrew` command | jj | [`fix/launcher-in-second-jj-workspace`](https://github.com/oabouelleil/KiroCrew/tree/fix/launcher-in-second-jj-workspace) | |
| 18 | The Git view of a remote session names the jj repository. Today it offers to create a second one on top | jj | [`fix/remote-git-view-names-jj`](https://github.com/oabouelleil/KiroCrew/tree/fix/remote-git-view-names-jj) | |
| 19 | A folder without a repository says so. Today it says "clean", or marks every line as new | git and jj | [`fix/folder-with-no-repository`](https://github.com/oabouelleil/KiroCrew/tree/fix/folder-with-no-repository) | 3, 5, 13 |
| 20 | `kirocrew update` in a jj checkout names jj's commands. With `.git`, today it asks before it discards your edits, and advises `git stash`, which fails once jj has recorded a new file. Without `.git`, today it says that you're up to date, or gives advice for a pip install. Someone who went back to git keeps today's text, and so does anyone in the middle of a git merge or rebase | jj | [`fix/update-prints-jj-commands`](https://github.com/oabouelleil/KiroCrew/tree/fix/update-prints-jj-commands) | |
| 21 | A jj repository without `.git` counts as a project for saved files and for instructions in parent folders | jj | [`fix/jj-project-root`](https://github.com/oabouelleil/KiroCrew/tree/fix/jj-project-root) | |
| 22 | A lesson for one repository reaches a chat in every folder of it. **One change first:** the nearest `.jj` or `.git` has to win. Now it looks for a `.git` all the way up before it looks for a `.jj` | jj | [`fix/jj-lesson-scope`](https://github.com/oabouelleil/KiroCrew/tree/fix/jj-lesson-scope) | 21 |
| 23 | The Git tab names the commit on a detached HEAD. Today it prints "HEAD" as if that were a branch | git and jj | Built, not on the fork yet | [#17628](https://github.com/kirodotdev/KiroCrew/pull/17628) and [#23102](https://github.com/kirodotdev/KiroCrew/pull/23102), which change that line |
| 24 | The files that jj makes up for a conflict stay out of a remote session's Git view, and out of the count before it's archived | jj | [`fix/remote-git-view-hides-jj-conflict-files`](https://github.com/oabouelleil/KiroCrew/tree/fix/remote-git-view-hides-jj-conflict-files) | 10 |
| 25 | About says why an update stopped, and what to run. Today it offers the same update again, or names `kirocrew update --force`, which discards your work | git and jj | [`fix/about-says-why-update-stopped`](https://github.com/oabouelleil/KiroCrew/tree/fix/about-says-why-update-stopped) | |
| | **Then: jj support that doesn't start jj** | | | |
| 26 | [PR 3](#pr-3-recognise-a-jj-repository-everywhere) | jj | [`feat/recognise-jj-repositories`](https://github.com/oabouelleil/KiroCrew/tree/feat/recognise-jj-repositories) | |
| 27 | [PR 9](#pr-9-chat-labels-waiting-hints-and-commit-counts), the labels | jj | [`feat/jj-command-labels`](https://github.com/oabouelleil/KiroCrew/tree/feat/jj-command-labels) | |
| 28 | PR 9, the waiting hint | jj | [`feat/jj-waiting-hint`](https://github.com/oabouelleil/KiroCrew/tree/feat/jj-waiting-hint) | |
| 29 | PR 9, the commit count | jj | [`feat/jj-commit-counts`](https://github.com/oabouelleil/KiroCrew/tree/feat/jj-commit-counts) | |

- **One more, at any time:** Dev Fleet's Rebase refuses in a worktree that jj uses. It's built, in [the app's own repository](https://github.com/oabouelleil/kirocrew-app-dev-fleet/tree/fix/rebase-refuses-jj-workspace), where nothing has to be claimed.
- **PR 3 waits for none of them.** It edits one line of a spec page that number 3, 13 and 19 edit too. Whichever comes later keeps both sentences.
- **#52949 shares a file with some of these.** Number 3, 4, 5, 13, 15 and 19 edit the same spec page as it does, so each one that merges first can give its author one more conflict to solve.

**Left out on purpose:**

- **Steps lost at the end of a task run,** because someone else has claimed [the upstream issue](https://github.com/kirodotdev/KiroCrew/issues/59237).
- **Where new work starts, and About's update check,** because upstream chose today's behaviour for git. In a jj repository, PR 13, 15, 17 and 21 change them.

## How big, and what depends on what

<!-- sums -->
| Stage | Lines | Of which code |
|---|---|---|
| 1. Show the truth | 5,050 to 15,250 | 1,600 to 4,050 |
| 2. Tell the agents | 700 to 2,450 | 250 to 800 |
| 3. Separate copies | 4,450 to 15,150 | 1,500 to 4,000 |
| 4. Own checkout | 2,500 to 8,600 | 1,000 to 2,650 |
| 5. Other machines | 750 to 3,100 | 300 to 850 |
| Last: the terminal | 100 to 500 | 40 to 140 |
| **All of it** | **13,550 to 45,000** | **4,700 to 12,550** |
| Of that, only for repositories without `.git`, or nearly so: PR 3, 4b, 7, 8, 13a, 18, 19, 20, 22, 23 and 24 | 4,150 to 15,050 | 1,550 to 4,400 |
<!-- /sums -->

The sums are added up first and rounded after, so they can differ a little from the rows below.

**Three sizes to choose from**

| | What it has | Lines |
|---|---|---|
| Only the small fixes | The 25 in [the list](#before-pr-1-one-list) | About 3,200, all built |
| **The smallest useful set** | Those, #52949 with its 1,800 lines, and PR 1 to 4, 9 and 11, in 12 pull requests. The chip, the project list, the chat labels, the Git tab's header and list, and what agents are told are right | 3,650 to 9,900 more |
| All of it | Separate copies, updates, pods, Dev Fleet and other machines too | 13,550 to 45,000 more |

The ranges are wide because hardly any of it is built yet. They rest on six things that were counted:

- **#52949** shows one label. It takes 434 lines of code, 1,290 of tests and 40 of docs and CI.
- **Its four additions** take 127 lines of code and 211 of tests.
- **The October prototype** took 93 lines of code and 224 of tests for the Git tab, without any UI, and 895 lines for Dev Fleet.
- **[The script](checks/README.md)** that makes and removes a copy for the checks has about 560 lines without its cases: about 330 for making one and for the clean-up, about 30 for putting a start back, and about 200 for removing one.
- **A new text on screen costs about 15 lines,** because every language file needs it.
- **The small fixes** have about two lines of tests for each line of code. Nine of them, with the one for Dev Fleet, had a guess first. All their lines came out at 1.8 times that guess, 820 instead of 445. Their code alone came out at 2.3 times, partly because reviews found more cases.

So each guess is: lines of code, plus 1.5 to 2.5 lines of tests for each of them, plus 15 lines for each new text, plus docs. Because the small fixes came out larger than guessed, the upper end of the code is raised by half. With that, an upper end is about twice the middle of its guess. That would have been enough for all lines of the small fixes, and a little short for their code. PR 9 is the first one that is built, and it came out larger than its guess: 970 lines instead of 180 to 800, and 415 of them code instead of 70 to 200. PR 3 came second: its first version had 1,042 new lines, near the top of its 300 to 1,100, and 386 of them code instead of 100 to 300. PR 2 and 25 stayed inside their guesses, with 120 and 142 lines. So the other ranges may be too low as well. **After PR 1 is built, all of it is counted again.**

**What depends on what**

| | Which |
|---|---|
| Every one that starts jj needs it | 1a |
| Others need them too | 1b, 3, 4a, 4b, 4c, 13a, 13b, 13c, 14a, 14b, 16a, 17a, 18, 19a, 19b, 20a, 20b and 21a |
| No other one needs them | 1c, 2, 5 to 12, 15, 16b, 17b, 20c, 21b and 22 to 25 |

That says only what would stop working. It doesn't say what is wanted: the owner of this fork asked for all of it, and by name for a tested minimum version (2), the Git tab (4), the operation log and undo (5), diffs (6 and 8), About and updates (10 and 21), what agents are told and their tools (11), skills (12), copies for sub-agents (13 and 14), code channels (17), pods (18), Dev Fleet (20) and remote sessions (23). So nothing here goes without the owner's word.

**The branches** have the names in the table below. PR 9 has three, because it's three small pull requests. The ones of PR 20 are in the app's repository.

<!-- sizes -->
| PR, and its branch | Lines | Of which code | What the guess rests on | Who needs it | Without it |
|---|---|---|---|---|---|
| 1a. Run jj from one place<br>`feat/jj-runner` | 450 to 1,700 | 170 to 500 | Two of the four additions, the move to a shared place with its tests, and one function that cleans names | Every one that starts jj | Each screen would need a jj runner of its own |
| 1b. Say why jj can't answer, and a setting to turn jj's view off<br>`feat/jj-reasons` | 450 to 1,050 | 60 to 170 | One text for each reason, five short word tips, and one setting | PR 1c, 4a, 13c | The chip stays silent when jj can't answer |
| 1c. Project chip: conflicts, distance and bookmarks<br>`feat/jj-chip` | 250 to 900 | 80 to 200 | One mark, two counts, a narrow layout and one timer | – | The chip can say `main` when you're six changes ahead of it |
| 2. Test with two jj versions<br>`feat/jj-ci-versions` | 40 to 140 | 40 to 120 | The CI step in #52949 has 31 lines. This adds a second version and one scheduled job. Built: 120 lines | – | A new jj release can break things unnoticed |
| 3. Recognise a jj repository everywhere<br>`feat/recognise-jj-repositories` | 300 to 1,100 | 100 to 300 | Five functions with 10 to 25 lines each, and the part of "who moved last" that only reads files. Its first version has 1,042 lines, 386 of them code. The sums still have the guess | PR 1a, 4a, 7, 11, 13a, 18, 19a, 22, 24 | Projects without `.git` stay invisible |
| 4a. Git tab: the top line, and git's list without made-up files<br>`feat/jj-git-tab` | 250 to 900 | 80 to 250 | One read behind a header that exists, and two exclusions in one git command | PR 4b, 5a, 8 | The Git tab keeps naming the wrong commit |
| 4b. Git tab: jj's own list of changed files<br>`feat/jj-changed-files` | 350 to 1,250 | 110 to 300 | October had 93 lines for this on the server, 224 of tests and no UI | PR 4c, 5b, 6, 7, 18, 23, 24 | Without `.git` there's no list of changed files |
| 4c. Git tab: conflicts and rare states<br>`feat/jj-git-tab-conflicts` | 350 to 1,100 | 90 to 250 | One row per conflict, the states of the table in the design, and the function that writes names | PR 5b, 12b, 13c, 14a, 14b, 15 and 17a, because each has a name in a command | A conflict shows as one plain row |
| 5a. Git tab: history<br>`feat/jj-history` | 190 to 750 | 60 to 200 | One list, like the list of commits today | – | Git's list stays, one change too low |
| 5b. Git tab: what each turn did, and undo<br>`feat/jj-turns-and-undo` | 400 to 1,450 | 110 to 350 | Two lists and one button. The rule for an undo was run in 124 cases | – | Files that a shell command changed in a turn aren't listed, and nobody sees jj's operations |
| 6. Git tab: changes since trunk<br>`feat/jj-since-trunk` | 200 to 750 | 60 to 200 | One jj command behind a panel that exists | – | "Branch changes" stays without your current change |
| 7. Files: the tree and "Changed"<br>`feat/jj-files` | 250 to 1,050 | 80 to 250 | Reuses the changed files from PR 4 | – | Files shows none of your edits without `.git` |
| 8. File diffs and "Compare with"<br>`feat/jj-file-diffs` | 350 to 1,400 | 110 to 350 | Two diff routes and one picker | – | An open file has nothing to compare with, without `.git` |
| 9. Chat labels, waiting hints and commit counts<br>`feat/jj-command-labels` `feat/jj-waiting-hint` `feat/jj-commit-counts` | 950 | 400 | Built: 291, 251 and 428 lines | – | Labels stay raw, and jj work counts as zero commits |
| 10. About, doctor and the start warning<br>`feat/jj-about` | 190 to 700 | 50 to 160 | October's About fix took 61 lines. This adds doctor and one warning | – | About and doctor name the commit below yours. Few people see it |
| 11. What agents are told, and a help page<br>`feat/jj-prompts` | 200 to 750 | 60 to 200 | One block of text in a message that exists, the prompts that name git, and one help page | – | Agents keep typing git commands that harm a jj repository |
| 12a. Conductors' checks on a worker's folder<br>`feat/jj-worker-checks` | 140 to 500 | 60 to 200 | Three checks that call git | – | A worker's finished jj work is refused |
| 12b. The pull request skill<br>`feat/jj-pr-skill` | 350 to 1,250 | 140 to 450 | Five scripts that call git, their instructions, and one small `kirocrew` command | – | The skill keeps stopping in a jj repository |
| 13a. Your yes to a project counts in its jj workspaces<br>`feat/jj-project-consent` | 250 to 950 | 90 to 250 | Two lookups that know git worktrees today | PR 13b | Each new copy asks again, and uses the default AWS profile |
| 13b. The shared code that makes a copy<br>`feat/jj-make-copy` | 950 to 2,850 | 350 to 800 | The script in the checks does this in about 360 lines, with putting the start back and the clean-up after a stop. Today's git version is one file of 1,590 lines, with 1,715 of tests | PR 13c, 14a, 19b | None of this stage is possible |
| 13c. Follow-up card: "Start in a separate copy"<br>`feat/jj-follow-up-copy` | 350 to 900 | 70 to 200 | One card with its list of changes, and one notice in the new chat | PR 14a | Follow-ups stay in your own folder, or in a copy without jj |
| 14a. Sub-agents get a copy, and nothing is deleted<br>`feat/jj-sub-agent-copy` | 300 to 1,000 | 90 to 250 | One caller of 13b, and a card that names the changes. The git version has 127 lines | PR 14b to 17 | Isolated sub-agents fail or can't use jj |
| 14b. Remove a copy<br>`feat/jj-remove-copy` | 800 to 2,300 | 250 to 550 | The script in the checks does this in about 200 lines. One text for each step | PR 15 to 17, 19b | Copies pile up until you remove them |
| 15. Bots<br>`feat/jj-bots` | 450 to 1,850 | 170 to 500 | The git version has 767 lines of checks. Most of its questions don't exist in jj | – | Bots share your checkout without `.git` |
| 16a. Task runs: a workspace, and one change for each step<br>`feat/jj-task-runs` | 400 to 1,600 | 150 to 450 | Three of six functions in one file. The git version has 1,237 lines | PR 16b | Task runs edit your own files without `.git` |
| 16b. Task runs: undo a step, and start again<br>`feat/jj-task-run-undo` | 300 to 1,150 | 110 to 300 | The other three | – | A step that failed stays in the run |
| 17a. Slack code channels: a workspace for each<br>`feat/jj-code-channels` | 350 to 1,400 | 130 to 400 | Five of eleven places, about 3,400 lines of git code around them | PR 17b | Nothing gets worse than today |
| 17b. Slack code channels: the Code tab and the notices<br>`feat/jj-code-tab` | 300 to 1,150 | 110 to 300 | The other six | – | Helpers that use jj are missing from the Code tab |
| 18. Pods and the build stamp<br>`feat/jj-pods` | 300 to 1,100 | 100 to 300 | One lookup and one stamp, each in two places | PR 19a, 20a | Contributors need `.git` in every workspace |
| 19a. "Make live", and what kind of repository a folder is<br>`feat/jj-make-live` | 180 to 700 | 60 to 180 | One check, and one function for apps that reads files | PR 20a | "Make live" keeps refusing |
| 19b. jj's answers and workspaces for apps<br>`feat/jj-for-apps` | 300 to 1,100 | 110 to 300 | A few questions with fixed fields, run by the gateway, and three calls into the code of PR 13b and 14b | PR 20 | Dev Fleet stays with git |
| 20a. Dev Fleet: the list<br>`feat/jj-list` | 300 to 900 | 150 to 350 | October's version of all three was 895 lines, and it lost work in four ways | PR 20b | The app stays empty without `.git` |
| 20b. Dev Fleet: making and updating<br>`feat/jj-make-and-update` | 350 to 950 | 160 to 400 | As above | PR 20c | Workspaces are made by hand |
| 20c. Dev Fleet: removing<br>`feat/jj-remove` | 300 to 850 | 140 to 350 | As above, with the checks of PR 14b | – | Workspaces are removed by hand |
| 21a. The update check knows a jj checkout<br>`feat/jj-update-check` | 200 to 750 | 60 to 200 | Four places that ask git how far behind you are | PR 21b | The check fails every time |
| 21b. `kirocrew update` with jj<br>`feat/jj-update` | 400 to 1,650 | 140 to 450 | One new path through the updater, a trial before it, and its failures | – | The small fix stays: the update names jj's commands |
| 22. Contributor checks<br>`feat/jj-contributor-checks` | 170 to 600 | 60 to 200 | One helper used by about ten scripts | – | Contributors use a colocated checkout |
| 23. Remote sessions<br>`feat/jj-remote-sessions` | 500 to 2,100 | 190 to 550 | Status, history and diff once more, on the remote side, with checks of its own | – | The small fix stays: a sentence instead of the offer |
| 24. Cloud crews and images<br>`feat/jj-cloud-crews` | 200 to 1,000 | 90 to 300 | One list of files, one question at the launch, and one download in each image | – | Launching stays refused without `.git` |
| 25. Tab completion for jj in the terminal<br>`feat/jj-terminal-completion` | 100 to 500 | 40 to 140 | A list of 46 commands and 77 subcommands, and one more source beside the two that exist. Built: 142 lines | – | No popup after `jj`, as today |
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
| 5,000 or more | 12 | 34 | 26% | 22 days, from 5 hours to 98 days |

- **The open ones aren't in it.** 363 pull requests that forks opened since 30 October are still open. I looked at 20 of them. With those counted in, about two thirds of the ones with 100 to 499 lines have merged so far.
- **The searches:** `repo:kirodotdev/KiroCrew is:pr is:merged label:fork merged:>=2026-10-30` and `repo:kirodotdev/KiroCrew is:pr is:closed is:unmerged label:fork closed:>=2026-10-30`.
- **Someone new gets fewer merged.** For people with one or two pull requests from forks, 72% were merged under 500 lines (104 of 145), 63% from 500 to 1,999 (34 of 54), and 27% above (7 of 26). This fork's owner has one so far.
- **Closed doesn't always mean turned down.** Of the 95 closed ones with 1,000 lines or more, 29 had moved to a maintainer's branch or landed in another way.

## The base: pull request #52949

[This open pull request](https://github.com/kirodotdev/KiroCrew/pull/52949) shows the jj change in the project chip. It finds jj, checks that it's safe to use, runs it in the sandbox and reads the answer. PR 1a builds on exactly that, and every other one that starts jj builds on PR 1a.

- **How it stands on 26 December:** it conflicts with `main`. Its last commit is from 22 December, and 18 of that commit's checks, CI among them, wait until a maintainer approves the run. **What to ask for, in this order:** first its author, for a rebase. Only one file conflicts, `ci.yml`. Then a maintainer, for the approval and for the label for workflow files. A new push needs both again, so the rebase comes first.
- **Does it work as a base?** Yes, on one Linux computer. On upstream main its tests pass with four small additions, on jj 0.47.1 and 0.48.0. A read in the real sandbox took 0.26 to 0.33 seconds, and the limit is 1.
- **The four additions:** a reason when jj gives no answer, more facts about the change, skipping the small wrapper scripts that version managers install, and tests with real second workspaces. They come to 127 lines of code and 211 of tests. They go into PR 1a, 1b and 1c.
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

Nothing here records anything in your repository, and nothing is shown to someone without a `.jj`. In a repository without one, each of these pull requests has to give today's answer, and [four tests](technical-design.md#tests-and-ci) hold that.

In all stages, "today" means upstream's `main` without any of the [small fixes](#before-pr-1-one-list). Where one of them already corrects part of a problem, the line says so. For PR 1 and 2, "today" means `main` with #52949.

### PR 1. Run jj from one place, and the project chip

- **Today:** when jj can't answer, the chip shows nothing, or git's view, and never says why. It can say `main` when you're six changes ahead of it. The code that runs jj sits beside the Git tab's code, where nothing outside the dashboard can use it.
- **After 1a, the runner:** one [function](technical-design.md#finding-and-starting-jj) runs every jj command of Kiro Crew's, except on a remote machine. It sits in a shared place from the start, and gives its [reasons in a fixed order](technical-design.md#what-can-go-wrong), with a short code for each. PR 11 comes right after it and tells agents the reason. 1a also brings one function that cleans every name before it's shown. The one that writes names into commands comes with PR 4c. On screen, nothing changes yet.
- **What 1a joins up with PR 3,** which is in by then. If #52949 merged after PR 3, its chip asks PR 3's rule for [who moved last](technical-design.md#did-git-move-last) from here on, and its second copy of git's search goes.
- **What 1a leaves for later:** it has only what the chip and PR 11 use. The lock, the time limits for writes and the settings that matter only when jj records something come with PR 13b.
- **After 1b, the reasons:** the chip and the top of the project picker say why jj can't answer. There's [one text for each reason](technical-design.md#what-can-go-wrong). That includes the note when [git moved last](technical-design.md#did-git-move-last). Every text with git's view can be closed, and where git moved last it also goes away by itself. A setting turns jj's view off. Then agents are told nothing about jj either, as if there were no `.jj`.
- **Five of jj's words get a tip,** also in 1b. It opens with the mouse, a tap or a key:

  | Word | What the tip says |
  |---|---|
  | jj | "jj (Jujutsu) is a version control tool. It works on the same history as git." |
  | Change | "jj's word for a commit that you can go on editing. Its ID stays the same." |
  | Bookmark | "jj's word for a branch." |
  | Operation | "One step that jj ran here, such as a commit." |
  | jj workspace | "A second folder for the same repository, like a git worktree." |

- **After 1c, the chip:** a mark for a conflict in your change or in one below it, "↑3 ↓3" for how far you are from `trunk()`, and "4 bookmarks" when there are several. The change ID and the bookmark are two fields that look different, and jj's label is drawn at full strength. In a window of up to about 420 px, the agent shows as an icon, jj's icon takes the place of the folder's, and the name is the bookmark, or else the ID. The conflict sign is there at every width. A timer starts jj only when something changed.
- **What the tests for 1a have to show:** each setting that is passed in gives the answer that your own jj gives. Every value that Kiro Crew sets itself still counts when your own settings say something else. And every setting that `jj util config-schema` prints has a decision.
- **What the browser check for 1c has to measure,** in the seven windows of [the rules](#how-they-go-upstream), in English and German, in light and dark:
  - *The states:* the ID alone, with a bookmark, with one of 30 letters, "4 bookmarks", "↑3 ↓3", a conflict, git's view, and a reason.
  - *Width:* from 360 px on, the ID, `fix-login` and "↑3 ↓3" are whole. At 320 px the icon or the conflict sign is there.
  - *Contrast:* at least 4.5 to 1 for the label, and 3 to 1 for the sign and the icons. Today the label has 3.4. At full strength the same colour has 6.8 in light and 5.7 in dark.
  - *Names:* what a screen reader says has every word that is drawn, as in "jj change qpvuntsm, bookmark fix-login, has a conflict". "↑3 ↓3" is "3 changes ahead of main, 3 behind". A switch to git's view is announced, and the focus stays where it is.
  - *Keys and touch:* Tab and Enter, or a tap, open the project picker, with the whole reason at its top. The target is at least 24 by 24 px.
  - *Zoom:* with text at 200%, nothing is cut or covered.
- **Size:** 1a: 450 to 1,700, 1b: 450 to 1,050, 1c: 250 to 900 lines. **Needs:** the base and 3 for 1a, 1a for 1b, and 1b for 1c.
- **Risk:** 1a is code that everything else stands on, so its shape is hard to change later. The chip is small, and two marks may be too many on a phone.
- **If one gets too large:** in 1a, first the move to the shared place, then the rest. In 1b, first the texts, then the setting and the explanations.

### PR 2. Test with two jj versions

- **Today:** #52949 installs one jj version in CI. A change in the next monthly release could break the chip unnoticed.
- **After:** the jj tests run on 0.47.1 and on one newer release. Both are pinned, with a checksum. A missing jj fails the run. A job on a schedule tries jj's newest release. The step that runs that release gets no token and no secret, and a second job opens the issue when something breaks. It can't hold up anyone's pull request.
- **Size:** 40 to 140 lines. It's built, with 120. **Needs:** the base, and a maintainer's label, because it edits a workflow file.
- **Risk:** one more thing to keep up to date.
- **To decide before PR 4a goes up:** who reads the issues that this job opens? That's for this fork's owner to say. I recommend that they do it themselves, and that the RFC says so. If one stays without an answer for two weeks, upstream can switch jj's view off for everyone, by changing the default of PR 1b's setting.

### PR 3. Recognise a jj repository everywhere

- **Today:** without `.git`, a project isn't offered in the project list. Inside another git repository, that one is shown instead.
- **After:** the five places that ask "is this folder in a repository, and where is its top?" also know `.jj`: `find_git_root`, `repo_root`, `_git_toplevel`, `_is_git_repo` and the project list. Each keeps its own way up and looks for one more name on it, no further than today. If #52949 has merged by then, its second copy of git's search goes too.
- **Where git keeps the files, git answers.** A `.jj` without a `.git` can lie in a git repository that [keeps files of its folder](technical-design.md#a-jj-inside-a-git-repository), because it came with a clone or someone tried jj there. That folder stays git's.
- **It brings two more things early,** because they protect people who use git:
  - the part of [who moved last](technical-design.md#did-git-move-last) that only reads files. It begins with question 0: is a git merge, rebase or the like unfinished there? If this part has no answer, the answer is git. It follows a `.git` that is a file, as in a linked worktree or a submodule. #52949's chip asks it from PR 3 on, or from PR 1a on if #52949 merges after PR 3. The small fix for the update and PR 11 use it too.
  - one sentence when a separate copy is made in a jj repository: "This copy is made with git, so jj doesn't work in it." Without `.git`: "No copy was made, because Kiro Crew makes copies with git, and this repository has no `.git`."
- **It names no jj command.** `jj git colocation enable` would give the repository a `.git`. But it moves git's data, and a second workspace that has a `.git` already still looks for it at the old place. git then says "fatal: not a git repository" there, until someone runs `git worktree repair` with that folder in the main one. So only the [help page](#pr-11-what-agents-are-told-and-a-help-page) names the command, together with that.
- **What a check on 26 December found.** The first version, `8a9f3ced5777`, searches further up than git does, hides a git repository that keeps the folder's files, and names the command. The pull request goes up without all three.
- **Size:** 300 to 1,100 lines. Its first version has 1,042. **Needs:** nothing. It doesn't start jj, so it can go upstream before #52949.
- **What it leaves alone:** the Git tab, and everything that makes a copy. They still need git at this point. For a jj repository without `.git` they say that there's no git repository, and none of them uses an outer one any more, unless that one keeps the folder's files. The tab itself doesn't open there before PR 4. If it did, it would ask git, and show the outer repository's files under the inner one's name. The diff of a single file still compares with the outer one until PR 8.
- **Risk:** git users run this code every day. So the answers of today's `main` are recorded first, for each of the five, and in a repository without `.jj` they must stay the same. That's done for a plain repository and for seven other shapes: a linked worktree, a submodule, a worktree of a bare repository, a folder with `.bare` and a `.git` file, an empty `.git` folder inside another repository, `GIT_DIR` set and asked from another folder, and a repository of another account.
- **What the rule is tested with:** the [178 states](checks/README.md) of this design. Among them are a linked worktree, a submodule, a repository where git keeps no log and one with git's newer way to store branches (reftable). Three damaged `.jj` folders come on top, and each has to say git: an empty one, one with only a `.gitignore`, and one whose `.jj/repo` has no store. So do ten git commands that have stopped half way, which [the script doesn't have yet](technical-design.md#did-git-move-last), and each is tried again once the command is finished or aborted.
- **If it gets too large:** first the five places. Then the rule and the sentence.

### PR 4. Git tab: header and changed files

- **Today:** the header says "HEAD", and work that jj has already recorded is called "uncommitted". When the change below yours has a conflict, the list fills with files that jj made up for git: three for each file in the project, and one more. A small fix takes those out. Without `.git` the tab never opens.
- **After 4a, jj's names:** the tab opens in every jj repository. It's still called "Git", because one tab can list several repositories, and the part of a jj one has the tag "jj". It shows the change, its description and the nearest bookmark. Without a description, as right after `jj commit`, it says "No description yet". With `.git`, the list below is still git's, without the made-up files. Without `.git`, it's what jj has recorded, with its time, and the commits and "Branch changes" stay hidden there until PR 5a and 6.
- **After 4b, jj's own list:** your newest edits are there from a [look](technical-design.md#when-kiro-crew-reads), without jj recording them, also without `.git`. New files say "jj doesn't track this yet", and one over jj's limit says "Over 1 MiB, so jj leaves it out". In a merge the list is right, where git's compares with one parent only. The chip uses the same look from then on.
- **After 4c, conflicts and rare states:** conflicts come first, in your change and in those below it, each with what's in conflict. The rare states get [their own texts](technical-design.md#what-can-go-wrong): two versions of one change, two newest operations, an out-of-date folder, a commit that git made. If a command makes edits leave the disk, the text says so before the command.
- **Size:** 4a: 250 to 900, 4b: 350 to 1,250, 4c: 350 to 1,100 lines. **Needs:** 1a, 1b and 3 for 4a, 4a for 4b, and 4b for 4c.
- **First step of 4b:** count how many tries a large look needs in the strict sandbox, where everything starts more slowly. If looks don't work there, the tab [stays at 4a](technical-design.md#if-a-look-fails).
- **What the tests for 4b have to show:** a look copies no new file, also for someone whose own settings say `auto-track = "all()"`. That's why every setting [comes after the subcommand](technical-design.md#settings), and `snapshot.auto-track` last. A file that only your global ignore file names isn't listed as new.
- **What the tests for 4c have to show:** every form in [the table of names](technical-design.md#finding-and-starting-jj) means that one thing, for a bookmark called `a|b` and for a file called `x|login.py`. Each command of the texts does what its text says, on both versions of jj, in the states of [`texts.py` and `two_versions.py`](checks/README.md). No text names `jj converge` where one version of a change sits on top of another. After a conflict in two changes is repaired, both are still there, each with its description.
- **Risk:** two open upstream pull requests [edit the same files](#overlap-with-other-work), and a third is coming.
- **If one gets too large:** in 4b, first the look and the list. Then the chip, new files and submodules. In 4c, first the conflicts, then the rare states.

### PR 5. Git tab: history, turns and undo

- **Today:** the list of commits starts one change too low. If you go back to edit an older change, the later ones vanish from it. Once an agent has run `jj commit`, its edits are gone from "uncommitted". What a turn changed is still there, in two places: [under each reply](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/website/src/components/FileChangeChips.tsx#L619) and in [the Files tab](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/website/src/pages/chat/FilesHomePanel.tsx#L24-L29). Both know only what a tool for writing files wrote, and [not what a shell command changed](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/dashboard/chat_turn/file_changes.py#L344-L346). Nothing shows jj's operations.
- **After 5a, history:** your own list, as `jj log` shows it, with your setting `revsets.log` or else jj's own. `jj config list --include-defaults revsets.log` prints the one that counts. jj's own also shows the work in every separate copy.
- **After 5b, turns and undo:** for each turn, a list with the heading "Changed while the agent worked". It also has the files that a shell command changed, and those in a change that the agent has finished. Your own new files from before the turn are never in it, and never in an undo. Under that, closed until you open it, is the list of operations, with what each one did. From both you can [ask the agent to undo](technical-design.md#undo). The button only writes a message, whose words are in the design: try it first, stop at any of five signs, and wait for your yes.
- **Size:** 5a: 190 to 750 and 5b: 400 to 1,450 lines. **Needs:** 4a for 5a, and 4b and 4c for 5b.
- **Risk:** few people read a list of operations today. So it's closed at first, and starts jj only when it's opened.
- **Why 5b is the last one in this stage:** for most files, Kiro Crew already shows what a turn changed. Upstream has also [accepted a button](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-chat-file-revert.md?plain=1#L17-L20) that takes back one edit. 5b adds what those two can't know. It stays in the plan because this fork's owner asked for it.
- **If 5b gets too large:** first what a turn changed. Then the list of operations.

### PR 6. Git tab: changes since trunk

- **Today:** "Branch changes" leaves out the change you're working on.
- **After:** everything from the place where your work left `trunk()` to your current change. Without a remote, the panel says that there's no main branch to compare with.
- **Size:** 200 to 750 lines. **Needs:** 4b.
- **Risk:** `trunk()` can be set wrong in a repository. The panel names the branch it compares with.
- **Why late:** the list of changed files already shows your current change, so this adds little.

### PR 7. Files: the tree and "Changed"

- **Today:** without `.git`, "Changed" says "Working tree clean" when it isn't. A small fix turns that into "Not a Git repository", which is true but still shows none of your edits.
- **After:** the files and their marks come from jj.
- **Size:** 250 to 1,050 lines. **Needs:** 3 and 4b.
- **Risk:** the tree refreshes every 10 seconds, so it has to follow the rule for [timers](technical-design.md#when-kiro-crew-reads). With `.git`, nothing may get slower than it is today.
- **If it gets too large:** first the tree. Then "Changed".

### PR 8. File diffs and "Compare with"

- **Today:** without `.git`, every line of an open file looks new. The same small fix says instead that there's nothing to compare with. With `.git`, a merge is compared with one parent only.
- **After:** a file is compared with the parent change. In a merge it's compared with both parents merged, [as `jj diff` does it](technical-design.md#what-each-screen-reads). "Compare with" offers the parent and your bookmarks. Typing a jj expression there is left out, because it's for experts.
- **Size:** 350 to 1,400 lines. **Needs:** 4a.
- **Risk:** when the two parents of a merge conflict in a file, the left side has conflict markers in it. The page says: "Both parents changed these lines. The left side shows both."
- **If it gets too large:** first the diff against the parent. Then "Compare with".

### PR 9. Chat labels, waiting hints and commit counts

Three small pull requests that share no code. All three are built, and they go up [before PR 1](#before-pr-1-one-list).

- **Today:** `jj st` shows as a raw command. A chat stuck in an editor that `jj describe` opened gives no hint. The Spend tab counts jj work as zero commits.
- **After:** readable labels, the same hint as for git, and one count for each finished change. A command that discards or publishes work, starts another program or has an option that changes what it does keeps its full text. The count reads the chat's own text and starts nothing, as it does for git.
- **Size:** 950 lines for all three. **Needs:** nothing.
- **Risk:** low. The labels exist twice in the code, and both must change.

### PR 10. About, doctor and the start warning

- **Today:** About says "HEAD" or nothing. `kirocrew doctor` says "not a git checkout", or treats "HEAD" as the name of a branch. A small fix corrects "HEAD", and then both name the commit below yours.
- **After:** both name the bookmark and the change. The warning when Kiro Crew runs from a checkout names the jj commands that change files.
- **Size:** 190 to 700 lines. **Needs:** 1a.
- **Risk:** helps only people who run Kiro Crew from a jj checkout.

## Stage 2: tell the agents

PR 11 goes up right after PR 1a, long before the rest of stage 1.

### PR 11. What agents are told, and a help page

- **Today:** nothing tells an agent that a folder is a jj repository, so it types git commands. Without `.git` these fail. With it, they work behind jj's back. Two prompts even ask for a git rebase: the one for a merge that is blocked, and the one for a Bot's worker.
- **After:** one block of text, in the message that already names the chat's project folder. It's there only in a jj repository, and is written when the chat starts and when its folder changes. It says how jj is used:
  - Start with `jj status` and `jj log`. If you typed a git command that moved `HEAD`, run `jj status`.
  - Finish a piece of work with `jj commit -m "…"`. A correction goes into the change it belongs to, with `jj squash --into <change> -u` or `jj absorb`.
  - Never let an editor open, and never use `-i`. Read differences with `jj diff --git`.
  - Never rewrite a change that isn't yours. Never take back someone else's operation, and never run `jj op restore`.
  - Stale? When you update the folder, edits that jj hasn't recorded leave it. jj keeps them as a second version of the change, and you join the two afterwards. To update it: `jj workspace update-stale`.
  - Two versions of a change? Does one sit on top of the other? `jj log -r 'change_id(<ID>) & (change_id(<ID>)+)::'` shows it. Then never run `jj converge`, because it drops what both have in common. Run `jj squash -u --from "change_id(<ID>) & (change_id(<ID>)+)::" --into "roots(change_id(<ID>) & ::(change_id(<ID>)-))"`.
  - If neither does: `jj converge --no-interactive -r "change_id(<ID>)"`. If that ends with an error: `jj squash -u --from "change_id(<ID>) ~ ::@" --into "change_id(<ID>) & ::@"`. Then look through the change. A line that one side had taken out can be back.
  - A conflict doesn't block you.
  - No bookmark until something is published. Never push what sits on a change that starts with "private:". Move the work first.
- **After an agent's own git command,** prompts [go on naming jj](technical-design.md#a-turn-that-ends-in-git), in a new chat too. If that command isn't finished, such as a rebase that met a conflict, they first say to finish or abort it with git.
- **Where jj can't answer,** the block says why. Where [git moved last](technical-design.md#did-git-move-last), it says to use git. Where [Kiro Crew doesn't start jj](technical-design.md#what-can-go-wrong), or [git leaves something out](technical-design.md#where-git-leaves-something-out), it says to run no jj command at all. Without a `.git` it then says to ask the person.
- **The text for a merge that is blocked** names `jj rebase` where jj answers. The Bot's worker gets a text of its own in PR 15, because until then it works in a git worktree.
- **One help page, "Using Kiro Crew with jj":**
  - *The words,* and what jj doesn't do: git hooks, Git LFS and line endings from `.gitattributes`.
  - *jj's view:* it comes back after a git command with the next edit that jj records, or with `jj new`. Finish or abort a git merge or rebase before that, because `jj new` deletes what git still has to do. How to turn the view off, and how to remove `.jj`. What stays in `.git` then: jj's own names under `refs/jj`, and commits that only `git log --all` shows.
  - *Setting up:* `jj git colocation enable` gives a repository a `.git`. If another workspace has one already, git stops working there. `git worktree repair <that folder>` in the main folder brings it back. Old settings inside `.jj`. Changes without an author. `git.sign-on-push = true` signs what you push.
  - *Separate copies:* how to take work over. `jj new <the last change>` then brings it into your folder. Your unfinished files leave the folder with that, and `jj edit` with the ID of your change brings them back. How to remove a copy. Leave a row that starts with "private:" alone while its copy is in use. After a fetch, `jj rebase -b @ -o 'trunk()'` leaves the copies alone, and `jj rebase -s 'roots(trunk()..mutable())' -o 'trunk()'` puts them out of date.
  - *Two versions of a change:* first the check for one on top of the other, with its command, and why `jj converge` is wrong there. Otherwise the two commands. `-u` keeps the description from your side. After the second one, look through the change, because a line that one side had taken out can be back. If the two have different descriptions, `jj describe -r "change_id(<ID>)" -m "…"` comes first. It gives both the same one, and then `jj converge` can join them.
  - *A conflict in an older change:* `jj new <that change>`, repair the file, `jj squash -u`, then `jj edit <your change>`. One change at a time, the lowest first.
  - *A teammate who uses jj:* [what you get from them](README.md#what-changes-if-you-use-only-git). A branch that they didn't name is called `push-` and an ID.
  - *Cleaning up:* `jj util gc`, then `jj debug reindex`.
- **What stays:** the descriptions of tools and the schedule templates. In a git repository, every prompt is the same as today, letter by letter, and a test compares them.
- **Size:** 200 to 750 lines. **Needs:** 1a, because the text has to know whether jj can answer here, and 3.
- **First step:** give the same task to agents with and without the block, a few times. If they do no better with it, it gets shorter.
- **Risk:** every line of it costs tokens in every chat of a jj repository.

### PR 12. The pull request skill and conductors' checks

- **Today:** checks on a worker's folder refuse a jj repository. The skill that prepares a pull request for Kiro Crew stops at "detached HEAD" or "not a git repository".
- **After 12a,** conductors' checks work from the change and its bookmark.
- **After 12b,** the skill does too. It gives `gh` the repository, the branch and, for a stack, [the base](technical-design.md#push) by name. It shows what a push would move before it pushes. It says that jj runs no git hooks, so a pre-push hook of your own doesn't run.
- **Size:** 12a: 140 to 500 and 12b: 350 to 1,250 lines. **Needs:** 1a for both, and 4c for 12b. The skill's scripts can't import Kiro Crew's code, so 12b also brings one small `kirocrew` command that runs a jj read through the runner. It also prints the bookmark's name in the form that a push reads as one name, and the base as a plain name for `gh`.
- **Risk:** the skill's scripts are long, had 94 commits upstream since 30 October, and help only people who work on Kiro Crew itself. So 12b goes upstream only when someone asks.
- **If 12b gets too large:** first what reads. Then the push and the pull request.

## Stage 3: separate copies

**The RFC for phase 2 must be accepted first,** and a maintainer has to write a new decision. The table under [how they go upstream](#how-they-go-upstream) says why.

### PR 13. Follow-up card: "Start in a separate copy"

- **Today:** with `.git` it makes a git worktree where jj doesn't work, and leaves an extra bookmark. Without `.git` it's refused, and both chats share one folder.
- **After 13a, your yes:** what you agreed to for a project counts in its jj workspaces exactly as it does in a git worktree today. That's your yes to its settings for Claude Code, Codex and the like, for the same files at the same place. Kiro Crew asks again about a folder's own hooks and a project's MCP servers, as it does today. The AWS profile follows only the copies that Kiro Crew made.
- **After 13b, the shared code:** it makes a workspace [in small steps](technical-design.md#making-a-workspace), looks at the result, keeps a record, and [clears up after a stop](technical-design.md#after-a-stop). Before it clears a half-made copy, it walks that folder, and anything that isn't from the start keeps it there. The record alone says which folders may be deleted. So it's kept where agents can't write, in a place that [upstream has already](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/sandbox_leaves.py). With it come the function that [puts a copy's start back](technical-design.md#putting-the-start-back), the lock, the time limits for writes, and the settings that count when jj records something. Two texts are new, and otherwise nobody sees anything of it yet.
- **After 13c, the card:** a jj workspace that starts from `trunk()`. Without a remote it starts from your local `main`, or else from your last finished change, and a notice at the top of the new chat says which. If that is a change that you can still rewrite, the copy has [a start of its own](technical-design.md#making-a-workspace). Then the start is put back after each turn, the agent's first message says how to move its work before a push, and the notice links to the help page for taking the work over. If jj doesn't know your name and email yet, no copy is made, and the text gives both commands. Two rules hold here and for the rest of the stage. Where [jj doesn't answer](technical-design.md#writing), the copy is a git worktree, as today, and the notice says so. And if nothing is finished yet, no copy is made. If someone deletes the copy's folder, the card lists the changes that were made in it, because they're still in the repository. Two texts of today change, because the copy isn't always a git worktree any more: "Create a separate copy of {{path}} and open a new session there", and "The separate copy couldn't be made".
- **Size:** 13a: 250 to 950, 13b: 950 to 2,850, 13c: 350 to 900 lines. **Needs:** 1a, 3 and the RFC for phase 2 for 13a, 13a for 13b, and 1b, 4c and 13b for 13c.
- **What the tests for 13b have to show:** each case of [what was tried](technical-design.md#what-was-tried), and a stop before each change to the disk. Copies are made while three agents run jj beside it. A record that can't be read deletes nothing. And making a copy puts no new file into your change, not even if your own settings say `auto-track = "all()"`, nor one that only your global ignore file names.
- **Why first in this stage:** it's the simplest writer. It deletes nothing except what a try that failed has just made.
- **If 13b gets too large:** first making and looking. Then the clean-up after a stop. Nothing uses the first without the second.

### PR 14. Sub-agents with their own copy

- **Today:** without `.git` the run fails. With it, the copy has no jj.
- **After 14a, a copy, and nothing is deleted:** one jj workspace per run, starting from your last finished change, with [a start of its own](technical-design.md#making-a-workspace). So everyday commands on one side don't stop jj on the other. Three commands of yours still do: `jj abandon` on the copy's "private:" row, `jj rebase -s 'roots(trunk()..mutable())' -o 'trunk()'` after a fetch, and the card's own first command if you changed your work since the copy was made. Each gets a test: after `jj workspace update-stale` and the two commands for two versions, every file of the agent has to be back. After each turn [the start is put back](technical-design.md#putting-the-start-back), so that a fix of the agent's can't stay behind in it. At the end, [the card](technical-design.md#what-can-go-wrong) names every change that was made in the copy, with the list from 13c. First comes the command that puts them on your finished work, and then the one that gives them a branch name. The other way round, a push would publish the "private:" change too. If the agent has rebuilt its history, that change can still be below the work after the first command. The card [checks that](technical-design.md#making-a-workspace) in a trial, and then has one more command between the two.
- **After 14b, the removal:** in [ten steps](technical-design.md#removing-a-workspace), the folder gets another name, is checked there, and is deleted a day later. Any doubt gives it its old name back, and the card says why, with [a text for each step](technical-design.md#what-can-go-wrong) that says what to do. A command in it has the name that jj has for the folder at that moment. The deletion uses upstream's [`remove_leftover`](technical-design.md#removing-a-workspace), which compares the folder with a receipt.
- **Size:** 14a: 300 to 1,000 and 14b: 800 to 2,300 lines. **Needs:** 4c and 13c for 14a, and 4c and 14a for 14b, with a release in between.
- **Risk:** 14b is the first one that deletes folders. It deletes only a folder that it made, renamed and checked itself.
- **If one gets too large:** in 14a, first the copy, with its start put back and the changes named as plain text, and then the card with its two commands. In 14b, first the checks and their texts, and the folder stays. Then the removal.

### PR 15. Bots

- **Today:** without `.git` every Bot works in your own checkout, and nobody is told. A small fix tells the Bot, so that it doesn't commit there. With `.git`, a jj command of yours can move the ground under a running Bot.
- **After:** one jj workspace per Bot, and a bookmark only when it publishes. Kiro Crew hands it that name in the form that jj reads as one name. When no copy can be made, you're told why. The Bot is told that a pre-push hook of yours doesn't run, because jj runs no git hooks.
- **Size:** 450 to 1,850 lines. **Needs:** 4c and 14b.
- **Risk:** Bots live long, so their folders hold more that could be lost.
- **If it gets too large:** first make a Bot's workspace and remove nothing. Then the removal.

### PR 16. Task runs

- **Today:** without `.git` nothing is saved, undone or reviewed between steps, and the run edits your own files. With it, finished steps can be lost if you rewrite a change while it runs.
- **After 16a:** the run has its own workspace, and at least one change for each step. It says at the start that a git pre-commit hook won't run, because jj has none. The changes carry the lines that you let jj add, such as `Signed-off-by`, and they [aren't signed](technical-design.md#settings). At the end, the changes go onto your finished work first. Then comes the same check as in 14a, and then the last change gets the branch name.
- **After 16b:** a step that failed is taken back with `jj abandon`, with all its changes, and a stopped run goes on where it was.
- **Size:** 16a: 400 to 1,600 and 16b: 300 to 1,150 lines. **Needs:** 14b for 16a, and 16a for 16b.
- **Risk:** the most code and the most states. A team that relies on a pre-commit hook loses that check on each step.
- **If one gets too large:** in 16a, first the workspace, then a change for each step. In 16b, first undoing a step, then going on after a stop.

### PR 17. Slack code channels

- **Today:** without `.git` every channel shares your checkout. With it, helpers that use jj are missing from the Code tab.
- **After 17a:** one jj workspace per channel. When it publishes, Kiro Crew hands it the bookmark's name in the form that jj reads as one name, and it says that a pre-push hook of yours doesn't run, because jj runs no git hooks.
- **After 17b:** the Code tab shows one diff for each helper, and the notices name the bookmark or the change.
- **Size:** 17a: 350 to 1,400 and 17b: 300 to 1,150 lines. **Needs:** 4c and 14b for 17a, and 17a for 17b.
- **Risk:** I found nobody who uses jj with code channels. It goes upstream only if someone asks.
- **If one gets too large:** in 17a, first make the workspace and remove nothing, then the removal. In 17b, first the Code tab, then the notices.

## Stage 4: Kiro Crew's own checkout

For people who run Kiro Crew from its source in a jj repository. PR 18, 21a and 22 don't write. PR 19a, 19b, 20 and 21b wait for the RFC for phase 2.

### PR 18. Pods and the build stamp

- **Today:** without `.git`, pods find no checkout, and their check says "current" when the build is old.
- **After:** jj workspaces are found by name. The build stamp stays a git tree ID. jj [gives the commit](technical-design.md#what-each-screen-reads) with your newest edits, and git reads its tree from the store inside `.jj`. New files are copied for that only when a person starts a pod. When a build is only checked, an ordinary look has to do. If that names a new file, the answer is that the build may be old. The skill for working on Kiro Crew's own source can then name jj workspaces.
- **Size:** 300 to 1,100 lines. **Needs:** 1a, 3 and 4b. If 4b stays on the fork, this one brings the look.
- **Risk:** a change with a conflict gives an ID that looks normal, so conflicts are checked first.
- **If it gets too large:** first finding a checkout. Then the stamp.

### PR 19. "Make live", and what apps can ask

- **Today:** without `.git`, a checkout is refused. Apps can't ask what kind of repository a folder is, and an app that starts jj itself would do it without Kiro Crew's checks.
- **After 19a:** a workspace is accepted when the repository's own list names it. Apps get [`repository_kind`](technical-design.md#what-apps-can-call), which reads files and never starts jj.
- **After 19b:** Kiro Crew's gateway answers a few fixed questions for apps, such as "which workspaces are there, and how far behind is each?", with fixed fields. It also makes, updates and removes a workspace for an app, with the code of PR 13b and 14b. An app never passes a jj command.
- **Size:** 19a: 180 to 700 and 19b: 300 to 1,100 lines. **Needs:** 3, 18 and the RFC for phase 2 for 19a. For 19b: 1a, 13b, 14b, and an addition to that RFC.
- **Risk:** what apps can call has to be kept working for years. So 19b goes to review beside a draft of PR 20a, which shows that the questions fit.
- **If 19b gets too large:** first the questions. Then making, updating and removing.

### PR 20. Dev Fleet

- **Today:** without `.git` the page is empty. With it, Rebase rewrites a change behind jj's back, until a small fix.
- **After:** the app lists jj workspaces (20a), makes and updates them (20b), and removes them (20c).
- **Size:** 20a: 300 to 900, 20b: 350 to 950, 20c: 300 to 850 lines, in [the app's own repository](https://github.com/KiroCrewCaptain/kirocrew-app-dev-fleet). **Needs:** 18, 19a and 19b in a release for 20a, 20a for 20b, and 20b for 20c.
- **Risk:** the October prototype for this app lost work in four ways. It's a source of tests, not of code.

What Kiro Crew has to offer before the app can do this:

| For the app to | Kiro Crew needs |
|---|---|
| stop doing harm | Nothing. The app can see `.jj` and refuse Rebase. That's a [small fix](#before-pr-1-one-list) |
| read a jj repository | A call that says what kind of repository a folder is, and the answers of PR 19b. The app reaches Kiro Crew [through one file](https://github.com/KiroCrewCaptain/kirocrew-app-dev-fleet/blob/f8d6b65a298ff488dc2846ec257c628f73eede2c/backend/_host.py#L40), and its own copy of the checks would go out of date |
| use workspaces without `.git` | [Pod names](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/pod/runtime.py#L458-L532) and [the build check](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/pod/provision.py#L416-L477) (PR 18), and ["make live"](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/gateway_cutover/target.py#L266-L274) (PR 19a) |
| make, update and remove workspaces | The calls of PR 19b for that. They use the code of PR 13b and 14b |

The app must still start on an older Kiro Crew. So it checks which calls exist while it runs, and stays with git when the jj ones are missing.

### PR 21. `kirocrew update`

- **Today:** with `.git` it works when you have no edits. With edits, it lists them, asks before it discards them, and advises `git stash`. The check that says how far behind you are fails every time. Without `.git`, a source checkout is taken for a pip install. A small fix gives jj's commands in place of `git stash`, and says what the checkout is.
- **After 21a, the check:** Kiro Crew knows how far a jj checkout is behind, and tells you about a new version.
- **After 21b, the update:** git fetches as it does today. Then jj [takes over](technical-design.md#finding-and-starting-jj) exactly the commit that was fetched, and tries on the side whether your own changes fit on it. If they do, jj moves them there, and the new version runs with your changes in it. If one conflicts, the update stops, as today: "Kiro Crew wasn't updated. Your change `qpvuntsm` 'Start faster' conflicts with the new version in `loop.py`. Nothing was moved, and version 3.6.2 still runs." It also stops if [only git's index](technical-design.md#writing) holds a version of a file: "Kiro Crew wasn't updated. You staged `loop.py` with `git add` and edited it after that. Only git has the staged version, and the update would drop it. To see it:" `git show :loop.py` "If you don't need it, run this, and update again:" `git restore --staged loop.py` If it fails half way: "The update stopped half way. Version 3.6.2 still runs. Your edits are in this folder, in your change `qpvuntsm`." If git left a lock file behind, [the text](technical-design.md#what-can-go-wrong) names the file. The update skill says how to go back: `jj op revert` with the IDs that Kiro Crew noted, tried first. Where [jj doesn't answer](technical-design.md#writing), the update stays git's.
- **Size:** 21a: 200 to 750 and 21b: 400 to 1,650 lines. **Needs:** 1a for 21a. For 21b: 21a, and the RFC for phase 2, because it moves your working copy.
- **What the tests for 21b have to show:** the update puts no new file into your change, not even if your own settings say `auto-track = "all()"`. A staged version that you have edited since stops it before anything moves.
- **Risk:** an update that fails half way must leave a running Kiro Crew.
- **If 21b gets too large:** first the update. Then the way back, with the skill's text.

### PR 22. Contributor checks

- **Today:** without `.git`, the local gate and the checks against `main` stop.
- **After:** they work, and the guide has the jj commands.
- **Size:** 170 to 600 lines. **Needs:** 1a and 3.
- **Risk:** helps only contributors who use jj.

## Stage 5: other machines

They have the fewest users, and I couldn't try either of them on a real remote machine. Both go upstream only when someone asks.

### PR 23. Remote sessions

- **Today:** without `.git`, the page offers to create a second repository on top of yours, until a small fix. Nothing warns about unpushed changes before a workspace is deleted. With `.git`, another small fix adds that warning.
- **After:** the same view as at home, or a sentence that says why not, and the warning in both cases. On a second computer of your own, which you connect to Kiro Crew, agents can use one trusted jj. The list of what they may read there isn't one of the closed sandbox files.
- **Size:** 500 to 2,100 lines. **Needs:** 4b.
- **To settle first:** Kiro Crew's rule is that its own jj runs only in a sandbox. What takes its place on a remote machine has to be agreed before this is built.
- **It can't use the runner of PR 1a.** The program on the remote side is [one file that needs only Python 3.9](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/remote_session/workspace_tools.py#L1-L6), so it can't import Kiro Crew's code. It carries [a short list of its own](technical-design.md#finding-and-starting-jj): checks, the rule for names, and the place for every setting. A test gives both the same repositories and compares the answers.
- **Risk:** the remote machine needs a jj, and most won't have one.
- **If it gets too large:** first the warning. Then the view.

### PR 24. Cloud crews and images

- **Today:** without `.git`, launching from a checkout is always refused. With it, a new file can be missing, or a conflict packed, without a word. Agents in the cloud have no jj.
- **After:** the files to pack come from jj. New files that jj doesn't have yet are named at the launch, and you choose. A conflict or a missing file stops it. The images carry one pinned jj.
- **Size:** 200 to 1,000 lines. **Needs:** 1a, 3 and 4b. If 4b stays on the fork, this one brings the look.
- **Risk:** one more program to keep up to date in every image.

## Last: the terminal

### PR 25. Tab completion for jj in the terminal

- **Today:** while you type after `git`, a popup in Kiro Crew's terminal offers git's subcommands, and Tab takes one. After `jj` there's no popup. Tab then goes to your own shell, which knows jj only if you have set that up.
- **After:** the popup offers jj's subcommands, and after `jj git` or `jj bookmark` the ones below it. They come from a fixed list in Kiro Crew: 46 commands and 77 subcommands, some of them two levels down, as in `jj git remote add`. No jj starts on a key press. For options, bookmarks and changes the popup stays closed, so Tab still reaches your shell. It doesn't offer git's options either, because [asking git for them could run an alias](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/dashboard/terminal_commands.py#L118-L121). A test compares the list with `jj help` on both versions. Today both have the same commands.
- **Size:** 100 to 500 lines. It's built, with 142. **Needs:** nothing. It doesn't start jj, so it could also go early, as PR 3 and 9 do.
- **Why last:** it's a convenience. Nothing false is shown without it, and you can run jj in the terminal today. So it goes upstream only when someone asks.
- **Risk:** a new jj can bring a subcommand that the list doesn't have. Then the popup doesn't offer it, and the test says so. It doesn't know your own aliases either.

## Overlap with other work

- **Someone else's #52949:** see [above](#the-base-pull-request-52949).
- **Open upstream changes to the Git tab:** [#17628](https://github.com/kirodotdev/KiroCrew/pull/17628), [#23102](https://github.com/kirodotdev/KiroCrew/pull/23102), and a fix that is coming for [#54704](https://github.com/kirodotdev/KiroCrew/issues/54704). PR 4 waits for whichever is close to merging.
- **Upstream proposals:** see [above](#what-the-rfc-asks).
- **The multi-harness work on the owner's fork.** Its branches edit some of the same files: the chat composer, 13 translation files, the sub-agent spec, the dashboard spec and the settings baseline. The two don't change the same behaviour. To keep conflicts small, this stack is built on upstream `main` and never on a multi-harness branch, adds its own translation keys and writes its own spec sections.
