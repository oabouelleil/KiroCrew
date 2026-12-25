# Native Jujutsu (jj) support in Kiro Crew

> Working notes on a personal fork. This is not an official Kiro Crew document, and the maintainers have not agreed to anything here.

**Status on 25 December 2026:** research is starting. There is no design and no new code yet. This page is updated as the work moves.

[Jujutsu](https://github.com/jj-vcs/jj), or jj, is a version control tool that can store its history in a git repository. When jj and git share one folder, jj calls the repository *colocated*.

## Goal

In a jj repository, everything Kiro Crew does with version control should use jj and jj's own ideas: changes, bookmarks, workspaces, conflicts, the operation log and undo. The wording in the UI should match. It should work whether or not the repository is colocated, and in secondary workspaces. People who use git should see no change.

## Progress

| Step | State |
|---|---|
| 1. Research | Starting |
| 2. Design, and how to split it into pull requests | Not started |
| 3. Reviewers look for holes in the design | Not started |
| 4. Build, one branch per pull request | Not started |
| 5. Independent review and browser checks | Not started |
| 6. Draft issues and pull request descriptions | Not started |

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
4. Every git safety rule, and every jj command that could get around it.
5. jj itself: how versions from 0.45 to the latest release behave, how jj fails, and how other tools support it.
6. The upstream project: issues, pull requests, past decisions and contribution rules.

## Working assumptions

These are starting points. The research may change them.

- **Safety rules come before features.** Kiro Crew limits what an agent can do with `git push` and git history. jj must not become a way around those limits.
- **A colocated repository is not required.** The prototype needed one. That limit goes.
- **Dev Fleet's part goes to the Dev Fleet repository.**
- **Each pull request stands on its own,** on the latest upstream main.

## Decisions

None yet. Each one will say what was chosen, why, and what was rejected.

## Least sure of

- How much of this the maintainers will want, and in what order.
- Which operations truly need git. Each one will be listed with its reason.
- Which jj version to require as a minimum.

## Objections and answers

None yet. Reviewers with different points of view will challenge the design once it exists. Each objection will be listed here with its answer, and the design's diagrams will be added to this page.
