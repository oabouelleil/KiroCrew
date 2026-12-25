# Native Jujutsu (jj) support in Kiro Crew

> Working notes on a personal fork. This is not an official Kiro Crew document, and the maintainers have not agreed to anything here.

**Status on 25 December 2026:** version 2.1 of the design. None of its 35 pull requests is built yet. The 21 small fixes that come first are built. [The list](pr-plan.md#before-pr-1-one-list) links the 20 that are on the fork, and one more isn't there yet. Critics read this next, and their objections and the answers will be added to this page.

[Kiro Crew](https://github.com/kirodotdev/KiroCrew) runs agents that work on your code, and shows you in a web page what they did. [Jujutsu](https://github.com/jj-vcs/jj), or jj, is a version control tool that keeps its history in a git repository. A jj repository has a `.jj` folder. Often it has a `.git` folder beside it, so that git tools still work. jj calls that *colocated*.

**The one thing to know about jj:** you always work inside a commit that already exists. jj calls it your *change*, and puts your newest edits into it each time you run a jj command. jj points git at the commit below, because that one is finished. So when Kiro Crew asks git, the answer is about the wrong commit.

With four edited files, people see this:

| | Today, with `.git` | Today, without `.git` | After stage 1 |
|---|---|---|---|
| Project chip, the small label under the message box | `2fbeba8`, the commit below yours | Nothing | `qpvuntsm` and `fix-login`: the ID of your change, and the nearest branch |
| Git tab, top line | "HEAD" and "4 uncommitted" | The tab doesn't open | Your change, its description, and "4 files changed" |
| Files, "Changed" | The four files | "Working tree clean" | The four files, and when Kiro Crew last looked |

| Word | What it means here |
|---|---|
| Record | jj copies the files on disk into your change. Every ordinary jj command does that first |
| Bookmark | jj's word for a branch |
| `trunk()` | The main branch on the remote, such as GitHub's `main` |
| Workspace | A second folder with a change of its own, on the same repository. git's word is worktree |
| Operation | One entry in jj's list of everything it did. Each one can be undone |
| Conflict | jj can save one inside a commit and let you carry on. To git, such a commit is full of odd files |
| Strict sandbox | The tightest limits Kiro Crew can put on a program it starts. Your sign-ins are hidden from it |

**More detail:** [every place that uses version control](version-control-table.md) · [the case for each part](arguments.md) · [technical design](technical-design.md) · [pull request plan](pr-plan.md)

## In short

- **The problem.** Kiro Crew asks git everywhere. In a jj repository that gives the wrong answer, or none, as above. Two more examples:
  - "Start in a separate copy" makes a folder where jj doesn't work. Without `.git`, it refuses.
  - **It can delete work.** In a test, updating an app, which is an add-on for Kiro Crew, removed a commit that had never been pushed. The app's folder was a jj repository, and Kiro Crew protects such a folder only if it has a `.git`. The small fix for that is built.
- **The plan.** In a jj repository, the places that show or change your work ask jj. For people who use git, that changes a few texts, and the answer in [two rare cases](pr-plan.md#pr-3-recognise-a-jj-repository-everywhere). 12 of the 21 small fixes help them too.
- **git stays in 26 places,** such as downloads from GitHub. [The table](version-control-table.md) gives the reason for each. Where jj can't answer, Kiro Crew shows git's view and says so. On Windows that's the normal case: a default install has no sandbox, and Kiro Crew runs its own jj only in one.
- **How many people this helps.** jj is on [3% of the Arch Linux systems that report their packages](https://pkgstats.archlinux.de/api/packages/jujutsu), and git on 95%. That is enough to say "don't harm jj repositories". It's weak support for full jj screens, which are a bet on a small group. No issue in Kiro Crew asks for jj. The only two pull requests about it come from one contributor.
- **The size.** Between 10,000 and 38,000 lines, and about a third of that is code. The rest is tests, translations and docs. The range is wide because nothing of it is built yet. The small fixes came out at 1.8 times the lines that were guessed, and the upper end leaves room for that. [Each pull request has a range and says what it rests on](pr-plan.md#how-big-and-what-depends-on-what).

**What there is to decide: how far to go.** The owner of this fork decides what gets built, and asked for the third size below. Kiro Crew's maintainers decide what they take. The order is made so that stopping after the first or the second size still leaves something whole.

| | Size | What people who use jj get | What stays as it is |
|---|---|---|---|
| **1. Only the small fixes** | About 2,000 lines, all of them built | Kiro Crew protects a jj repository as it does a git one, and several false sentences are gone | The chip and the Git tab still describe the commit below yours. Without `.git` there's no Git tab and no separate copy |
| **2. Also #52949, and PR 1 to 4 and 9** | 1,900 to 6,700 lines more, in 9 pull requests, and #52949 | The chip, the project list, the chat labels, and the Git tab's top line and list of changed files are right, with and without `.git` | The Git tab's history and "Branch changes", file diffs, what agents are told, and separate copies |
| **3. All of it** | 10,250 to 37,950 lines, in 35 pull requests. The small fixes and #52949 come on top | Every place that git doesn't have to do | 26 places where git does the work, such as downloads. Where jj can't run or git moved last, git's view and git's copies |

**What happens where.** All of it gets built and tested on the owner's forks, with one branch for each pull request. The small fixes, PR 3 and PR 9 go upstream two at a time. The rest of stages 1 and 2 follows one pull request at a time, because upstream reviews only what is based on its `main`. After that the maintainers decide whether they want more. If they don't, 6,100 to 23,200 lines stay on the forks, and their owner has to fit them to every new version of Kiro Crew.

## What will be built, in order

| Stage | What people get | Pull requests | Proposal (RFC) first? | Why it deserves to exist | Where it's weak |
|---|---|---|---|---|---|
| Small fixes | Kiro Crew stops deleting or hiding jj work in a few places. 12 of them help git users too | 21 small ones, before PR 1 | No | Each one is a bug today | They stop the worst, and leave the wrong commit on screen |
| 1. Show the truth | The chip, Git tab, Files, diffs, chat labels and About show jj's answer | [#52949](https://github.com/kirodotdev/KiroCrew/pull/52949), then 1 to 10 | No, but [one issue](#what-the-maintainers-are-asked) with three questions for a maintainer | Today's screens say things that are false | One more program to check and keep up with, for a small group |
| 2. Tell the agents | Prompts and the pull request skill know jj | 11 and 12 | No | Agents get commands that fail in a jj repository | The gain is hard to measure |
| 3. Separate copies | Follow-ups, sub-agents, Bots, task runs and Slack channels get a jj workspace | 13 to 17 | **Yes**, and a maintainer has to change a [written decision](pr-plan.md#how-they-go-upstream) | Today such a copy has no jj, or no copy is made at all | The largest and riskiest part, because it deletes folders |
| 4. Kiro Crew's own checkout | Pods, "make live", the Dev Fleet app, updates and contributor checks | 18 to 22 | **Yes** for the ones that write, and for two functions that apps can call | Without `.git`, a pod can run an old build and call it current, and `kirocrew update` thinks that Kiro Crew was installed with pip | Only helps people who run Kiro Crew from a jj checkout |
| 5. Other machines | Remote sessions and cloud crews | 23 and 24 | No, but ask first | Without `.git`, launching from a checkout is refused, and nothing warns about unpushed work before a remote folder is deleted | The fewest users |
| Last: the terminal | While you type, a popup offers jj's subcommands | 25 | No | It does the same for git today | A convenience. Your own shell can do it already, once you have set that up |

Eight of the 25 numbers are two or three pull requests, such as 1a and 1b. That makes 35.

**Kiro Crew's own words in this table**

- **Follow-up:** a task that the agent suggests at the end of a turn. "Start in a separate copy" opens it in a new chat with its own folder.
- **Task run:** a larger task that Kiro Crew works through step by step, with a check after each step.
- **Pull request skill:** the instructions and scripts with which an agent opens a pull request and follows it up.
- **Bot:** an agent that is always there, with its own files and memory.
- **Pod:** a second Kiro Crew that runs from one of your checkouts, so you can try a change.
- **"Make live":** switches the running Kiro Crew to another checkout of its own source.
- **App:** an add-on for Kiro Crew, in a folder of its own. Dev Fleet is the one for people who develop Kiro Crew. It lists their checkouts and pods.
- **Cloud crew:** Kiro Crew on a machine in your own AWS account.

This picture shows the order in which they go upstream.

```mermaid
flowchart TD
  first["One list, two at a time:<br/>small fixes,<br/>PR 3 and PR 9"]
  issue["One issue about jj,<br/>with three questions"]
  base["#52949, jj in the project<br/>chip, by its own author"]
  s1["Stage 1, show the truth:<br/>the rest of PR 1 to 10"]
  s2["Stage 2, tell the agents:<br/>PR 11 and 12"]
  want["If the maintainers<br/>want the rest"]
  rfc["The RFC,<br/>opened early"]
  reads["No RFC needed: PR 13a,<br/>18, 21a, 22 and 25"]
  writes["With the RFC: PR 13b<br/>to 16, 19, 20 and 21b"]
  first -- "after the first<br/>four small fixes" --> issue --> s1
  first --> s1
  base --> s1 --> s2 --> want
  want --> reads
  want --> writes
  rfc -- "accepted" --> writes
```

In words: [one list](pr-plan.md#before-pr-1-one-list) comes first. It has the small fixes, and PR 3 and PR 9, which don't start jj. After the first four small fixes, the issue about jj opens. The rest of stage 1 waits for its answers and for #52949. The RFC opens early, so that its answer can be there when stage 2 has merged. PR 17, 23 and 24 go upstream only if someone asks for them.

### What the maintainers are asked

| Question | Where | If they say no |
|---|---|---|
| Does jj belong in Kiro Crew's own Git tab? | The issue | PR 4 to 8 stay on the forks. The chip names your change, and the Git tab still names the commit below it. PR 18 and 24 have to bring the look themselves |
| May Kiro Crew run a jj from your home folder? Most people have it there, but other programs can write there too | The issue | Only a jj in a system folder counts, such as Debian 14's |
| May the page show edits that jj hasn't recorded, without an RFC first? That [leaves copies in jj's store](#how-it-works) | The issue | PR 4 to 8, 18 and 24 wait for the RFC |
| Do they want the rest? | After stage 2 | PR 13 to 25 stay on the forks |
| May a separate copy be a jj workspace? | The RFC | Kiro Crew refuses a separate copy in a jj repository, and says why |
| May `kirocrew update` start a new change in your checkout, so that your own work stays as it is? | The RFC | The small fix stays: the update names jj's commands |
| Are `repository_kind` and `run_jj_isolated` [the right two functions for apps](technical-design.md#what-apps-can-call)? | The RFC | Dev Fleet keeps to git, and refuses what would harm a jj repository |

The plan says [what each pull request waits for](pr-plan.md#how-they-go-upstream).

## How it works

**1. Which tool answers.** Kiro Crew walks up from the chat's folder to the nearest `.jj` or `.git`.

```mermaid
flowchart TD
  start["Walk up from the chat's folder"] --> near{"What comes first?"}
  near -- "only .git" --> git["Git repository.<br/>git answers, as today"]
  near -- "neither" --> none["Say: no repository here"]
  near -- ".jj, alone or beside .git" --> can{"Can jj run here?"}
  can -- "yes" --> last{"Is there a .git that jj uses,<br/>and has git moved since<br/>jj last ran?"}
  can -- "no, but .git is there" --> gitview["Show git's view,<br/>and say why"]
  can -- "no, and no .git" --> reason["Show the reason.<br/>Never say clean"]
  last -- "no" --> jj["Show jj's view"]
  last -- "yes" --> gitview
```

In words: only `.git` means that git answers, as today. `.jj` means jj answers, unless jj can't run or git moved last. Then git's view is shown with a note that says why.

**How it knows that git moved last:** git keeps a log of every time its current commit moved, with the time. jj marks the lines that it caused. If the newest line isn't jj's, and is later than the last jj command, git moved last. If the log can't settle it, jj is asked [one more question](technical-design.md#did-git-move-last). That catches people who tried jj once, left the `.jj` folder there and went back to git. It also catches an agent that types `git commit`. Once jj records something, jj's view is back.

**2. When the page looks at your files.** jj learns about an edit when someone runs a jj command, which also records it. So right after an agent has edited files, jj's own list can be empty. jj has [an option](technical-design.md#when-kiro-crew-reads) that compares the files on disk without recording them. This design calls that a *look*.

A look adds nothing to your change, your history or an ordinary push. It leaves a copy of the edited files in jj's store: about ten small files for each look after an edit. Until jj records your newest edits, every look also leaves one commit. It's on no branch, but under a name that only jj uses, and `git log --all` shows it.

```mermaid
flowchart TD
  you["You open the tab,<br/>come back to it or<br/>press Refresh, or an<br/>agent's turn ends"] --> look["A look: jj compares<br/>the files on disk and<br/>doesn't record them"]
  tick["Timer"] --> small{"Did a small file<br/>change, or git's list?"}
  small -- "yes" --> look
  small -- "no" --> keep["Keep the answer.<br/>jj doesn't start"]
  look --> show["Show the change,<br/>its files, and the<br/>time of the look"]
```

In words: the page looks when something happened, and at no other time. A timer checks a few small files, such as the one that is named after jj's newest operation. With `.git` it also runs `git status`, so that the list is as fresh as today. It starts jj only when one of them changed. Today one open Git tab starts about 143 git programs a minute. It will be fewer, and PR 4 counts how many.

## Decisions

| Decision | Why | What was rejected |
|---|---|---|
| **Ask jj in every kind of jj repository,** also when `.git` is there | git describes the parent of your change. It calls recorded work "uncommitted", and a conflict in the parent fills its list with odd file names | Asking jj only where `.git` is missing. It's less work, but jj [has made a `.git` by default](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/CHANGELOG.md?plain=1#L2149) since October 2025, so most newer repositories would keep the wrong picture |
| **The nearest `.jj` or `.git` decides. In the same folder `.jj` wins, unless git moved last** | It fits all [five kinds of checkout](technical-design.md#five-kinds-of-checkout) | "`.jj` always wins". In a test, someone who had tried jj and gone back to git was shown an old commit |
| **Where jj can't answer, show git's view and say so.** Without `.git`, show the reason | A wrong "clean" is worse than no answer. [Each case](technical-design.md#what-can-go-wrong) has its own text: no jj, too old, no sandbox, Git LFS and a few more | Hiding the panel, or a silent fallback |
| **Kiro Crew's own jj [writes only where jj answers](technical-design.md#writing).** Where git moved last, or jj can't run, and there is a `.git`, a separate copy and the update stay git's, as today | In a test, someone had tried jj once and gone back to git. After jj had made a copy for them, their next `git commit -a` took along a file that they never added. **The price:** after an agent types `git commit`, a jj user's next copy is a git worktree, until jj records something. So for that moment it isn't fully native, which is what the owner of this fork asked for | Writing with jj there too. Making no copy there, which takes away what works today |
| **Build on open pull request #52949** and keep its authors' commits | It already finds, checks and runs jj for the project chip. On today's `main` its tests pass once [four small things](pr-plan.md#the-base-pull-request-52949) are added, on jj 0.47.1 and 0.48.0 | A second pull request for the same thing |
| **The page shows your newest edits and doesn't record them** | Your repository shouldn't change because a page is open. [Tested](checks/README.md) on both versions: after a look, the change, history, operations, branches and files were the same | Recording on a timer. Showing only what jj has recorded, which is empty right after an agent edits files. That's what is left [if a look fails](technical-design.md#if-a-look-fails) and there is no `.git` |
| **jj gets a settings folder of its own.** Kiro Crew passes in the settings that change an answer, such as which branch is `trunk()` and which files you ignore | [Tested on both versions](technical-design.md#settings). This was right each time | An empty folder and nothing else: `trunk()` was wrong, with no error. Your settings as they are: your templates and aliases could change what Kiro Crew reads |
| **Separate copies are jj workspaces,** made and removed by jj itself, if the RFC is accepted | jj doesn't work in a plain git worktree | `git worktree add` in a jj repository. Refusing and saying why, which stays as the fallback |
| **Copies for new work start from `trunk()`:** follow-ups, Bots and Slack channels. **Sub-agents and task runs start from your last finished change,** the one below yours | That's what they do in git today. Without a remote, `trunk()` is an empty commit. In a test, a copy from there had no files, and jj called it a success. So then the first group starts from your local `main`, or else from your last finished change too. If nothing is finished yet, no copy is made for either group, and the text says why | One start for all of them |
| **A folder is deleted only when jj has recorded every file in it,** and when you were told about every change that was made there. One ignored file, such as build output, is enough to keep it | `jj workspace remove` deletes ignored files without a word. [One small gap](technical-design.md#removing-a-workspace) is left | Trusting jj's exit code. It was 0 when a file was lost |
| **"Ask the agent to undo this",** in the list of operations, takes back one operation and leaves the rest, with `jj op revert`. It writes a message for your agent, and you send it or don't | Someone else may have worked since | `jj op restore`. It also drops what other workspaces did after that point |
| **jj 0.47.1 or later** | 0.47.0 fixed three timing bugs between jj and git. 0.47.1 came out the same day, and it's what Debian 14 and Ubuntu 27.04 have | 0.46.0. It has every command the design needs, but [supporting it](technical-design.md#oldest-supported-jj) would cost a third CI run and those bugs. 0.48.0, which adds nothing the design needs |
| **A new jj runner beside git's code,** not a layer over both | There is no such layer today. 420 git commands in 89 files would have to move, and git users would gain nothing | One interface with a git part and a jj part |
| **No new page, no "Source Control", no screen for managing workspaces** | Upstream [wants new pages as apps](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/AGENTS.md?plain=1#L270-L288) | A jj page with buttons |
| **Stages 1 and 2 go without a proposal (RFC),** although the work as a whole is large | They record nothing in your repository, and they alter nothing that others build on. [The issue](pr-plan.md#what-the-issue-asks) asks about looks first | One RFC for everything. It would hold up what only corrects false answers |
| **The branches are stacked on each other and on #52949,** instead of each on the latest upstream `main` | Most of them need code from an earlier one. Each one [moves onto `main`](pr-plan.md#how-they-go-upstream) when its turn comes | Every branch on `main` by itself, with its own copy of #52949 and PR 1 |

## Least sure of

1. **How much of this the maintainers want.** Upstream has no stated position on jj, and no issue asks for it. It merged [a fix that helps jj users](https://github.com/kirodotdev/KiroCrew/pull/47410), and [one pull request about jj](https://github.com/kirodotdev/KiroCrew/pull/52949) by the same contributor is open.
2. **jj in Kiro Crew's strict sandbox.** That's where Kiro Crew runs its own jj. One read has been tried there, but no look and no write. I expect both to work, because the follow-up card makes its git worktree there today. They get tried before PR 4 is built and before the RFC opens. If a look fails, the page [shows less, and says so](technical-design.md#if-a-look-fails). If a write fails, stage 3, Dev Fleet with its function for apps (PR 19 and 20), and the update (PR 21b) need another way to run jj.
3. **Whether a look is good enough.** It listed the right files each time jj agreed to look.
   - jj refuses when another workspace has rewritten the files of your change, for example when an agent there rebased it, and after a `git commit`, `git pull` or `git switch` that changed files. The design has [an answer for both](technical-design.md#when-kiro-crew-reads).
   - What looks leave in jj's store stays there until someone runs `jj util gc`, which removes what is older than two weeks. Without `.git`, 16,000 looks or more fill it so far that Kiro Crew stops asking jj, and the page then says what to run. One jj tool, jjui, looked every two seconds and [stopped doing it](https://github.com/idursun/jjui/issues/694).
   - Nobody has used it in Kiro Crew yet. Without `.git`, the list can be old during a long agent turn, so the page shows the time of the last look.
4. **Which settings to pass to jj.** An earlier list passed all its tests and still missed some. With it, jj would have recorded files that you ignore. Now every setting that jj knows [has a decision](technical-design.md#settings), and a test keeps it so. A value that nobody tried could still change an answer.
5. **"Did git move last?"** On two jj versions, the rule was right in [38 of 39 ordinary states](technical-design.md#did-git-move-last), and in 11 of 14 that were picked to fool it. A false alarm would show git's view to a jj user until jj records something.
6. **The order of stages 1 and 3.** Separate copies are where work goes missing, so one could argue they come first. They need an RFC, and those are slow: most of the recent ones from forks are still open.
7. **Speed.** A read took 0.26 to 0.33 seconds in the strict sandbox, on one Linux computer. With 5,000 files, a look took less than 0.1 seconds when one file had changed, and [up to 8 seconds](technical-design.md#when-kiro-crew-reads) with 10,000 new files. That was outside a sandbox. macOS and Windows weren't tried.

## Objections and answers

| Objection | Answer |
|---|---|
| **"Only 3% of people use jj."** | That number is for Arch Linux only, where people try tools early, so the real one may be lower. In November 2026 at least 402 people opened GitHub pull requests from branches that jj named, after 417 a year before. So jj has stopped growing by that count, which misses everyone who names their own branches. That's why stage 1 is mostly about not showing false things, and why the maintainers are asked again after stage 2 |
| **"What does this cost people who use git?"** | Kiro Crew looks for one more name in each folder on the way up. jj never starts in a git repository, and git's own code isn't touched. PR 3 changes five places that git users run every day. Tests check that each still gives today's answer, except in two rare cases that the pull request names. The real cost is for maintainers: more code and texts to carry, for a small group |
| **"Colocated repositories already work with git."** | They run, but the page describes the wrong commit. With one conflict in the parent change, 19 of the 22 rows were file names that jj made up for git |
| **"35 pull requests are too many, and too large."** | It is a lot for so few users. Nine of them make the chip, the project list, the chat labels and the top of the Git tab right, and the small fixes take out what is false in Files. The rest is split so that each one is useful if the next never comes. Size still counts against them: since 30 October, upstream merged 84% of outside pull requests with 100 to 499 lines, 68% of those with 1,000 to 1,999, and 26% of those with 5,000 or more. Larger ones also [took longer](pr-plan.md#merge-rates). So each one that could pass 1,000 lines says how it would be split again |
| **"Refuse in a jj repository, say why, and stop there."** | That would take away things that work. With `.git`, `kirocrew update` works in a jj checkout, and a git copy still works for someone who uses git in it. Some small fixes do refuse, where going on would do harm. A remote session, for example, no longer offers a second repository on top of yours. For separate copies, a refusal is the fallback if the RFC is turned down |
| **"In jj workspaces every agent sees every change, so one can rewrite another's work."** | True, and git worktrees make that harder to do by accident. jj keeps every version, so the work can be found again. Kiro Crew keeps a folder whose files were rewritten from elsewhere, and the prompts tell agents to leave the changes of others alone (PR 11). That's advice, not a lock |
| **"Your page will lag behind the files."** | For moments, as git's does. The page looks when you open it, come back to it or press Refresh, and when an agent's turn ends. With `.git` it also looks when git sees a different list of files, as today. It always says when it last looked |
| **"Just tell agents to use jj."** | That is stage 2, and it's cheap. It fixes nothing you see on screen, and nothing that Kiro Crew does by itself, such as making or deleting copies |
| **"It could be an app."** | Partly. A full jj page should be one. An app can't correct the project chip, the Files panel, or the code that makes separate copies |
| **"jj changes every month and isn't at 1.0."** | True. The design reads fixed fields, [with one exception](technical-design.md#finding-and-starting-jj), and CI runs the oldest and the newest supported version. Someone still has to look at each release |
| **"It depends on someone else's pull request."** | Yes. If #52949 merges, the rest builds on it. If it stalls for 14 days, we ask who should finish it, and its commits keep their author. The plan has [an answer for each way it can end](pr-plan.md#the-base-pull-request-52949) |
| **"Git worktrees are fine for separate copies."** | Not in a jj repository. In a test the copy had no jj, and it left an extra bookmark behind. An agent that was told to use jj can't work there |
| **"One more program in folders we don't trust."** | True, and it's the most serious cost. Kiro Crew runs jj in its strict sandbox, with limits on time and output, as #52949 does. It doesn't start jj at all in a repository that belongs to another account, brings jj settings of its own, or has a `.jj` folder that git tracks |

## How sure these pages are

- **Seen:** most statements about today come from running Kiro Crew's own code or pages on test repositories, with jj 0.47.1.
- **Tested:** the statements about jj come from small scripts, run on 0.47.1 and 0.48.0. [Seven of them and their results](checks/README.md) are here, with a list of what was tested without one.
- **Counted:** git commands and files in [upstream's source](https://github.com/kirodotdev/KiroCrew/tree/35b836b2a9b0aac900f6722d868dc1834b42df7e), and programs a minute by watching one open Git tab.
- **Guessed:** what maintainers will say. The sizes are guesses too, but from counted examples.
- **Not tried:** macOS, Windows, a real remote machine, and anything but a read with jj in the strict sandbox.
