# Pull request plan

[Back to the summary](README.md)

24 pull requests on top of an open one, plus separate small fixes. Each is useful if the next one never comes. The size of each is [a guess with a stated basis](#how-big-and-what-can-be-dropped).

- [How they go upstream](#how-they-go-upstream)
- [How big, and what can be dropped](#how-big-and-what-can-be-dropped)
- [The base](#the-base-pull-request-52949)
- [Stage 1: show the truth](#stage-1-show-the-truth) · [Stage 2: tell the agents](#stage-2-tell-the-agents) · [Stage 3: separate copies](#stage-3-separate-copies) · [Stage 4: Kiro Crew's own checkout](#stage-4-kiro-crews-own-checkout) · [Stage 5: other machines](#stage-5-other-machines)
- [What the issue asks](#what-the-issue-asks) · [What the RFC has to settle](#what-the-rfc-has-to-settle)
- [Small fixes](#small-fixes-outside-this-plan)
- [Overlap with other work](#overlap-with-other-work)

## How they go upstream

**The order**

1. **The small fixes,** two at a time. They wait for nothing.
2. **One issue about jj support,** before any code for it. [Two questions](#what-the-issue-asks) in it decide whether stage 1 can go ahead.
3. **The proposal (RFC) for everything that writes.** It's a pull request with only text. It opens early, so that the answer can be there when stage 2 ends. RFCs from forks are slow: the ones that merged took 2 to 34 days, and most are still open. **Before it opens, one test has to pass:** in the strict sandbox, jj makes a commit, and makes and removes a workspace. Nobody has tried that yet, and if it fails, stage 3 needs another way to run jj.
4. **The pull requests that only read jj.** They don't wait for the RFC. PR 3, 9 and 11 don't start jj at all, so they can go before [#52949](#the-base-pull-request-52949) is settled. The others wait for it.
5. **Two refusals that stop harm,** together with stage 1: the first parts of [PR 21](#pr-21-kirocrew-update) and [PR 23](#pr-23-remote-sessions), about 100 lines for both. They only say no, so they need no RFC.
6. **The ones that write,** once the RFC is accepted.

**The rules**

- **One at a time.** Upstream [doesn't review a fork's pull request](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/ci/ci-and-reviews.md?plain=1#L6585-L6588) that is based on anything but `main`. So the branches are stacked on the fork, and each one opens upstream only after the one below it has merged.
- **As small as they can be while still complete.** Of the pull requests from forks that were closed since 30 October, upstream merged 84% of those with 100 to 499 lines, 68% of those with 1,000 to 1,999, and 26% of those with 5,000 or more ([how that was counted](#merge-rates)). Eleven of these could pass 1,000 lines. Each of those has a line below that says how to split it.
- **Complete.** Each one carries its tests, its spec change, its help page and all 12 translations. A new view also joins the test that every view masks secrets.
- **Answered quickly.** When an author has been quiet for a few days, a maintainer often [carries the work on](https://github.com/kirodotdev/KiroCrew/pull/31662#issuecomment-6798769041). Quiet drafts are [closed after 14 days](https://github.com/kirodotdev/KiroCrew/pull/17094#issuecomment-6452414461).
- **All of it is built and tested on the owner's forks,** with one branch for each pull request. The pause is about what is sent upstream. After stage 2 the maintainers decide, and they may turn down the rest. Then stages 3 to 5, between 6,000 and 15,500 lines, stay on the forks, and someone has to fit them to every new version of Kiro Crew.

**Who has to agree**

| What it takes | Which |
|---|---|
| An issue and a normal review | The small fixes, everything that only reads jj or changes text (PR 1 to 12, 18 and 22), and the two early refusals |
| A maintainer agrees to [where it goes on screen](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/builtin_skills/kirocrew-dev/kirocrew-prepare-pr/references/preflight-checks.md?plain=1#L6) | PR 1 and 4 to 8 |
| A maintainer's [label for workflow files](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/.github/workflows/fork-workflow-guard.yml#L222), again after each push | PR 2 |
| An [accepted RFC](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/CONTRIBUTING.md?plain=1#L302-L322) | PR 13 to 17 and 21, and the part of 20 that makes, updates or removes workspaces |
| A new decision, [written by a maintainer](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/README.md?plain=1#L30-L32) | Stage 3. Today's decision says that an isolated copy [is a git worktree](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/2026-11-13-an-isolated-spawn-run-worker-gets-a-detached-worktree-beside-the-repository.md?plain=1#L8-L9) |
| Ask first | PR 19, because apps will rely on its three new names. PR 23 and 24, because few people need them |

None of them adds an approval card, because only [the upstream owner adds those](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/2026-12-22-only-the-owner-adds-an-approval-card.md?plain=1#L8). None of them edits the sandbox's own files, which are [closed to forks](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/ci/ci-and-reviews.md?plain=1#L5829-L5831).

## How big, and what can be dropped

<!-- sums -->
| Stage | Lines | Of which code |
|---|---|---|
| 1. Show the truth | 3,000 to 7,750 | 950 to 1,900 |
| 2. Tell the agents | 850 to 1,950 | 300 to 600 |
| 3. Separate copies | 3,050 to 8,100 | 1,100 to 2,150 |
| 4. Own checkout | 2,300 to 5,500 | 900 to 1,700 |
| 5. Other machines | 650 to 1,900 | 250 to 500 |
| **All 24** | **9,900 to 25,250** | **3,500 to 6,900** |
<!-- /sums -->

The sums are added up first and rounded after, so they can differ a little from the rows below.

The ranges are wide because nothing is built yet. They rest on four things that were counted:

- **#52949** shows one label. It takes 434 lines of code, 1,290 of tests and 40 of docs and CI.
- **Its four additions** take 127 lines of code and 211 of tests.
- **The October prototype** took 93 lines of code and 224 of tests for the Git tab, without any UI, and 895 lines for Dev Fleet.
- **A new text on screen costs about 15 lines,** because every language file needs it.

So each guess is: lines of code, plus 1.5 to 2.5 lines of tests for each of them, plus 15 lines for each new text, plus docs. #52949 has 3 lines of tests for each line of code, because it's the part that starts a program.

**The smallest useful set** is #52949, the [small fixes](#small-fixes-outside-this-plan), and PR 1, 3 and 4: 1,350 to 3,200 lines for those three. It stops the false statements in the chip, the Git tab and Files. 16 of the 24 can be dropped without breaking another one.

<!-- sizes -->
| PR | Lines | Of which code | What the guess rests on | Can it be dropped? | Without it |
|---|---|---|---|---|---|
| 1. Project chip: say why, and warn | 400 to 900 | 90 to 180 | The four additions took 338 lines. About 14 new texts at 15 lines each | No. PR 4 needs it | The chip stays silent when jj can't answer |
| 2. Test with the oldest and the newest jj | 30 to 90 | 30 to 70 | The CI step in #52949 has 31 lines | **Yes** | A new jj release can break things unnoticed |
| 3. Recognise a jj repository everywhere | 200 to 550 | 80 to 150 | Six places with 10 to 25 lines each | No. PR 4, 7, 11, 13, 18, 22, 24 need it | Projects without `.git` stay invisible |
| 4. Git tab: header and changed files | 700 to 1,750 | 220 to 420 | October had 93 lines for this on the server, 224 of tests and no UI | No. PR 5 to 8, 23 need it | The Git tab keeps naming the wrong commit |
| 5. Git tab: history and operations | 400 to 1,100 | 120 to 260 | Two lists and one button, each like the list of commits today | **Yes** | Git's list stays, one change too low |
| 6. Git tab: changes since trunk | 190 to 550 | 60 to 130 | One jj command behind a panel that exists | **Yes** | "Branch changes" stays without your current change |
| 7. Files: the tree and "Changed" | 250 to 700 | 80 to 180 | Reuses the changed files from PR 4 | **Yes** | Files shows none of your edits without `.git` |
| 8. File diffs and "Compare with" | 350 to 1,000 | 110 to 240 | Two diff routes and one picker | **Yes** | An open file has nothing to compare with, without `.git` |
| 9. Chat labels, waiting hints and commit counts | 180 to 550 | 70 to 140 | Entries in three tables, two of which exist twice | **Yes** | Labels stay raw. Nothing false is shown |
| 10. About, doctor and the start warning | 250 to 650 | 70 to 150 | October's About fix took 61 lines. This adds doctor and one warning | No. PR 21 needs it | About and doctor name the commit below yours. Few people see it |
| 11. Prompts, tool texts and help | 400 to 850 | 120 to 220 | Ten texts, 13 schedule templates in every language, one help page | **Yes** | Agents keep getting git commands |
| 12. The pull request skill and conductors' checks | 450 to 1,100 | 180 to 380 | Six scripts that call git, their instructions, and one small `kirocrew` command | **Yes** | The skill keeps stopping in a jj repository |
| 13. Follow-up card: "Start in a separate copy" | 850 to 2,250 | 320 to 600 | Brings the shared code for workspaces. Today's git version is one file of 1,590 lines, with 1,715 of tests | No. PR 14 needs it | None of this stage is possible |
| 14. Sub-agents with their own copy | 400 to 1,000 | 130 to 260 | Mostly the checks before a removal. The git version has 127 lines and about 1,000 of tests | No. PR 15 to 17 need it | Isolated sub-agents fail or can't use jj |
| 15. Bots | 450 to 1,250 | 170 to 340 | The git version has 767 lines of checks. Most of its questions don't exist in jj | **Yes** | Bots share your checkout without `.git` |
| 16. Task runs | 700 to 1,850 | 260 to 500 | Six functions in one file. The git version has 1,237 lines | **Yes** | Task runs edit your own files without `.git` |
| 17. Slack code channels | 650 to 1,700 | 240 to 460 | Nine places, about 3,400 lines of git code around them | **Yes** | Nothing gets worse than today |
| 18. Pods and the build stamp | 300 to 750 | 100 to 200 | One lookup and one stamp, each in two places | No. PR 19 needs it | Contributors need `.git` in every workspace |
| 19. "Make live", and three new names for apps | 400 to 1,050 | 130 to 260 | Three new names, each with a reference entry and level bookkeeping | No. PR 20 needs it | "Make live" keeps refusing |
| 20. Dev Fleet | 950 to 1,800 | 450 to 700 | October's version was 895 lines, and it lost work in four ways | **Yes** | The app stays empty without `.git` |
| 21. `kirocrew update` | 550 to 1,500 | 180 to 380 | One new path through the updater, and its failures | **Yes** | The early part stays: a jj checkout is refused, about 60 lines |
| 22. Contributor checks | 170 to 450 | 60 to 140 | One helper used by about ten scripts | **Yes** | Contributors use a colocated checkout |
| 23. Remote sessions | 450 to 1,200 | 160 to 320 | Status, history and diff once more, on the remote side | **Yes** | The early part stays: one sentence instead of the offer, about 40 lines |
| 24. Cloud crews and images | 200 to 650 | 90 to 200 | One list of files, and one download in each image | **Yes** | Launching stays refused without `.git` |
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

[This open pull request](https://github.com/kirodotdev/KiroCrew/pull/52949) shows the jj change in the project chip. It finds jj, checks that it's safe to use, runs it in the sandbox and reads the answer. Every pull request here except 3, 9 and 11 needs exactly that.

- **Does it work as a base?** Yes, on one Linux computer. On upstream main its tests pass with four small additions, on jj 0.47.1 and 0.48.0. A read in the real sandbox took 0.26 to 0.33 seconds, and the limit is 1.5.
- **The four additions:** a reason when jj gives no answer, more facts about the change, skipping the small wrapper scripts that version managers install, and tests with real second workspaces. They come to 127 lines of code and 211 of tests. They go into PR 1.
- **Why not start over?** Reviewers have been through 13 versions of it and raised 17 blocking findings. A second pull request for the same thing would start that again and [stall both](https://github.com/kirodotdev/KiroCrew/pull/23102#issuecomment-6962992842).

What happens next depends on how it ends:

| If #52949 | Then |
|---|---|
| **merges** | This stack moves onto `main` and uses its file. Nothing is copied |
| **is carried on by a maintainer** | The same, once their pull request has merged. Nothing opens beside it |
| **stalls:** no word from its author or a maintainer for 14 days, so from 5 January 2027 | The owner of this fork asks there who should finish it, and takes over only after a yes. Its six commits are carried over as they are. Every new commit [names its author as co-author](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/CONTRIBUTING.md?plain=1#L350-L354) |
| **is closed without merging** | First, why? If it was the process, take over as above, from three days after the close. If it was jj itself, stop, and put that question in the RFC |

Until then this stack sits on top of it, on the owner's forks only. Upstream asks that pull requests which need the same new code [share one owner and carry no copy](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/AGENTS.md?plain=1#L358-L362).

What its reviewers asked for is a [checklist in the technical design](technical-design.md#what-reviewers-asked-for). Five notes are still open. None of them blocks it, and PR 1 and PR 3 close them.

## Stage 1: show the truth

No RFC needed, because nothing here writes, and git users see no change apart from a few texts. The [issue](#what-the-issue-asks) comes first.

In all stages, "today" means upstream's `main` without any of the [small fixes](#small-fixes-outside-this-plan). Where one of them already corrects part of a problem, the line says so. For PR 1 and 2, "today" means `main` with #52949.

### PR 1. Project chip: say why, and warn

- **Today:** when jj can't answer, the chip shows nothing, or git's view, and never says why. After a fetch the bookmark disappears from it.
- **After:** a short reason for each case, a mark for a conflict, and how far you are from `trunk()` when no bookmark is near. It notices when git moved last. The change ID and the bookmark are two fields that look different, and a timer starts jj only when something changed.
- **Size:** 400 to 900 lines. **Needs:** the base.
- **Risk:** the chip is small. Two marks may be too many on a phone.

### PR 2. Test with the oldest and the newest jj

- **Today:** #52949 installs one jj version in CI. A change in the next monthly release could break the chip unnoticed.
- **After:** the jj tests run on 0.47.1 and on the newest release. A missing jj fails the run.
- **Size:** 30 to 90 lines. **Needs:** the base, and a maintainer's label, because it edits a workflow file.
- **Risk:** one more thing for maintainers to keep up to date.

### PR 3. Recognise a jj repository everywhere

- **Today:** without `.git`, a project isn't offered in the project list, and a saved lesson counts only for the subfolder you're in. Inside another git repository, that one is shown instead.
- **After:** one rule for all of them: the nearest `.jj` or `.git`. If #52949 has merged by then, its second copy of git's search goes too.
- **Size:** 200 to 550 lines. **Needs:** nothing. It doesn't start jj, so it can go upstream before #52949 is settled.
- **Risk:** git users run this code every day. In a plain git repository, each of the six places must still give today's answer, and a test checks that.

### PR 4. Git tab: header and changed files

- **Today:** the header says "HEAD", and work that jj has already recorded is called "uncommitted". One conflict in the parent change turned 19 of 22 rows into file names that jj made up for git. Without `.git` the tab never opens.
- **After:** the tab is called "jj" in a jj repository. It shows the change, its description, the nearest bookmark and the changed files, with conflicts first. Your newest edits are there too, without jj recording them, and so is the time of the last [look](technical-design.md#when-kiro-crew-reads). The chip uses the same look from then on.
- **Size:** 700 to 1,750 lines. **Needs:** 1 and 3.
- **First step:** try a look in the strict sandbox, where only a read has been tried. If it fails there, the page can show only what jj has recorded.
- **Risk:** two open upstream pull requests [edit the same files](#overlap-with-other-work), and a third is coming.
- **If it gets too large:** conflicts and rare states can follow in a second one.

### PR 5. Git tab: history and operations

- **Today:** the list of commits starts one change too low. If you go back to edit an older change, the later ones vanish from it. Nothing shows what jj did.
- **After:** history shows your current change, the later ones above it and the older ones below. Under that, closed until you open it, is the list of operations, with a button that asks the agent to undo one.
- **Size:** 400 to 1,100 lines. **Needs:** 4.
- **Risk:** the list of operations is the weakest piece of this stage. Few people read one. It can be dropped without harm.
- **If it gets too large:** history first. The list of operations second, or never.

### PR 6. Git tab: changes since trunk

- **Today:** "Branch changes" leaves out the change you're working on.
- **After:** everything from `trunk()` to your current change.
- **Size:** 190 to 550 lines. **Needs:** 4.
- **Risk:** `trunk()` can be set wrong in a repository. The panel names the branch it compares with.

### PR 7. Files: the tree and "Changed"

- **Today:** without `.git`, "Changed" says "Working tree clean" when it isn't. A small fix turns that into "Not a Git repository", which is true but still shows none of your edits.
- **After:** the files and their marks come from jj.
- **Size:** 250 to 700 lines. **Needs:** 3 and 4.
- **Risk:** the tree refreshes every 10 seconds, so it has to follow the rule for [timers](technical-design.md#when-kiro-crew-reads). With `.git`, nothing may get slower than it is today.

### PR 8. File diffs and "Compare with"

- **Today:** without `.git`, every line of an open file looks new. The same small fix says instead that there's nothing to compare with. With `.git`, a merge is compared with one parent only.
- **After:** a file is compared with the parent change. "Compare with" offers another change or a bookmark.
- **Size:** 350 to 1,000 lines. **Needs:** 4.
- **Risk:** typing a jj expression into "Compare with" is for experts. Offering only the parent and bookmarks would be enough to start.

### PR 9. Chat labels, waiting hints and commit counts

- **Today:** `jj st` shows as a raw command. A chat stuck in an editor that `jj describe` opened gives no hint. The Spend tab counts jj work as zero commits.
- **After:** readable labels, the same hint as for git, and one count for each finished change.
- **Size:** 180 to 550 lines. **Needs:** nothing.
- **Risk:** low. The labels exist twice in the code, and both must change.

### PR 10. About, doctor and the start warning

- **Today:** About says "HEAD" or nothing. `kirocrew doctor` says "not a git checkout", or treats "HEAD" as the name of a branch. A small fix corrects "HEAD", and then both name the commit below yours.
- **After:** both name the bookmark and the change. The code that runs jj moves to a shared place, because `doctor` isn't part of the dashboard.
- **Size:** 250 to 650 lines. **Needs:** the base.
- **Risk:** helps only people who run Kiro Crew from a jj checkout.

## Stage 2: tell the agents

No RFC needed.

### PR 11. Prompts, tool texts and help

- **Today:** agents are told to use `git worktree`, `git stash` and `git rebase`. Without `.git` these fail. With it, they work behind jj's back.
- **After:** the text names the tool the project uses, and says what never to do in a repository that others share: restore or undo someone else's operation. One new help page: "Using Kiro Crew with jj".
- **Size:** 400 to 850 lines. **Needs:** 3.
- **Risk:** every line in a prompt costs tokens in every chat, also for everyone who doesn't use jj. So the jj text is added only in a jj repository.

### PR 12. The pull request skill and conductors' checks

- **Today:** the skill stops at "detached HEAD" or "not a git repository". Checks on a worker's folder refuse a jj repository.
- **After:** both work from the change and its bookmark, and give `gh` the repository and branch by name.
- **Size:** 450 to 1,100 lines. **Needs:** the base. The scripts can't import Kiro Crew's code, so this also brings one small `kirocrew` command that runs a jj read behind the same checks.
- **Risk:** the skill's scripts are long and change often upstream.
- **If it gets too large:** first the skill. Then the conductors' checks.

## Stage 3: separate copies

**The RFC must be accepted first,** and a maintainer has to write a new decision. The table under [how they go upstream](#how-they-go-upstream) says why.

### PR 13. Follow-up card: "Start in a separate copy"

- **Today:** with `.git` it makes a git worktree where jj doesn't work, and leaves an extra bookmark. Without `.git` it's refused, and both chats share one folder.
- **After:** a jj workspace that starts from `trunk()`. If jj doesn't know your name and email yet, the card says so first, and what to run.
- **Size:** 850 to 2,250 lines, because it brings the shared code that makes and checks a workspace. **Needs:** the base, 3 and the RFC.
- **Why first in this stage:** it's the simplest writer. It never deletes a folder by itself.
- **If it gets too large:** first, your yes to a project's settings and its AWS profile count in every jj workspace. That is useful on its own and needs no RFC. Then the card.

### PR 14. Sub-agents with their own copy

- **Today:** without `.git` the run fails. With it, the copy has no jj.
- **After:** one jj workspace per run, starting from your last finished change. The note at the end names the workspace and its changes.
- **Size:** 400 to 1,000 lines. **Needs:** 13.
- **Risk:** the first one that deletes folders. It follows the [order of checks](technical-design.md#removing-a-workspace), and any doubt keeps the folder.

### PR 15. Bots

- **Today:** without `.git` every Bot works in your own checkout, and nobody is told. A small fix tells the Bot, so that it doesn't commit there. With `.git`, a jj command of yours can move the ground under a running Bot.
- **After:** one jj workspace per Bot, and a bookmark only when it publishes. When no copy can be made, you're told why.
- **Size:** 450 to 1,250 lines. **Needs:** 14.
- **Risk:** Bots live long, so their folders hold more that could be lost.
- **If it gets too large:** first make a Bot's workspace and remove nothing. Then the removal.

### PR 16. Task runs

- **Today:** without `.git` nothing is saved, undone or reviewed between steps, and the run edits your own files. With it, finished steps can be lost if you rewrite a change while it runs.
- **After:** one change per step. A step is taken back with `jj abandon`, and the run says at the start that a git pre-commit hook won't run, because jj has none.
- **Size:** 700 to 1,850 lines. **Needs:** 14.
- **Risk:** the most code and the most states. A team that relies on a pre-commit hook loses that check on each step.
- **If it gets too large:** first the workspace, with one change for each step. Then undoing a step and starting again.

### PR 17. Slack code channels

- **Today:** without `.git` every channel shares your checkout. With it, helpers that use jj are missing from the Code tab.
- **After:** one jj workspace per channel, and one diff for each helper.
- **Size:** 650 to 1,700 lines. **Needs:** 14.
- **Risk:** I found nobody who uses jj with code channels. It goes upstream only if someone asks.
- **If it gets too large:** first the channel's workspace. Then the Code tab and the notices.

## Stage 4: Kiro Crew's own checkout

For people who run Kiro Crew from its source in a jj repository. PR 18 and 22 only read. So does "make live" in PR 19, but one of its new calls lets an app write. PR 21 and part of PR 20 write, so they wait for the RFC.

### PR 18. Pods and the build stamp

- **Today:** without `.git`, pods find no checkout, and their check says "current" when the build is old.
- **After:** jj workspaces are found by name. The build stamp stays a git tree ID, read from the git store inside `.jj`. The skill for working on Kiro Crew's own source can then name jj workspaces.
- **Size:** 300 to 750 lines. **Needs:** the base and 3.
- **Risk:** a change with a conflict gives an ID that looks normal, so conflicts are checked first.

### PR 19. "Make live", and three new names for apps

- **Today:** without `.git`, a checkout is refused. Apps can't ask what kind of repository a folder is.
- **After:** a workspace is accepted when the repository's own list names it. Apps get `repository_kind`, `trusted_jj_bin` and `run_jj_isolated`. Apps that run in a Python of their own get the first two only.
- **Size:** 400 to 1,050 lines. **Needs:** 18. **Ask first.**
- **Risk:** what apps can call has to be kept working for years.
- **If it gets too large:** the three names for apps in one, "make live" in the other.

### PR 20. Dev Fleet

- **Today:** without `.git` the page is empty. With it, Rebase rewrites a change behind jj's back.
- **After:** the app lists, makes, updates and removes jj workspaces.
- **Size:** 950 to 1,800 lines, in [the app's own repository](https://github.com/KiroCrewCaptain/kirocrew-app-dev-fleet). **Needs:** 18 and 19 in a release, and the RFC for everything but the list.
- **Risk:** the October prototype for this app lost work in four ways. It's a source of tests, not of code.
- **If it gets too large:** first the list. Then making and updating. Removing comes last.

What Kiro Crew has to offer before the app can do this:

| For the app to | Kiro Crew needs |
|---|---|
| stop doing harm | Nothing. The app can see `.jj` and refuse Rebase. That's a [small fix](#small-fixes-outside-this-plan) |
| read a jj repository | A call that says what kind of repository a folder is, and one that runs a checked jj command (PR 19). The app reaches Kiro Crew [through one file](https://github.com/KiroCrewCaptain/kirocrew-app-dev-fleet/blob/f8d6b65a298ff488dc2846ec257c628f73eede2c/backend/_host.py#L40), and its own copy of the checks would go out of date |
| use workspaces without `.git` | [Pod names](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/pod/runtime.py#L458-L532) and [the build check](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/pod/provision.py#L416-L477) (PR 18), and ["make live"](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/gateway_cutover/target.py#L266-L274) (PR 19) |

The app must still start on an older Kiro Crew. So it checks which calls exist while it runs, and stays with git when the jj ones are missing.

### PR 21. `kirocrew update`

- **Today:** with `.git` it does a hard reset, and edits that jj hasn't recorded are gone. Without it, a source checkout is taken for a pip install.
- **After:** git fetches as it does today. Then jj [takes the result over](technical-design.md#finding-and-starting-jj) and starts a new change on the remote bookmark. Your work stays as its own change. The update skill says how to go back with jj.
- **First part, early:** refuse in a jj checkout, and name the jj commands to use instead. About 60 lines. It only says no, so it needs no RFC and goes up with stage 1. If the maintainers don't want the rest, this is where it stops.
- **Size:** 550 to 1,500 lines. **Needs:** 10 and the RFC, because it moves your working copy.
- **Risk:** an update that fails half way must leave a running Kiro Crew.
- **If it gets too large:** first recognise a jj checkout, so the advice is right. Then the update.

### PR 22. Contributor checks

- **Today:** without `.git`, the local gate and the checks against `main` stop.
- **After:** they work, and the guide has the jj commands.
- **Size:** 170 to 450 lines. **Needs:** the base and 3.
- **Risk:** helps only contributors who use jj.

## Stage 5: other machines

Ask before sending these upstream. They have the fewest users, and I couldn't try either of them on a real remote machine.

### PR 23. Remote sessions

- **Today:** without `.git`, the page offers to create a second repository on top of yours, and nothing warns about unpushed changes before a workspace is deleted. With `.git`, a small fix adds that warning.
- **After:** the same view as at home, or a sentence that says why not, and the warning in both cases.
- **First part, early:** say that this is a jj repository, and don't offer a second one. About 40 lines. It goes up with stage 1.
- **Size:** 450 to 1,200 lines. **Needs:** 4.
- **Risk:** the remote machine needs a jj, and most won't have one.
- **If it gets too large:** the warning on its own, then the view.

### PR 24. Cloud crews and images

- **Today:** without `.git`, launching from a checkout is always refused. With it, a new file can be missing, or a conflict packed, without a word. Agents in the cloud have no jj.
- **After:** the files to pack come from jj, and a conflict or a missing file stops the launch. The images carry one pinned jj.
- **Size:** 200 to 650 lines. **Needs:** the base and 3.
- **Risk:** one more program to keep up to date in every image.

## What the issue asks

One issue opens before any code of stage 1. It asks the maintainers two things:

1. **Does jj belong in the core Git tab?** Upstream's rule is that ["everything is an app"](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/TENETS.md?plain=1#L19). My answer: correcting what the tab says is core work, and new jj pages aren't. If they say no, PR 4 to 8 stay on the forks.
2. **May Kiro Crew run a jj from your home folder** for more than the chip? A ruling exists [for `gh`, `glab` and `az` only](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/2026-12-03-pull-request-monitors-run-a-user-owned-gh-glab-or-az-by-default.md?plain=1#L8). If they say no, only a jj in a system folder counts, such as the one from Debian 14.

## What the RFC has to settle

1. **May an isolated copy be a jj workspace?** This needs a new decision, written by a maintainer.
2. **Does `isolate: "worktree"` keep its name** when it makes a jj workspace? I'd keep it.
3. **May `kirocrew update` start a new change in your checkout?** Today's update resets the checkout. This one leaves your work where it is, as its own change.

It should ask to be merged as `accepted`, as [an earlier one was](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-sandbox-gateway-checkout-git-seal.md?plain=1#L17-L23). The one for the branch switcher merged as `draft`, and has waited two months for a decision.

**Upstream proposals that touch this work**

| Proposal | What it says | What it means here |
|---|---|---|
| [Git's control files in Kiro Crew's own checkout](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-sandbox-gateway-checkout-git-seal.md?plain=1#L55-L77), accepted | Agents can't change them. Commits, branches and new worktrees keep working | Stage 4. In that one checkout, a jj command that writes `.git/config`, such as adding a remote, should fail for an agent. That's intended |
| [Branch switcher](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-git-branch-switcher.md?plain=1#L88-L105), draft | Switching from the page is refused while an agent may still change files. It [asks](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-git-branch-switcher.md?plain=1#L373-L376) whether every such button should follow that rule | No pull request here adds such a button. "Ask the agent to undo this" only writes a message for the agent. A later button for `jj new` or `jj edit` would have to follow the same rule |
| [Clean-up of agents' temporary files](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-agent-temp-reclaim.md?plain=1#L162-L167), draft | A folder that holds a repository is never deleted. It names git only | The [small fix](#small-fixes-outside-this-plan) for scratch folders. The proposal needs one more word |
| [Updates](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/request-for-change/rfc-update-architecture.md?plain=1#L233-L240), partly built | A source checkout updates itself only where there is a `.git` | PR 21 |
| [Setup scripts for new worktrees](https://github.com/kirodotdev/KiroCrew/pull/57673), open | A person's consent is tied to git's folder | Stage 3 needs that consent to cover jj |

## Small fixes, outside this plan

Bugs found on the way that need no jj design. Each is its own pull request with its own issue, and most help git users too. They are in the order in which they should go upstream. Only two can be open at a time, because upstream lets one person [hold two issues](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/CONTRIBUTING.md?plain=1#L36-L58).

| Fix | Helps | State |
|---|---|---|
| Installing an app refuses when that would delete a git checkout, or the folder it installs from | git and jj | [`fix/app-install-keeps-checkout`](https://github.com/oabouelleil/KiroCrew/tree/fix/app-install-keeps-checkout) |
| The warning before a remote machine is deleted counts commits on a detached HEAD | git and jj | [`fix/archive-warns-detached-head`](https://github.com/oabouelleil/KiroCrew/tree/fix/archive-warns-detached-head) |
| A merge conflict shows up in "Changed", and once in the Git tab | git and jj | [`fix/git-conflict-rows`](https://github.com/oabouelleil/KiroCrew/tree/fix/git-conflict-rows) |
| The hourly clean-up of agents' scratch folders keeps a jj workspace | jj | [`fix/scratch-keeps-jj-workspaces`](https://github.com/oabouelleil/KiroCrew/tree/fix/scratch-keeps-jj-workspaces). An open upstream pull request, [#59124](https://github.com/kirodotdev/KiroCrew/pull/59124), reworks the same check |
| Installing or updating an app refuses when its folder is a jj repository, and doesn't copy a `.jj` folder along. Today the folder is replaced | jj | Being built, if it stays small |
| An empty commit no longer passes the work ledger's check | git and jj | [`fix/goal-conductor-empty-commit`](https://github.com/oabouelleil/KiroCrew/tree/fix/goal-conductor-empty-commit) |
| A folder without a repository says so. Today it says "clean", or marks every line as new | git and jj | [`fix/folder-with-no-repository`](https://github.com/oabouelleil/KiroCrew/tree/fix/folder-with-no-repository) |
| A Bot is told when it has no copy of its own, so it doesn't commit in yours | git and jj | Next |
| `kirocrew doctor` and About are right on a checkout with no branch | git and jj | [`fix/detached-head-is-no-branch`](https://github.com/oabouelleil/KiroCrew/tree/fix/detached-head-is-no-branch) |
| "Branch changes" compares with the remote's `main` when `origin/HEAD` is missing | git and jj | [`fix/branch-changes-remote-main`](https://github.com/oabouelleil/KiroCrew/tree/fix/branch-changes-remote-main) |
| The diff works for a file that was just added to a new repository | git and jj | [`fix/diff-before-first-commit`](https://github.com/oabouelleil/KiroCrew/tree/fix/diff-before-first-commit) |
| Two of Kiro Crew's own files stay out of your changes | jj | Next |
| A second jj workspace can't take over the `kirocrew` command | jj | Next |
| About's message after a failed update check loses its stray ".:" | everyone | [`fix/about-failed-check-sentence`](https://github.com/oabouelleil/KiroCrew/tree/fix/about-failed-check-sentence) |
| File lists, `@` mentions and search skip `.jj` | jj | [`fix/leave-jj-out-of-file-lists`](https://github.com/oabouelleil/KiroCrew/tree/fix/leave-jj-out-of-file-lists) |
| A jj repository without `.git` counts as a project for saved files and for instructions in parent folders | jj | [`fix/jj-project-root`](https://github.com/oabouelleil/KiroCrew/tree/fix/jj-project-root) |
| The status letters in the Git tab have names for screen readers | everyone | Being built |
| The in-app guide finds the Git tab | everyone | Next |
| Dev Fleet's Rebase refuses in a jj workspace | jj | Next, in the app's own repository. It can go at any time |

**Left out on purpose:**

- **Steps lost at the end of a task run,** because someone else has claimed [the upstream issue](https://github.com/kirodotdev/KiroCrew/issues/59237).
- **Where new work starts, and About's update check,** because upstream chose today's behaviour for git. In a jj repository, PR 13, 15 and 21 change them.

## Overlap with other work

- **Someone else's #52949:** see [above](#the-base-pull-request-52949).
- **Open upstream changes to the Git tab:** [#17628](https://github.com/kirodotdev/KiroCrew/pull/17628), [#23102](https://github.com/kirodotdev/KiroCrew/pull/23102), and a fix that is coming for [#54704](https://github.com/kirodotdev/KiroCrew/issues/54704). PR 4 waits for whichever is close to merging.
- **Upstream proposals:** see [above](#what-the-rfc-has-to-settle).
- **The multi-harness work on the owner's fork.** Its branches edit some of the same files: the chat composer, 13 translation files, the sub-agent spec, the dashboard spec and the settings baseline. The two don't change the same behaviour. To keep conflicts small, this stack is built on upstream `main` and never on a multi-harness branch, adds its own translation keys and writes its own spec sections.
