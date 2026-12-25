# Native Jujutsu (jj) support in Kiro Crew

> Working notes on a personal fork. This is not an official Kiro Crew document, and the maintainers have not agreed to anything here.

**Status on 25 December 2026:** first version of the design. None of the 24 pull requests is built yet. Some of the separate small fixes are, and [their table](pr-plan.md#small-fixes-outside-this-plan) links each one. Critics read this next, and their objections and the answers will be added to this page.

[Jujutsu](https://github.com/jj-vcs/jj), or jj, is a version control tool that keeps its history in a git repository. A jj repository has a `.jj` folder. Often it has a `.git` folder beside it, so that git tools still work. jj calls that *colocated*.

**More detail:** [every place that uses version control](version-control-table.md) · [the case for each part](arguments.md) · [technical design](technical-design.md) · [pull request plan](pr-plan.md)

## In short

- **The problem.** Kiro Crew only knows git. In a jj repository it shows wrong things and sometimes loses work:
  - Without `.git`, the Files panel says "Working tree clean" while four edited files sit in the folder. A small fix corrects the sentence, but the four files still don't show.
  - With `.git`, the project chip names the commit *below* the one you're working on.
  - "Start in a separate copy" makes a folder where jj doesn't work. Without `.git`, it refuses.
- **The plan.** In a jj repository, each place that asks git today asks jj instead. That is 24 pull requests. For people who use git nothing changes, apart from a few texts that now name jj too.
- **git stays where it's needed:** talking to git hosts such as GitHub, and a few other places. The table gives the reason for each.
- **How many people this helps.** jj is on [3% of the Arch Linux systems that report their packages](https://pkgstats.archlinux.de/api/packages/jujutsu), and git on 95%. That is enough to say "don't harm jj repositories". It's weak support for full jj screens, which are a bet on a small group. Nobody has asked for jj in Kiro Crew so far.
- **The size.** Between 10,000 and 25,000 lines, and about a third of that is code. The rest is tests, translations and docs. [Each one has a range and says what it rests on](pr-plan.md#how-big-and-what-can-be-dropped). 16 of the 24 can be dropped without breaking another one.
- **What happens where.** All of it gets built and tested on the owner's forks, with one branch for each pull request. Upstream gets stages 1 and 2 first, one pull request at a time. Then the maintainers decide about the rest. If they turn it down, 6,000 to 15,500 lines stay on the forks, and someone has to fit them to every new version of Kiro Crew.

## What will be built, in order

| Stage | What people get | Pull requests | Proposal (RFC) first? | Why it deserves to exist | Where it's weak |
|---|---|---|---|---|---|
| Small fixes | Kiro Crew stops deleting or hiding jj work in a few places. Most help git users too | Separate, not numbered | No | Each one is a bug today | None needs this design |
| 1. Show the truth | The chip, Git tab, Files, diffs, chat labels and About show jj's answer | [#52949](https://github.com/kirodotdev/KiroCrew/pull/52949), then 1 to 10 | No, but [one issue](pr-plan.md#what-the-issue-asks) where a maintainer agrees | Today's screens say things that are false | One more program to check and keep up with, for a small group |
| 2. Tell the agents | Prompts and the pull request skill know jj | 11 and 12 | No | Agents get commands that fail in a jj repository | The gain is hard to measure |
| 3. Separate copies | Follow-ups, sub-agents, Bots, task runs and Slack channels get a jj workspace | 13 to 17 | **Yes**, and a new decision | Today such a copy has no jj, or no copy is made at all | The largest and riskiest part, because it deletes folders |
| 4. Kiro Crew's own checkout | Pods, "make live", Dev Fleet, updates and contributor checks | 18 to 22 | **Yes** for 21 and part of 20. Ask first for 19 | `kirocrew update` can throw away edits that jj hasn't recorded | Only helps people who run Kiro Crew from a jj checkout |
| 5. Other machines | Remote sessions and cloud crews | 23 and 24 | Ask first | A remote jj repository is offered a second repository on top | The fewest users |

This picture shows the order in which they go upstream. An arrow means "must be merged or decided first".

```mermaid
flowchart LR
  fixes["Small fixes<br/>(any time)"]
  issue["One issue:<br/>may the Git tab<br/>speak jj?"]
  base["#52949<br/>jj in the project chip,<br/>by its own author"]
  s1["Stage 1<br/>Show the truth<br/>PR 1 to 10"]
  s2["Stage 2<br/>Tell the agents<br/>PR 11 and 12"]
  rfc["The RFC,<br/>opened early"]
  ask{"Maintainers<br/>decide"}
  s3["Stage 3<br/>Separate copies<br/>PR 13 to 17"]
  s4["Stage 4<br/>Own checkout<br/>PR 18 to 22"]
  s5["Stage 5<br/>Other machines<br/>PR 23 and 24"]
  issue --> s1
  base --> s1 --> s2 --> ask
  rfc --> ask
  ask --> s3
  ask --> s4
  ask --> s5
```

In words: the small fixes wait for nothing. Stages 1 and 2 follow #52949 and one issue. PR 3, 9 and 11 don't start jj, so they can go before #52949. The RFC opens early, so the maintainers can decide about stages 3 to 5 as soon as stage 2 has merged. PR 18 and 22 only read, so they don't wait for the RFC.

Two parts are worth sending early, because they stop harm with little code. `kirocrew update` [refuses in a jj checkout](pr-plan.md#pr-21-kirocrew-update), and a remote session [no longer offers a second repository](pr-plan.md#pr-23-remote-sessions). That's about 100 lines for both.

### Where the 204 places went

| Part of Kiro Crew | Places | Pull requests | Stays on git |
|---|---|---|---|
| Project chip, Git tab, files and diffs | 29 | #52949, 1, 3 to 8, 10, 11 | The text comparison behind every diff |
| Chat, terminal and counts | 12 | 9 | |
| Finding projects and repositories | 14 | 3, 13 | Files that Claude Code, Codex and Copilot read for themselves |
| Separate copies | 31 | 13 to 16 | |
| Slack code channels | 11 | 17 | |
| Kiro Crew's own checkout | 22 | 10, 18, 19, 21 | The build stamp, and Git LFS in the contributor setup |
| Apps, App Store and the app SDK | 26 | 18 to 21 | Downloads from git hosts |
| Remote sessions and cloud crews | 17 | 23, 24 | Network traffic and sign-in for git hosts |
| What agents are told | 17 | 11, 12, 18, 21 | Test tasks that make their own git repository |
| Settings, help and first run | 5 | 11, and each PR's help page | |
| Contributing to Kiro Crew | 9 | 2, 22 | CI and releases |
| Safety findings held for the owner | 11 | | |

## How it works

**1. Which tool answers.** Kiro Crew walks up from the chat's folder to the nearest `.jj` or `.git`.

```mermaid
flowchart TD
  start["Walk up from the chat's folder"] --> near{"What comes first?"}
  near -- "only .git" --> git["Git repository.<br/>Nothing changes"]
  near -- "neither" --> none["Say: no repository here"]
  near -- ".jj, alone or beside .git" --> can{"Can jj run here?"}
  can -- "yes" --> last{"Did git move last?"}
  can -- "no, but .git is there" --> gitview["Show git's view,<br/>and say why"]
  can -- "no, and no .git" --> reason["Show the reason.<br/>Never say clean"]
  last -- "no" --> jj["Show jj's view"]
  last -- "yes" --> gitview
```

In words: only `.git` means nothing changes. `.jj` means jj answers, unless jj can't run or git moved last. Then git's view is shown with a note that says why. "Git moved last" catches people who tried jj once, left the `.jj` folder there and went back to git.

**2. When the page looks at your files.** jj normally learns about an edit only when someone runs a jj command, which also records it. So right after an agent has edited files, jj's own list can be empty. jj has [an option](technical-design.md#when-kiro-crew-reads) that compares the files on disk and records nothing. This design calls that a *look*.

```mermaid
flowchart LR
  you["You open the tab, come back to it<br/>or press Refresh, or an agent's turn ends"] --> look["A look: jj compares the files<br/>on disk and records nothing"]
  tick["Timer"] --> small{"Did a small file change,<br/>such as the name of jj's<br/>newest operation?"}
  small -- "no" --> keep["Keep the answer.<br/>jj doesn't start"]
  small -- "yes" --> look
  look --> show["Show the change and its files,<br/>and the time of the look"]
```

In words: the page looks when something happened, and at no other time. A timer checks a few small files and starts jj only when one of them changed. With `.git` it also runs one `git status`, so that the list is as fresh as today. For comparison, one open Git tab starts about 143 git programs a minute now.

## Decisions

| Decision | Why | What was rejected |
|---|---|---|
| **Ask jj in every kind of jj repository,** also when `.git` is there | git describes the parent of your change. It calls recorded work "uncommitted" and lists a conflict as dozens of odd file names | Asking jj only where `.git` is missing. It's less work, but jj [has made a `.git` by default](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/CHANGELOG.md?plain=1#L2149) since October 2025, so most newer repositories would keep the wrong picture |
| **The nearest `.jj` or `.git` decides. In the same folder `.jj` wins, unless git moved last** | It fits all [five kinds of checkout](technical-design.md#five-kinds-of-checkout) | "`.jj` always wins". In a test, someone who had tried jj and gone back to git was shown an old commit |
| **Build on open pull request #52949** and keep its authors' commits | It already finds, checks and runs jj for the project chip. Its tests pass with four small additions, on jj 0.47.1 and 0.48.0 | A second pull request for the same thing |
| **Where jj can't run, show git's view and say so.** Without `.git`, show the reason | A wrong "clean" is worse than no answer | Hiding the panel, or a silent fallback |
| **The page shows your newest edits and never records them** | Recording adds new files to history, and a `.env` file may be one of them. A look doesn't. [Tested](checks/README.md) on both versions: history, operations, branches and files stayed the same | Recording on a timer, which changes your repository by itself. Showing only what jj has recorded, which is empty after an agent edits files |
| **jj gets a settings folder of its own.** Kiro Crew passes in the settings that change an answer, such as which branch is `trunk()` | [Tested on both versions](technical-design.md#settings). This was right each time | An empty folder and nothing else: `trunk()` was wrong, with no error. Your settings as they are: your templates and aliases could change what Kiro Crew reads |
| **Separate copies are jj workspaces,** made and removed by jj itself, if the RFC is accepted | jj doesn't work in a plain git worktree | `git worktree add` in a jj repository. Refusing and saying why, which stays as the fallback |
| **Nothing is deleted until every file on disk is recorded** | `jj workspace remove` deletes ignored files without a word. [One small gap](technical-design.md#removing-a-workspace) is left | Trusting jj's exit code. It was 0 when a file was lost |
| **Undo takes back only Kiro Crew's own operation,** with `jj op revert` | Someone else may have worked since | `jj op restore`. It also drops what other workspaces did after that point |
| **jj 0.47.1 or later** | 0.47.0 fixed three timing bugs between jj and git. 0.47.1 came out the same day, it's what Debian 14 and Ubuntu 27.04 have, and the owner of this fork runs it | 0.46.0. It has every command the design needs, but [supporting it](technical-design.md#oldest-supported-jj) would cost a third CI run and those bugs. 0.48.0, which adds nothing the design needs |
| **A new jj runner beside git's code,** not a layer over both | There is no such layer today. 420 git commands in 89 files would have to move, and git users would gain nothing | One interface with a git part and a jj part |
| **No new page, no "Source Control", no screen for managing workspaces** | Upstream [wants new pages as apps](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/AGENTS.md?plain=1#L270-L288) | A jj page with buttons |

## Least sure of

1. **How much of this the maintainers want.** Upstream has no stated position on jj, and nobody has asked for it. It merged [a fix that helps jj users](https://github.com/kirodotdev/KiroCrew/pull/47410), and [one pull request about jj](https://github.com/kirodotdev/KiroCrew/pull/52949) is open.
2. **Whether a look is good enough.** It listed the right files in every test, except in a workspace that is out of date, where jj refuses. But after an edit, each look leaves a copy of the changed files in jj's own store, as any jj command does, until someone runs `jj util gc`. One jj tool [took it back](https://github.com/idursun/jjui/issues/694) after using it every two seconds. Nobody has used it in Kiro Crew yet. Without `.git`, the list can be old during a long agent turn, so the page shows the time of the last look.
3. **Which settings to pass to jj.** The list was right in every test. A setting nobody thought of could still change an answer.
4. **"Did git move last?"** The rule was right in all six cases I tried, on two jj versions. A false alarm would show git's view to a jj user until their next jj command.
5. **The order of stages 1 and 3.** Separate copies are where work goes missing, so one could argue they come first. They need an RFC, and those are slow: most of the recent ones from forks are still open.
6. **Speed on very large repositories, macOS and Windows.** A read took 0.26 to 0.33 seconds in the strict sandbox on one Linux computer. With 5,000 files, a look took up to 0.1 seconds more than a read, outside a sandbox. Nothing else was measured.
7. **jj in Kiro Crew's strict sandbox.** That's where Kiro Crew runs its own jj. One read has been tried there, but no look and no write. I expect both to work, because the follow-up card makes its git worktree there today. They get tried before PR 4 is built and before the RFC opens. Agents' own jj commands worry me less. In the default sandbox on Linux, commits and pushes from a jj workspace worked, with the main repository in another folder.

## Objections and answers

| Objection | Answer |
|---|---|
| **"Only 3% of people use jj."** | That number is for Arch Linux only, where people try tools early, so the real one may be lower. Growth also slowed in 2026. That's why stage 1 is mostly about not showing false things, and why the maintainers are asked again after stage 2. In November 2026 at least 402 people opened GitHub pull requests from branches that jj named. That count misses everyone who names their own branches |
| **"Colocated repositories already work with git."** | They run, but the page describes the wrong commit. With one conflict in the parent change, 19 of the 22 rows were file names that jj made up for git |
| **"24 pull requests are too many, and too large."** | It is a lot for so few users. Three of them, PR 1, 3 and 4, stop the false statements in the chip and the Git tab with 1,350 to 3,200 lines, and a small fix does it for Files. The rest is split so that each one is useful if the next never comes. One large pull request would be worse: since 30 October, upstream merged 84% of outside pull requests with 100 to 499 lines, and 26% of those with 5,000 or more |
| **"Refuse in a jj repository, say why, and stop there."** | Two places do that early: `kirocrew update` and the remote session's offer of a second repository. For separate copies, a refusal would take away a copy that still works for someone who uses git in it. So there it's the fallback, if the RFC is turned down |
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
- **Tested:** the statements about jj come from small scripts, run on 0.47.1 and 0.48.0. [Three of them and their results](checks/README.md) are here.
- **Counted:** git commands and files in [upstream's source](https://github.com/kirodotdev/KiroCrew/tree/35b836b2a9b0aac900f6722d868dc1834b42df7e), and programs a minute by watching one open Git tab.
- **Guessed:** what maintainers will say. The sizes are guesses too, but from counted examples.
- **Not tried:** macOS, Windows, a real remote machine, and anything but a read with jj in the strict sandbox.
