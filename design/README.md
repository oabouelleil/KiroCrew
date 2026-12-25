# Native Jujutsu (jj) support in Kiro Crew

> Working notes on a personal fork. This is not an official Kiro Crew document, and the maintainers have not agreed to anything here.

**Status on 25 December 2026:** second version of the design. None of its 34 pull requests is built yet. Of the 21 small fixes that come first, 20 are, and [the list](pr-plan.md#before-pr-1-one-list) links them. Critics read this next, and their objections and the answers will be added to this page.

[Kiro Crew](https://github.com/kirodotdev/KiroCrew) runs agents that work on your code, and shows you in a web page what they did. [Jujutsu](https://github.com/jj-vcs/jj), or jj, is a version control tool that keeps its history in a git repository. A jj repository has a `.jj` folder. Often it has a `.git` folder beside it, so that git tools still work. jj calls that *colocated*.

**The one thing to know about jj:** your edits are already inside a commit. jj calls that commit your *change*, and keeps updating it while you work. git only sees the commit below it. So when Kiro Crew asks git, the answer is about the wrong commit.

| Word | What it means here |
|---|---|
| Record | jj copies the files on disk into your change. Every ordinary jj command does that first |
| Bookmark | jj's word for a branch |
| `trunk()` | The main branch on the remote, such as GitHub's `main` |
| Workspace | A second folder with a change of its own, on the same repository. git's word is worktree |
| Operation | One entry in jj's list of everything it did. Each one can be undone |
| Project chip | The small label under Kiro Crew's message box that names your branch |
| "Make live" | It switches the running Kiro Crew to another checkout of its own source |
| Strict sandbox | The tightest limits Kiro Crew can put on a program it starts. Your sign-ins are hidden from it |

**More detail:** [every place that uses version control](version-control-table.md) · [the case for each part](arguments.md) · [technical design](technical-design.md) · [pull request plan](pr-plan.md)

## In short

- **The problem.** Kiro Crew asks git everywhere. In a jj repository that gives the wrong answer, or none:
  - With `.git`, the project chip names the commit *below* the one you're working on.
  - Without `.git`, the Files panel says "Working tree clean" while four edited files sit in the folder.
  - "Start in a separate copy" makes a folder where jj doesn't work. Without `.git`, it refuses.
  - **It can delete work.** In a test, updating an app removed a commit that had never been pushed. The app's folder was a jj repository, and Kiro Crew protects such a folder only if it has a `.git`. The small fix for that is built.
- **The plan.** In a jj repository, the places that show or change your work ask jj. For people who use git nothing changes, apart from a few texts that now name jj too.
- **git stays in 26 places,** such as downloads from GitHub. [The table](version-control-table.md) gives the reason for each. Kiro Crew also shows git's view, and says so, where jj can't answer.
- **How many people this helps.** jj is on [3% of the Arch Linux systems that report their packages](https://pkgstats.archlinux.de/api/packages/jujutsu), and git on 95%. That is enough to say "don't harm jj repositories". It's weak support for full jj screens, which are a bet on a small group. Nobody has asked for jj in Kiro Crew so far.
- **The size.** Between 10,000 and 37,000 lines, and about a third of that is code. The rest is tests, translations and docs. The range is that wide because the small fixes came out larger than guessed. [Each pull request has a range and says what it rests on](pr-plan.md#how-big-and-what-depends-on-what).

**What there is to decide: how far to go.** The owner of this fork asked for the third. The order is made so that stopping after the first or the second still leaves something whole.

| | Size | What people who use jj get | What stays as it is |
|---|---|---|---|
| **1. Only the small fixes** | About 1,700 lines, nearly all of them built | Kiro Crew no longer deletes a jj repository by itself, and several false sentences are gone | The chip and the Git tab still describe the commit below yours. Without `.git` there's no Git tab and no separate copy |
| **2. Also #52949 and PR 1, 3 and 4** | 1,700 to 5,800 lines more, in 5 pull requests | The chip, the Git tab and the list of projects are right, with and without `.git` | History, file diffs, what agents are told, and separate copies |
| **3. All of it** | 10,150 to 37,450 lines, in 34 pull requests | Everything in the table that git doesn't have to do | Tab completion for jj in the terminal |

**What happens where.** All of it gets built and tested on the owner's forks, with one branch for each pull request. Upstream gets stages 1 and 2 first, one pull request at a time. Then the maintainers decide about the rest. If they turn it down, 6,000 to 22,700 lines stay on the forks, and someone has to fit them to every new version of Kiro Crew.

## What will be built, in order

| Stage | What people get | Pull requests | Proposal (RFC) first? | Why it deserves to exist | Where it's weak |
|---|---|---|---|---|---|
| Small fixes | Kiro Crew stops deleting or hiding jj work in a few places. Most help git users too | 21, not numbered | No | Each one is a bug today | None needs this design |
| 1. Show the truth | The chip, Git tab, Files, diffs, chat labels and About show jj's answer | [#52949](https://github.com/kirodotdev/KiroCrew/pull/52949), then 1 to 10 | No, but [one issue](pr-plan.md#what-the-issue-asks) with two questions for a maintainer | Today's screens say things that are false | One more program to check and keep up with, for a small group |
| 2. Tell the agents | Prompts and the pull request skill know jj | 11 and 12 | No | Agents get commands that fail in a jj repository | The gain is hard to measure |
| 3. Separate copies | Follow-ups, sub-agents, Bots, task runs and Slack channels get a jj workspace | 13 to 17 | **Yes**, and a new decision by a maintainer | Today such a copy has no jj, or no copy is made at all | The largest and riskiest part, because it deletes folders |
| 4. Kiro Crew's own checkout | Test copies ("pods"), "make live", the Dev Fleet app, updates and contributor checks | 18 to 22 | **Yes** for the ones that write, and for two names that apps can call | Without `.git`, a pod can run an old build and call it current, and an update takes the checkout for a pip install | Only helps people who run Kiro Crew from a jj checkout |
| 5. Other machines | Remote sessions and cloud crews | 23 and 24 | Ask first | Without `.git`, launching from a checkout is refused, and nothing warns about unpushed work before a remote folder is deleted | The fewest users |

Eight of the 24 numbers are two or three pull requests, such as 1a and 1b. That makes 34.

This picture shows the order in which they go upstream. An arrow means "must be merged or decided first".

```mermaid
flowchart LR
  first["One list, two at a time:<br/>small fixes, PR 3 and PR 9"]
  issue["One issue<br/>about jj, with<br/>two questions"]
  base["#52949<br/>jj in the project chip,<br/>by its own author"]
  s1["Stage 1<br/>Show the truth<br/>the rest of PR 1 to 10"]
  s2["Stage 2<br/>Tell the agents<br/>PR 11 and 12"]
  rfc["The RFC,<br/>opened early"]
  ask{"Maintainers<br/>decide"}
  s3["Stage 3<br/>Separate copies<br/>PR 13 to 17"]
  s4["Stage 4<br/>Own checkout<br/>PR 18 to 22"]
  s5["Stage 5<br/>Other machines<br/>PR 23 and 24"]
  first --> s1
  issue --> s1
  base --> s1 --> s2 --> ask
  rfc --> ask
  ask --> s3
  ask --> s4
  ask --> s5
```

In words: [one list](pr-plan.md#before-pr-1-one-list) comes first. It has the small fixes, and PR 3 and PR 9, which don't start jj. The issue about jj opens after the first four. The rest of stage 1 waits for that issue and for #52949. The RFC opens early, so the maintainers can decide about stages 3 to 5 as soon as stage 2 has merged. PR 13a, 18, 21a and 22 only read, so they don't wait for the RFC.

## How it works

**1. Which tool answers.** Kiro Crew walks up from the chat's folder to the nearest `.jj` or `.git`.

```mermaid
flowchart TD
  start["Walk up from the chat's folder"] --> near{"What comes first?"}
  near -- "only .git" --> git["Git repository.<br/>Nothing changes"]
  near -- "neither" --> none["Say: no repository here"]
  near -- ".jj, alone or beside .git" --> can{"Can jj run here?"}
  can -- "yes" --> last{"With .git: has git moved<br/>since jj last ran?"}
  can -- "no, but .git is there" --> gitview["Show git's view,<br/>and say why"]
  can -- "no, and no .git" --> reason["Show the reason.<br/>Never say clean"]
  last -- "no, or no .git" --> jj["Show jj's view"]
  last -- "yes" --> gitview
```

In words: only `.git` means nothing changes. `.jj` means jj answers, unless jj can't run or git moved last. Then git's view is shown with a note that says why.

**How it knows that git moved last:** git keeps a log of every time its current commit moved, with the time. jj marks the lines that it caused. If the newest line isn't jj's, and is later than the last jj command, git moved last. That catches people who tried jj once, left the `.jj` folder there and went back to git. It also catches an agent that types `git commit`. After the next jj command, jj's view is back.

**2. When the page looks at your files.** jj normally learns about an edit only when someone runs a jj command, which also records it. So right after an agent has edited files, jj's own list can be empty. jj has [an option](technical-design.md#when-kiro-crew-reads) that compares the files on disk without recording them. This design calls that a *look*.

A look adds nothing to your change, your history or an ordinary push. It leaves a copy of the edited files in jj's store, and `git log --all` shows one commit for each look after an edit.

```mermaid
flowchart LR
  you["You open the tab, come back to it<br/>or press Refresh, or an agent's turn ends"] --> look["A look: jj compares the files<br/>on disk and doesn't record them"]
  tick["Timer"] --> small{"Did a small file change,<br/>such as the name of jj's<br/>newest operation?"}
  small -- "no" --> keep["Keep the answer.<br/>jj doesn't start"]
  small -- "yes" --> look
  look --> show["Show the change and its files,<br/>and the time of the look"]
```

In words: the page looks when something happened, and at no other time. A timer checks a few small files and starts jj only when one of them changed. With `.git` it also runs `git status`, so that the list is as fresh as today. Today one open Git tab starts about 143 git programs a minute. It will be fewer, and PR 4 counts how many.

## Decisions

| Decision | Why | What was rejected |
|---|---|---|
| **Ask jj in every kind of jj repository,** also when `.git` is there | git describes the parent of your change. It calls recorded work "uncommitted" and lists a conflict as dozens of odd file names | Asking jj only where `.git` is missing. It's less work, but jj [has made a `.git` by default](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/CHANGELOG.md?plain=1#L2149) since October 2025, so most newer repositories would keep the wrong picture |
| **The nearest `.jj` or `.git` decides. In the same folder `.jj` wins, unless git moved last** | It fits all [five kinds of checkout](technical-design.md#five-kinds-of-checkout) | "`.jj` always wins". In a test, someone who had tried jj and gone back to git was shown an old commit |
| **Where jj can't answer, show git's view and say so.** Without `.git`, show the reason | A wrong "clean" is worse than no answer. [Each case](technical-design.md#what-can-go-wrong) has its own text: no jj, too old, no sandbox, Git LFS and a few more | Hiding the panel, or a silent fallback |
| **Build on open pull request #52949** and keep its authors' commits | It already finds, checks and runs jj for the project chip. Its tests pass with four small additions, on jj 0.47.1 and 0.48.0 | A second pull request for the same thing |
| **The page shows your newest edits and doesn't record them** | Your repository shouldn't change because a page is open. [Tested](checks/README.md) on both versions: after a look, the change, history, operations, branches and files were the same | Recording on a timer. Showing only what jj has recorded, which is empty right after an agent edits files. That's what is left [if a look fails](technical-design.md#if-a-look-cant-run-in-the-sandbox) and there is no `.git` |
| **jj gets a settings folder of its own.** Kiro Crew passes in the settings that change an answer, such as which branch is `trunk()` | [Tested on both versions](technical-design.md#settings). This was right each time | An empty folder and nothing else: `trunk()` was wrong, with no error. Your settings as they are: your templates and aliases could change what Kiro Crew reads |
| **Separate copies are jj workspaces,** made and removed by jj itself, if the RFC is accepted | jj doesn't work in a plain git worktree | `git worktree add` in a jj repository. Refusing and saying why, which stays as the fallback |
| **A copy starts from `trunk()`.** Without a remote, from your local `main`, or else from your last finished change | Without a remote, `trunk()` is an empty commit. In a test, a copy from there had no files, and jj called it a success | One fixed start for everyone |
| **Nothing is deleted until every file on disk is recorded** | `jj workspace remove` deletes ignored files without a word. [One small gap](technical-design.md#removing-a-workspace) is left | Trusting jj's exit code. It was 0 when a file was lost |
| **An undo takes back one operation and leaves the rest,** with `jj op revert` | Someone else may have worked since | `jj op restore`. It also drops what other workspaces did after that point |
| **jj 0.47.1 or later** | 0.47.0 fixed three timing bugs between jj and git. 0.47.1 came out the same day, and it's what Debian 14 and Ubuntu 27.04 have | 0.46.0. It has every command the design needs, but [supporting it](technical-design.md#oldest-supported-jj) would cost a third CI run and those bugs. 0.48.0, which adds nothing the design needs |
| **A new jj runner beside git's code,** not a layer over both | There is no such layer today. 420 git commands in 89 files would have to move, and git users would gain nothing | One interface with a git part and a jj part |
| **No new page, no "Source Control", no screen for managing workspaces** | Upstream [wants new pages as apps](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/AGENTS.md?plain=1#L270-L288) | A jj page with buttons |

## Least sure of

1. **How much of this the maintainers want.** Upstream has no stated position on jj, and nobody has asked for it. It merged [a fix that helps jj users](https://github.com/kirodotdev/KiroCrew/pull/47410), and [one pull request about jj](https://github.com/kirodotdev/KiroCrew/pull/52949) is open.
2. **jj in Kiro Crew's strict sandbox.** That's where Kiro Crew runs its own jj. One read has been tried there, but no look and no write. I expect both to work, because the follow-up card makes its git worktree there today. They get tried before PR 4 is built and before the RFC opens. If a look fails, the page [shows less, and says so](technical-design.md#if-a-look-cant-run-in-the-sandbox). If a write fails, stage 3 needs another way to run jj.
3. **Whether a look is good enough.** It listed the right files in every test, except in a workspace that is out of date, where jj refuses. What it leaves in jj's store stays until someone runs `jj util gc`. One jj tool [took it back](https://github.com/idursun/jjui/issues/694) after using it every two seconds. Nobody has used it in Kiro Crew yet. Without `.git`, the list can be old during a long agent turn, so the page shows the time of the last look.
4. **Which settings to pass to jj.** The list was right in every test. A setting nobody thought of could still change an answer.
5. **"Did git move last?"** The rule was right in [38 of 39 states](technical-design.md#did-git-move-last), on two jj versions. A false alarm would show git's view to a jj user until their next jj command.
6. **The order of stages 1 and 3.** Separate copies are where work goes missing, so one could argue they come first. They need an RFC, and those are slow: most of the recent ones from forks are still open.
7. **Speed.** A read took 0.26 to 0.33 seconds in the strict sandbox, on one Linux computer. With 5,000 files, a look took less than 0.1 seconds when one file had changed, and [up to 8 seconds](technical-design.md#when-kiro-crew-reads) with 10,000 new files. That was outside a sandbox. macOS and Windows weren't tried.

## Objections and answers

| Objection | Answer |
|---|---|
| **"Only 3% of people use jj."** | That number is for Arch Linux only, where people try tools early, so the real one may be lower. Growth also slowed in 2026. That's why stage 1 is mostly about not showing false things, and why the maintainers are asked again after stage 2. In November 2026 at least 402 people opened GitHub pull requests from branches that jj named. That count misses everyone who names their own branches |
| **"Colocated repositories already work with git."** | They run, but the page describes the wrong commit. With one conflict in the parent change, 19 of the 22 rows were file names that jj made up for git |
| **"34 pull requests are too many, and too large."** | It is a lot for so few users. Five of them make the chip, the Git tab and the list of projects right, and the small fixes take out what is false in Files. The rest is split so that each one is useful if the next never comes. Size still counts against them: since 30 October, upstream merged 84% of outside pull requests with 100 to 499 lines, 68% of those with 1,000 to 1,999, and 26% of those with 5,000 or more. So each one that could pass 1,000 lines says how it would be split again |
| **"Refuse in a jj repository, say why, and stop there."** | That would take away things that work. With `.git`, `kirocrew update` works in a jj checkout, and a git copy still works for someone who uses git in it. One small fix does refuse: a remote session no longer offers a second repository on top of yours. For separate copies, a refusal is the fallback if the RFC is turned down |
| **"In jj workspaces every agent sees every change, so one can rewrite another's work."** | True, and git worktrees make that harder to do by accident. jj keeps every version, so the work can be found again. Kiro Crew keeps a folder whose change was rewritten from elsewhere, and the prompts tell agents to leave the changes of others alone. That's advice, not a lock |
| **"Your page will lag behind the files."** | For moments, as git's does. The page looks when you open it, come back to it or press Refresh, and when an agent's turn ends. With `.git` it also looks when git sees a different list of files, as today. It always says when it last looked |
| **"Just tell agents to use jj."** | That is stage 2, and it's cheap. It fixes nothing you see on screen, and nothing that Kiro Crew does by itself, such as making or deleting copies |
| **"It could be an app."** | Partly. A full jj page should be one. An app can't correct the project chip, the Files panel, or the code that makes separate copies |
| **"jj changes every month and isn't at 1.0."** | True. The design reads fixed fields, [with one exception](technical-design.md#finding-and-starting-jj), and CI runs the oldest and the newest supported version. Someone still has to look at each release |
| **"It depends on someone else's pull request."** | Yes. If #52949 merges, the rest builds on it. If it stalls for 14 days, we ask who should finish it, and its commits keep their author. The plan has [an answer for each way it can end](pr-plan.md#the-base-pull-request-52949) |
| **"Git worktrees are fine for separate copies."** | Not in a jj repository. In a test the copy had no jj, and it left an extra bookmark behind. An agent that was told to use jj can't work there |
| **"One more program in folders we don't trust."** | True, and it's the most serious cost. Kiro Crew runs jj in its strict sandbox, with limits on time and output, as #52949 does |

## How sure these pages are

- **Seen:** most statements about today come from running Kiro Crew's own code or pages on test repositories, with jj 0.47.1.
- **Tested:** the statements about jj come from small scripts, run on 0.47.1 and 0.48.0. [Six of them and their results](checks/README.md) are here.
- **Counted:** git commands and files in [upstream's source](https://github.com/kirodotdev/KiroCrew/tree/35b836b2a9b0aac900f6722d868dc1834b42df7e), and programs a minute by watching one open Git tab.
- **Guessed:** what maintainers will say. The sizes are guesses too, but from counted examples.
- **Not tried:** macOS, Windows, a real remote machine, and anything but a read with jj in the strict sandbox.
