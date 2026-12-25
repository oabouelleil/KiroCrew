# Native Jujutsu (jj) support in Kiro Crew

> Working notes on a personal fork. This is not an official Kiro Crew document, and the maintainers have not agreed to anything here.

**Status on 25 December 2026:** the research is nearly done, and the design is being written here now. Nothing is built yet. This page is updated as the work moves.

[Jujutsu](https://github.com/jj-vcs/jj), or jj, is a version control tool that can store its history in a git repository. When jj and git share one folder, jj calls the repository *colocated*.

## Goal

In a jj repository, everything Kiro Crew does with version control should use jj and jj's own ideas: changes, bookmarks, workspaces, conflicts, the operation log and undo. The wording in the UI should match. It should work whether or not the repository is colocated, and in secondary workspaces. People who use git should see no change.

## Progress

| Step | State |
|---|---|
| 1. Review of the plan | Done |
| 2. Research | Nearly done: the list of backend places is still coming |
| 3. Design, and how to split it into pull requests | Being written |
| 4. Reviewers look for holes in the design | Not started |
| 5. Draft issues, and the proposal (RFC) that upstream asks for on large changes | Not started |
| 6. Build the base branch, then the branches stacked on it, on this fork | Not started |
| 7. Independent review of the built code, and browser checks | Not started |
| 8. Pull request descriptions. They go upstream one at a time | Not started |

## What is known so far

Checked on 25 December 2026.

- **Kiro Crew has no jj support today.** On [upstream main at `169aeb7bd7`](https://github.com/kirodotdev/KiroCrew/tree/169aeb7bd72cfd7fce5a00320419fd12e42b9cb3), the only mention of jj is a comment in one test.
- **A prototype from October exists** on the [`omar/jj-support` branch](https://github.com/oabouelleil/KiroCrew/tree/omar/jj-support). It covers the Git tab, the About page and the Dev Fleet app. It needs a colocated repository, and it is built on a version of main from mid-November.
- **Dev Fleet is no longer part of Kiro Crew itself.** It is now [an app in its own repository](https://github.com/KiroCrewCaptain/kirocrew-app-dev-fleet), so its jj support belongs there.
- **Someone else has an open pull request for part of this:** [show the jj change in the project chip](https://github.com/kirodotdev/KiroCrew/pull/52949). How this work fits with it is one of the first things to settle.

## What the research covers

1. The October commits: which are still needed, partly shipped or obsolete.
2. Every place the backend uses version control.
3. Every place the UI shows it, including translations.
4. How the git safety rules should apply to jj.
5. jj itself: how versions from 0.45 to the latest release behave, how jj fails, and how other tools support it.
6. The upstream project: issues, pull requests, past decisions and contribution rules.

## What the plan review changed

- **The branches are no longer separate.** They all need the same code to find and run jj, so that code goes in one base branch and the others build on it.
- **New safety rules no longer have to come first.** Kiro Crew's push check already treats `jj git push` as a push, so nothing has to wait for new rules. That includes features that write.
- **Every check must prove that jj ran.** In a colocated repository, git's answer can look right even when jj never ran. The main test repository will have no git folder beside it.
- **Undo takes back only Kiro Crew's own operation.** Restoring a whole repository to an earlier point can drop work that was finished in another workspace.
- **Proposals come before code.** The draft issues and the RFC move ahead of the build, because [upstream wants large changes discussed first](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/CONTRIBUTING.md).
- **Reviewers see the built code,** not only the design.

## Working assumptions

These are starting points. The research may change them.

- **One small base branch comes first.** It finds jj, checks that it can be trusted, runs it, and adds one visible feature. The plan is to build it on the [open pull request](https://github.com/kirodotdev/KiroCrew/pull/52949) and keep its author's commits, not to compete with it.
- **The branches are stacked on this fork, but they go upstream one pull request at a time.** Upstream [doesn't review a fork's pull request](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/ci/ci-and-reviews.md?plain=1#L6585-L6588) that is based on anything but `main`. So each one opens only after the one below it has merged.
- **No feature waits for new safety rules.** Features that only read come first because they are smaller and carry less risk. Features that write come later, because some of them change a promise Kiro Crew makes, and those need an accepted proposal (RFC) first.
- **A colocated repository is not required.** The prototype needed one. That limit goes.
- **Dev Fleet's part goes to the Dev Fleet repository.** It needs a change in Kiro Crew first.

## Decisions

None yet. Each one will say what was chosen, why, and what was rejected.

## Least sure of

- How much of this the maintainers will want, and in what order.
- What to show where jj can't run. The current idea is to show git's answer in a colocated repository, and to say so on screen.
- Which operations truly need git. Each one will be listed with its reason.
- Which jj version to require as a minimum.

## Objections and answers

None yet. Reviewers with different points of view will challenge the design once it exists. Each objection will be listed here with its answer, and the design's diagrams will be added to this page.
