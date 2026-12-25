# The case for each part

[Back to the summary](README.md)

For each part: the problem, who has it, the evidence, why it belongs in Kiro Crew, what it costs, the alternatives, and where the case is weak. The parts are roughly in the order of the [pull request plan](pr-plan.md). "Without it" says what is missing if a part is never built. It doesn't say that nobody wants it: the owner of this fork asked for all of them, and [by name for some](pr-plan.md#how-big-and-what-depends-on-what).

| Part | Pull requests | How strong is the case? |
|---|---|---|
| [Project chip, and recognising jj](#project-chip-and-recognising-jj) | #52949, 1 to 3 | **Strong** |
| [Git tab](#git-tab) | 4 to 6 | **Strong** for the header and changed files. Weak for the list of operations |
| [Files and diffs](#files-and-diffs) | 7, 8 | Medium. A small fix already removes what is false |
| [Labels, hints and counts](#labels-hints-and-counts) | 9 | Medium. Small and cheap |
| [About, doctor and updates](#about-doctor-and-updates) | 10, 21 | Medium. Few people, and a small fix already corrects the update's advice |
| [What agents are told](#what-agents-are-told) | 11, 12 | **Strong** and cheap |
| [Separate copies](#separate-copies) | 13 to 16 | **Strong** need, high risk |
| [Slack code channels](#slack-code-channels) | 17 | Weak until someone asks |
| [Pods, "make live" and Dev Fleet](#pods-make-live-and-dev-fleet) | 18 to 20 | Medium. Only for people who develop Kiro Crew |
| [Contributor tools](#contributor-tools) | 22 | Medium, for the same people |
| [Remote sessions and cloud crews](#remote-sessions-and-cloud-crews) | 23, 24 | Weak today |
| [Tab completion](#tab-completion) | 25 | Weak, but small and cheap |

## Who uses jj

No number is strong, and they all say the same: a small, real group.

- **3.1%** of the Arch Linux systems that report their packages have jj (1,048 of 33,571). git is on 95.2% ([source](https://pkgstats.archlinux.de/api/packages/jujutsu), November 2026). Arch users try tools early.
- **5,730 installs** from Homebrew in 30 days ([jj](https://formulae.brew.sh/api/formula/jj.json)), against 193,301 of git ([git](https://formulae.brew.sh/api/formula/git.json)).
- **At least 402 people** opened public GitHub pull requests in November 2026 from branches with [the name that jj gives by default](https://github.com/jj-vcs/jj/blob/v0.48.0/cli/src/commands/git/push.rs#L215-L219), `push-` and a change ID. People who name their own branches don't show up.
- **It has stopped growing by that count.** It was 131 in November 2024, 417 in November 2025, 486 in May 2026 and 402 in November 2026.
- **Other tools:** [Workmux](https://workmux.dev/guide/jj/), [Sculptor](https://github.com/imbue-ai/sculptor/blob/5752f4a2d47f71bd2452b76af0065c1ac10ca199/docs/development/jujutsu.md) and [Moontors](https://moontors.com/docs/worktrees/) make jj workspaces for agents. The request for jj in [Zed](https://github.com/zed-industries/zed/issues/21538) has 593 votes, in [Orca](https://github.com/stablyai/orca/issues/1082) 72 and in [Codex](https://github.com/openai/codex/issues/26648) 39.
- **Nobody has asked for it in Kiro Crew.** No upstream issue mentions jj. The only two pull requests that do come from one author.
- **A warning:** T3 Code [closed a jj pull request](https://github.com/pingdotgg/t3code/pull/16380) of 14,048 lines. This plan can come out at more than twice that, in 35 pull requests.

So "don't harm jj repositories" is well supported. Full jj screens are a bet.

## Project chip, and recognising jj

- **Problem:** Kiro Crew looks for `.git` in 68 of its files and never for `.jj`. Without `.git`, a project isn't found, or an outer git repository is shown in its place. With `.git`, the chip names the parent of your change.
- **Who has it:** everyone who opens a jj repository.
- **Evidence:** seen on the page in eight test repositories.
- **Why here:** no app or prompt can change what the chip says or which folder counts as a project.
- **Cost to maintainers:** 950 to 3,250 lines on top of #52949, one more program to find and check, and a look at each monthly jj release.
- **Alternatives:** read everything from jj's own files, without the jj program. They're internal and change between versions. So to know what kind of repository it is, this design reads only [three small ones](technical-design.md#five-kinds-of-checkout), and tests them on both versions. Or show nothing in a jj repository, which is honest but useless.
- **Without it:** most other parts have nothing to stand on.
- **Weak:** the chip in #52949 is still under review, so its shape may change.

## Git tab

- **Problem:** the header says "HEAD", recorded work is called "uncommitted", and the list of commits starts one change too low. Without `.git` the tab never opens.
- **Who has it:** everyone who uses the tab in a jj repository.
- **Evidence:** in a test repository with one conflict in the parent change, 19 of 22 rows were file names that jj made up for git. With a conflict across 200 files, the tab said "500+ uncommitted" and showed no real file.
- **Why here:** it's the screen people use to see what an agent did. If it's wrong, they approve the wrong thing.
- **Cost:** 1,400 to 5,000 lines in four pull requests, about a quarter of them code. The tab also starts fewer programs, because jj's one answer covers most of what it asks git now. `git status` and [the checks before it](technical-design.md#when-kiro-crew-reads) stay where there is a `.git`.
- **Alternatives:** an app with its own jj page. That leaves the wrong tab in place. Or only correct the words for a detached HEAD. That helps git users too, and it's one of the small fixes, but the tab still shows the wrong commit.
- **Without it:** a jj user learns to ignore the tab.
- **Weak:** the list of operations. Few people read one, and the agent can print it. So it's closed until you open it. Without `.git`, the list of changed files can also be old in the middle of a long agent turn, so the tab shows when it last looked.

## Files and diffs

- **Problem:** without `.git`, Files can't show what changed. Today it says "Working tree clean", and an open file shows every line as new. A [small fix](pr-plan.md#before-pr-1-one-list) says "Not a Git repository" instead, and that the file has nothing to compare with. With `.git`, plain edits are right, but a merge is compared with one parent only.
- **Who has it:** mostly people without `.git`.
- **Evidence:** seen with four edited files on disk.
- **Why here:** Files is where people open what an agent changed.
- **Cost:** 600 to 2,450 lines.
- **Alternatives:** stop at the small fix, and let people look in the Git tab, which PR 4 makes right.
- **Without it:** Files says "Not a Git repository" in a jj repository, and an open file has no diff.
- **Weak:** once the small fix is in, nothing here is false any more, only missing.

## Labels, hints and counts

- **Problem:** `jj st` shows as a raw command, a chat stuck in jj's editor gives no hint, and the Spend tab counts jj work as zero commits.
- **Who has it:** everyone whose agent uses jj, with or without `.git`.
- **Evidence:** seen in both kinds of repository.
- **Why here:** Kiro Crew writes these labels itself.
- **Cost:** 180 to 800 lines. The labels exist twice in the code, in two languages, and have to stay the same.
- **Alternatives:** leave it. Nothing breaks.
- **Without it:** the chat is harder to read, and the Spend tab is unfair to jj users.
- **Weak:** it's polish, apart from the editor hint.

## About, doctor and updates

- **Problem:** Kiro Crew doesn't understand its own checkout when it's a jj one.
  - About says "HEAD" or nothing. The check for a new version fails every time.
  - With `.git`, `kirocrew update` works when nothing is edited. With edits, it asks before it discards them, and then advises `git stash`.
  - Without `.git`, it takes the checkout for a pip install.
- **Who has it:** people who run Kiro Crew from source in a jj repository. A handful, the owner of this fork among them.
- **Evidence:** Kiro Crew's own functions, run on test checkouts.
- **Why here:** no other place can fix the updater.
- **Cost:** 750 to 2,800 lines. The updater is delicate, and a mistake leaves someone without a running Kiro Crew.
- **Alternatives:** keep today's update and correct what it says. That's a [small fix](pr-plan.md#before-pr-1-one-list), and it goes first: jj's commands in place of `git stash`, and the truth about a checkout without `.git`.
- **Without it:** people update as they do today, and nobody tells them that there's a new version.
- **Weak:** the number of people. With the small fix in, nothing here is dangerous.

## What agents are told

- **Problem:** the built-in prompts, tool texts and skills name git commands only. Without `.git` they fail. With it, `git rebase` or `git stash` changes the repository behind jj's back.
- **Who has it:** everyone whose agent works in a jj repository.
- **Evidence:** the texts themselves. In a test, `git rebase` in a jj repository left two copies of a change and an old bookmark behind, and git reported success.
- **Why here:** these texts are part of Kiro Crew.
- **Cost:** 850 to 2,600 lines, much of it text. A few extra tokens in chats that are in a jj repository, and none elsewhere.
- **Alternatives:** each person writes it in their own instructions file. Many do. It doesn't reach the built-in skills.
- **Without it:** agents repair what they broke, or don't notice.
- **Weak:** it's hard to prove that a sentence in a prompt helps. Two or three comparison runs would show more than argument.

## Separate copies

- **Problem:** "work in a separate copy" is a promise. In a jj repository it's broken in one of two ways. With `.git`, the copy is a git worktree where jj doesn't work. Without `.git`, no copy is made. A Bot or a task run then works in your own files, and nothing on screen says so.
- **Who has it:** everyone who uses follow-ups, isolated sub-agents, Bots or task runs in a jj repository.
- **Evidence:** each one was run on test repositories. In one, finished steps of a task run were lost after the person rewrote an older change in their own folder.
- **Do jj workspaces hold up?** In a test, 8 workspaces made 3 commits each at the same time, and all 24 were there afterwards. In daily use, one repository with 18 workspaces had about 240 operations on 25 December. jj joined two newest operations twice.
- **Why here:** Kiro Crew makes, uses and deletes these folders itself.
- **Cost:** 2,400 to 9,350 lines, an RFC and a new decision. This is code that deletes folders, so it needs the most careful review of all.
- **Alternatives:**
  - *Refuse in a jj repository and say why.* Small and safe. But it takes away a copy that still works for someone who uses git in it. So it's the fallback, if the RFC is turned down. For Bots, a [small fix](pr-plan.md#before-pr-1-one-list) goes part of the way: it tells the Bot that the folder is yours.
  - *A setting for your own setup script,* as [others asked for](https://github.com/kirodotdev/KiroCrew/pull/57673). It moves the hard part, deleting safely, to every user.
  - *Teach agents to run `jj workspace add` themselves.* Then Kiro Crew doesn't know the folder and never cleans it up.
- **Without it:** jj users can't safely run two agents at once.
- **Weak:** it's the largest part, and a mistake in it can lose work. In jj workspaces, one agent can also rewrite another's change by accident, which git worktrees make harder.

## Slack code channels

- **Problem:** without `.git`, every channel shares your checkout. With it, helpers that use jj are missing from the Code tab.
- **Who has it:** people who use both jj and code channels. I found none.
- **Evidence:** the functions behind it, run on test repositories. The Slack side wasn't tried.
- **Why here:** Kiro Crew makes the channel's folder.
- **Cost:** 650 to 2,500 lines.
- **Alternatives:** refuse in a jj repository and say why.
- **Without it:** nothing gets worse than today.
- **Weak:** no known user. It gets built on the fork, and goes upstream only when someone asks.

## Pods, "make live" and Dev Fleet

- **Problem:** a pod is a second Kiro Crew that runs from one of your checkouts, to try a change. Without `.git` it finds none, and its check says "current" for an old build, so you can test old code without knowing. "Make live" refuses such a checkout, and the Dev Fleet app, which manages all of them, shows an empty page.
- **Who has it:** people who develop Kiro Crew with jj.
- **Evidence:** run on test checkouts. The October prototype covered part of Dev Fleet.
- **Why here:** pods and "make live" are part of Kiro Crew. Dev Fleet is [its own app](https://github.com/KiroCrewCaptain/kirocrew-app-dev-fleet), so its part goes there.
- **Cost:** 600 to 2,300 lines here, and 950 to 2,700 in the app. [Two functions for apps](technical-design.md#what-apps-can-call) have to keep working for years.
- **Alternatives:** use a colocated repository. Then most of it works today, except for jj workspaces without `.git`.
- **Without it:** contributors who use jj need `.git` in every workspace.
- **Weak:** few people, and there is a way around it.

## Contributor tools

- **Problem:** without `.git`, the local gate and the checks that compare with `main` stop, and the guide has only git commands.
- **Who has it:** contributors who use jj.
- **Evidence:** the scripts, read and partly run.
- **Why here:** the scripts are in the repository.
- **Cost:** 170 to 600 lines.
- **Alternatives:** a colocated checkout, as above.
- **Without it:** a line in the guide that says "use a colocated repository" would do for most.
- **Weak:** that one line is almost as good.

## Remote sessions and cloud crews

- **Problem:** without `.git`, a remote session offers to create a second repository on top of yours, and launching a cloud crew from your checkout is refused.
- **Who has it:** jj users who also work on remote machines.
- **Evidence:** read in the code, and the functions run here. Nothing was tried on a real remote machine.
- **Why here:** Kiro Crew runs the code on the other side.
- **Cost:** 750 to 3,050 lines, and a pinned jj in each image.
- **Alternatives:** say "this is a jj repository" and stop there. That's a [small fix](pr-plan.md#before-pr-1-one-list), and it goes first. It removes the harmful offer.
- **Without it:** the offer is gone, but a jj repository on a remote machine still shows no changes, and deleting its folder gives no warning about unpushed work.
- **Weak:** the fewest users, and the least tested. Ask before sending it upstream.

## Tab completion

- **Problem:** in Kiro Crew's terminal, a popup offers git's subcommands while you type. For jj there is none.
- **Who has it:** people who type jj commands in that terminal.
- **Evidence:** read in the code. The list of commands was counted on both jj versions.
- **Why here:** the popup is Kiro Crew's own, and it knows only the programs on its list.
- **Cost:** 100 to 500 lines, and one more entry in the list each time a new jj brings a command.
- **Alternatives:** ask jj itself, as its own completion does. That speaks a protocol of its own, and it would start jj on key presses.
- **Without it:** Tab goes to your own shell, as today. That knows jj once you have set it up.
- **Weak:** your own shell can do more, such as completing bookmarks. So the popup stays closed there.
