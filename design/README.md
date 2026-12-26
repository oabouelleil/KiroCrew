# Native Jujutsu (jj) support in Kiro Crew

> Working notes on a personal fork. This is not an official Kiro Crew document, and the maintainers have not agreed to anything here.

**Status on 26 December 2026:** version 3.3 of the design. Building has begun: five of the 42 pull requests are on the fork, and the 25 small fixes that come first are built. The plan says [what is built and what isn't](pr-plan.md#what-is-built). The design was read [from seven points of view](#what-seven-critical-readings-changed), twice. After version 3, all seven readers said that building can start. Version 3.1 has what they asked for on the way. Then one more reader tried its commands, and version 3.2 has what they found. This version has what a check of PR 3, a first run in the strict sandbox and a reader of the RFC showed.

[Kiro Crew](https://github.com/kirodotdev/KiroCrew) runs agents that work on your code, and shows you in a web page what they did. [Jujutsu](https://github.com/jj-vcs/jj), or jj, is a version control tool that keeps its history in a git repository. A jj repository has a `.jj` folder. Often it has a `.git` folder beside it, so that git tools still work. jj calls that *colocated*.

**The one thing to know about jj:** you always work inside a commit that already exists. jj calls it your *change*, and puts your newest edits into it each time you run a jj command. It points git at the commit below, because that one is finished. So when Kiro Crew asks git, the name and the history you see belong to the commit below yours. git's list of changed files is right most of the time, but not in a merge, and not when the commit below has a conflict. Without a `.git` folder, git can't answer at all.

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
| Operation | One entry in jj's list of everything it did. Most of them can be taken back |
| Conflict | jj can save one inside a commit and let you carry on. To git, such a commit is full of odd files |
| Strict sandbox | The tightest limits Kiro Crew can put on a program it starts. It hides sign-ins such as your SSH keys |
| RFC | Upstream's word for a written proposal: a pull request with only text, which the maintainers accept or don't |

**More detail:** [every place that uses version control](version-control-table.md) · [the case for each part](arguments.md) · [technical design](technical-design.md) · [pull request plan](pr-plan.md)

## In short

- **The problem.** In a jj repository, Kiro Crew names the wrong commit or shows nothing, as above. Two more examples:
  - "Start in a separate copy" makes a folder where jj doesn't work. Without `.git`, it refuses.
  - **It can delete work.** In a test, updating an app, which is an add-on for Kiro Crew, removed a commit that had never been pushed. The app's folder was a jj repository, and Kiro Crew protects such a folder only if it has a `.git`. The small fix for that is built.
- **The plan.** In a jj repository, the places that show or change your work ask jj, with and without a `.git`. In a git repository every answer stays as it is today, and [a few texts change](#what-changes-if-you-use-only-git).
- **git stays in 26 places,** such as downloads from GitHub. [The table](version-control-table.md) gives the reason for each. Where jj can't answer, Kiro Crew shows git's view and says so. On Windows that's the normal case: a default install has no sandbox, and Kiro Crew runs its own jj only in one.
- **How many people this helps.** jj is on [3% of the Arch Linux systems that report their packages](https://pkgstats.archlinux.de/api/packages/jujutsu), and git on 95%. That is enough to say "don't harm jj repositories". It's weak support for full jj screens, which are a bet on a small group. No issue in Kiro Crew asks for jj. The only two pull requests about it come from one contributor.
- **The size.** Between 13,550 and 45,000 lines, and about 30% of that is code. The rest is tests, translations and docs. The range is wide because hardly any of it is built yet. It may be too low: PR 9, the first one that is built, has 970 lines, and the guess was 180 to 800. The first version of PR 3 had 1,042, and the guess was 300 to 1,100. [Each pull request has a range and says what it rests on](pr-plan.md#how-big-and-what-depends-on-what).

**What there is to decide: how far to go.** The owner of this fork decides what gets built, and asked for the third size below. Kiro Crew's maintainers decide what they take. The order is made so that stopping after the first or the second size still leaves something whole.

| | Size | What people who use jj get | What stays as it is |
|---|---|---|---|
| **1. Only the small fixes** | About 3,200 lines, all of them built | Kiro Crew protects a jj repository as it does a git one, and several false sentences are gone | The chip and the Git tab still name the commit below yours. Without `.git` there's no Git tab and no separate copy |
| **2. The smallest useful set:** also #52949, and PR 1 to 4, 9 and 11 | 3,650 to 9,900 lines more, in 12 pull requests, and #52949 | The chip, the project list, the chat labels, and the Git tab's top line and list of changed files are right, with and without `.git`. Agents are told how jj is used | The Git tab's history and "Branch changes", file diffs, and separate copies |
| **3. All of it** | 13,550 to 45,000 lines, in 42 pull requests. The small fixes and #52949 come on top | Every place that git doesn't have to do | 26 places where git does the work, such as downloads. Where jj can't run or git moved last, git's view and git's copies |

**What happens where.** All of it gets built and tested on the owner's forks, with one branch for each pull request. Upstream gets them one at a time, because it reviews only what is based on its `main`. After stage 2 there's a pause, so that people can use what is there. If the maintainers don't want the rest, 7,750 to 27,300 lines stay on the forks, or 8,100 to 28,600 with PR 12b, which waits until someone asks for it. Their owner has to fit them to every new version of Kiro Crew. That isn't free: five of the files that this work builds on have had 48 commits upstream since 25 November.

## What will be built, in order

| Stage | What people get | Pull requests | Does it wait for the RFC? | Why it deserves to exist | Where it's weak |
|---|---|---|---|---|---|
| Small fixes | Kiro Crew stops deleting or hiding jj work in a few places. 14 of them help git users too | 25 small ones, before PR 1 | No | Each one is a bug today | They stop the worst, and leave the wrong commit on screen |
| 1. Show the truth | The chip, Git tab, Files, diffs, chat labels and About show jj's answer | [#52949](https://github.com/kirodotdev/KiroCrew/pull/52949), then 1 to 10 | PR 4 to 8 and 10 wait for phase 1 | Today's screens say things that are false | One more program to check and keep up with, for a small group |
| 2. Tell the agents | Agents and the pull request skill know jj | 11 and 12 | PR 12 waits for phase 1. PR 11 doesn't, and goes early, right after PR 3 and PR 1a | Agents type git commands that do harm in a jj repository | Whether agents do better with it isn't measured yet |
| 3. Separate copies | Follow-ups, sub-agents, Bots, task runs and Slack channels get a jj workspace | 13 to 17 | **Yes, for phase 2,** which gets an RFC of its own. And a maintainer has to change a [written decision](pr-plan.md#how-they-go-upstream) | Today such a copy has no jj, or no copy is made at all | The largest and riskiest part, because it deletes folders |
| 4. Kiro Crew's own checkout | Pods, "make live", the Dev Fleet app, updates and contributor checks | 18 to 22 | The ones that read wait for phase 1, and the ones that write for phase 2. PR 22 doesn't wait | Without `.git`, a pod can run an old build and call it current, and `kirocrew update` thinks that Kiro Crew was installed with pip | Only helps people who run Kiro Crew from a jj checkout |
| 5. Other machines | Remote sessions and cloud crews | 23 and 24 | For phase 1, and they go upstream only when someone asks | Without `.git`, launching from a checkout is refused, and nothing warns about unpushed work before a remote folder is deleted | The fewest users |
| Last: the terminal | While you type, a popup offers jj's subcommands | 25 | No, but it goes upstream only when someone asks | It does the same for git today | A convenience. Your own shell can do it already, once you have set that up |

Twelve of the 25 numbers are two or three pull requests, such as 1a and 1b. That makes 42.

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
  first["One list, two at a time:<br/>25 small fixes,<br/>PR 3 and PR 9"]
  base["#52949, jj in the project<br/>chip, by its own author"]
  early["PR 1, 11 and 2:<br/>one place that runs jj,<br/>the chip, and what<br/>agents are told"]
  rfc["The RFC, right away.<br/>Phase 1: may Kiro Crew<br/>read with jj?"]
  reads["PR 4 to 8, 10 and 12a,<br/>later 18 and 21a"]
  second["Another RFC, once people<br/>have used that.<br/>Phase 2: may it write?"]
  writes["PR 13 to 16,<br/>19, 20 and 21b"]
  base --> early
  first --> early
  early --> reads
  rfc -- "yes to phase 1" --> reads
  reads --> second
  second -- "yes to phase 2" --> writes
```

In words: [one list](pr-plan.md#before-pr-1-one-list) comes first. It has the small fixes, and PR 3 and PR 9, which don't start jj. The RFC opens right away too. PR 1, 11 and 2 follow once #52949 has merged, and don't need the RFC. What reads with jj waits for a yes to phase 1. What writes with jj gets an RFC of its own, once people have used phase 1. PR 12b, 17, 23, 24 and 25 go upstream only if someone asks for them. PR 22 needs only a normal review.

### What the maintainers are asked

The RFC asks only for phase 1, which is reading, and who builds it. Phase 2, which is writing, gets an RFC of its own later. Before either one, only [nine pull requests](pr-plan.md#how-they-go-upstream) go up, and none of them needs an RFC. The plan has [the four questions of now and the six of later, with my answer to each](pr-plan.md#what-the-rfc-asks).

| Question | If they say no |
|---|---|
| **Phase 1. May Kiro Crew read with jj on more screens?** Does jj belong in its own Git tab? May it run a jj from your home folder there, as it does for the chip? May it [look](#how-it-works) at edits that jj hasn't recorded? | The chip, the small fixes and what agents are told are there all the same. The Git tab goes on naming the commit below yours, and PR 4 to 8, 10, 12, 18, 21a, 23 and 24 stay on the forks. If only the look is turned down, the tab has jj's names over git's list |
| **Who builds it?** Of another new concept, upstream said that its team designs those itself and won't merge an outside pull request for it | Then the branches on the fork are an offer: to take from, or just to read. The small fixes and PR 1 to 3, 9 and 11 don't depend on this |
| **Later, phase 2. May it write with jj?** That means making and removing workspaces for separate copies, and moving your change onto the new version in `kirocrew update` | A separate copy stays a git worktree, as today, and one sentence says that jj doesn't work in it. The update names jj's commands, and you type them |

## What changes if you use only git

In a repository without a `.jj` folder, jj never starts, and every answer is the one you get today. Tests compare them with today's `main`. This is what does change:

| What | For you |
|---|---|
| **Bugs that go away** | 14 of the small fixes help you too. For example, installing an app can't delete a git checkout any more, a conflict is one row and not two, and a folder without a repository no longer says "Working tree clean". [The list](pr-plan.md#before-pr-1-one-list) shows which ones |
| **A few texts** | Some name jj beside git, such as "it may hold a git or jj repository", when a clean-up keeps a folder. A few texts in Settings, the install guide, the help pages and the contributor guide get lines about jj. Two of the small fixes correct what Bots and goal conductors are told |
| **What agents are told** | Four skills get lines about jj: the ones for pull requests, for conductors, for working on Kiro Crew and for updating it. Nothing else changes. PR 11 adds its text only in a jj repository. Everywhere else the prompts, the descriptions of tools and the schedule templates stay the same, letter by letter |
| **What it costs you** | Nothing with pip or the desktop app. An image for the cloud gets about 35 MB larger, after PR 24. On the way up from a folder, Kiro Crew looks for one more name |
| **If you tried jj once** and went back to git | You get git's view, with a note that you can close. Kiro Crew's own jj writes nothing there. A setting turns jj's view off for good |
| **If a teammate uses jj** | Their commits have an extra `change-id` line. They have no sign-off line and no signature unless your teammate set that up, and jj runs no git hooks. That's so today too, and the help page says it |

## How it works

**1. Which tool answers.** Kiro Crew walks up from the chat's folder to the nearest `.jj` or `.git`. It goes no further up than git itself would.

```mermaid
flowchart TD
  start["Walk up from<br/>the chat's folder"] --> near{"What comes first?"}
  near -- ".jj and .git" --> may{"May jj run in this<br/>repository, and can it<br/>see all files right?"}
  near -- "only .jj" --> kept{"Does a git repository<br/>further up keep files<br/>of this folder?"}
  near -- "only .git" --> git["Git repository.<br/>git answers, as today"]
  near -- "neither" --> none["Say: no<br/>repository here"]
  kept -- "no" --> may
  kept -- "yes" --> git
  may -- "no" --> other["With .git: show<br/>git's view, and say<br/>why. Without: show<br/>the reason.<br/>Never say clean"]
  may -- "yes" --> last{"Is there a .git beside it,<br/>and did git move last?"}
  last -- "yes" --> other
  last -- "no" --> can{"Is there a jj<br/>that works?"}
  can -- "no" --> other
  can -- "yes" --> jj["Show jj's view"]
```

In words: only `.git` means that git answers, as today. So does a `.jj` alone whose files [a git repository further up keeps](technical-design.md#recognising-a-repository). It came with a clone, or someone tried jj there and went on with git. Any other `.jj` means that jj answers, unless one of three things is in the way. The first one that applies is the one you read. First, jj may not run here, for example because another account owns the repository, or it can't see the files right, for example because of Git LFS. Or git moved last. Or there's no jj that works.

**How it knows that git moved last:** git keeps a log of every time its current commit moved, with the time. jj marks the lines that it caused. From that log and a few small files, Kiro Crew can nearly always tell. If not, it asks jj [one question](technical-design.md#did-git-move-last). After `git switch`, git's view is shown until the next `jj new` or `jj commit`, at the latest. After a `git commit` where jj had left off, jj's view stays. While a git merge or rebase isn't finished, it's git's. The rule also catches people who tried jj once, left the `.jj` folder there and went back to git. When the two can't be told apart, git's view is the answer, because nothing is written there.

**2. When the page looks at your files.** jj learns about an edit when someone runs a jj command, which also records it. So right after an agent has edited files, jj's own list can be empty. jj has [an option](technical-design.md#when-kiro-crew-reads) that compares the files on disk without recording them. This design calls that a *look*.

A look adds nothing to your change, your history or an ordinary push. What it leaves behind is what `jj status` leaves, or less: about ten small files for each look after an edit. New files are only named, and not copied, with one exception: when a person starts a [pod](#what-will-be-built-in-order). Until jj records your newest edits, every look also leaves one commit. It's on no branch, but under a name that only jj uses, and `git log --all` shows it.

```mermaid
flowchart TD
  you["You open the tab,<br/>come back to it or<br/>press Refresh, or an<br/>agent's turn ends"] --> look["A look: jj compares<br/>the files on disk and<br/>doesn't record them"]
  tick["Timer"] --> small{"Did a small file<br/>change, or git's list?"}
  small -- "yes" --> look
  small -- "no" --> keep["Keep the answer.<br/>jj doesn't start"]
  look --> show["Show the change,<br/>its files, and the<br/>time of the look"]
```

In words: the page looks when something happened, and at no other time. A timer checks a few small files, such as the one that is named after jj's newest operation. With `.git` it also runs `git status`, so that the list is as fresh as today. It starts jj only when one of them changed. Today one open Git tab starts about 143 git programs a minute. It will be fewer, and PR 4 counts how many.

**3. How a separate copy is made and removed.** This is the part that can lose work, so it goes in small steps, and each one is written down before it happens.

```mermaid
flowchart TD
  add["jj makes the workspace,<br/>without files"] --> own["The copy gets a start of<br/>its own, if you could still<br/>rewrite yours"]
  own --> files["jj writes the files,<br/>in the copy only"]
  files --> good{"Is everything<br/>there?"}
  good -- "no" --> undo["Take all of it back"]
  good -- "yes" --> work["The agent works in it"]
  work --> name["To remove it, give<br/>the folder another<br/>name first"]
  name --> safe{"Has jj every file,<br/>and were you told<br/>about every change<br/>made in it?"}
  safe -- "no" --> back["Give it its old<br/>name back,<br/>and say why"]
  safe -- "yes" --> day["jj forgets the workspace.<br/>A day later the folder<br/>is deleted"]
```

In words: an agent starts only in a copy that was checked. Kiro Crew looks through a half-made one before it takes it back, and keeps it if anything else is in it. After each of the agent's turns, the copy's start is put back as it was made, so that no fix gets lost in there. To remove a copy, Kiro Crew gives the folder another name, so nothing can arrive there unseen. Then it checks that jj has every file, and that you were told about every change. Any doubt, and the folder gets its old name back. The changes themselves stay in your repository. If Kiro Crew is stopped half way, it [finishes or undoes that step](technical-design.md#after-a-stop) the next time.

## Decisions

| Decision | Why | What was rejected |
|---|---|---|
| **Ask jj in every jj repository,** with and without `.git` | The owner of this fork asked for it: git's answers in a jj repository don't count as jj support. And git is wrong about which commit you're in, in a merge, and after a conflict | jj's names over git's list of files. For most lists that's enough, so that's PR 4a. Asking jj only where `.git` is missing: jj [has made a `.git` by default](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/CHANGELOG.md?plain=1#L2149) since October 2025, so most newer repositories would keep the wrong picture |
| **The nearest `.jj` or `.git` decides. In the same folder `.jj` wins, unless git moved last** | It fits all [six kinds of checkout](technical-design.md#six-kinds-of-checkout). One `.jj` doesn't count: the one in a folder whose files [a git repository further up keeps](technical-design.md#a-jj-inside-a-git-repository) | "`.jj` always wins". In a test, someone who had tried jj and gone back to git was shown an old commit |
| **Where jj can't answer, show git's view and say so.** Without `.git`, show the reason | A wrong "clean" is worse than no answer. [Each case](technical-design.md#what-can-go-wrong) has its own text, and one list says which reason wins | Hiding the panel, or a silent fallback |
| **A setting turns jj's view off** (PR 1b) | Someone may want git's view in a repository that has a `.jj` | Removing the `.jj` folder as the only way out |
| **Kiro Crew's own jj [writes only where jj answers](technical-design.md#writing).** Elsewhere, if there is a `.git`, a separate copy and the update stay git's, as today | In a test, someone had tried jj once and gone back to git. After jj had made a copy for them, their next `git commit -a` took along a file that they never added. **The price:** after an agent types `git switch`, a jj user's next copy is a git worktree, until the next `jj new` or `jj commit` at the latest. The owner of this fork asked for native jj, and for that moment this isn't it | Writing with jj there too. Making no copy there, which takes away what works today |
| **Ask in an RFC first, about reading too** | Upstream parks issues for changes of this kind and invites an RFC, and its review blocks code without one | An issue for stages 1 and 2, as version 2 planned. One RFC for reading and writing, as version 3 had: writing can lose work, and would stand in the way of the easier part |
| **Build on open pull request #52949** and keep its authors' commits | It already finds, checks and runs jj for the project chip. On today's `main` its tests pass once [four small things](pr-plan.md#the-base-pull-request-52949) are added, on jj 0.47.1 and 0.48.0 | A second pull request for the same thing |
| **The page shows your newest edits and doesn't record them** | Your repository shouldn't change because a page is open. [Tested](checks/README.md) on both versions: after a look, the change, history, operations, branches and files were the same | Recording on a timer. Showing only what jj has recorded, which is empty right after an agent edits files. That's what is left [if a look fails](technical-design.md#if-a-look-fails) and there is no `.git` |
| **jj gets a settings folder of its own.** Kiro Crew passes in the settings that change an answer, such as which branch is `trunk()` and which files you ignore | [Tested on both versions](technical-design.md#settings). This was right each time | An empty folder and nothing else: `trunk()` was wrong, with no error |
| **Separate copies are jj workspaces,** if the RFC for phase 2 is accepted | jj doesn't work in a plain git worktree | `git worktree add` in a jj repository. It stays as the fallback, with a sentence that says so |
| **A copy never sits on a change of yours.** If you could still rewrite its start, it gets [a start of its own](technical-design.md#making-a-workspace) | Otherwise your own `jj squash` can stop jj in the copy. That happened after six of nine everyday commands. **The price:** one more row in your `jj log` while the copy lasts | A lock, which holds back only the agent. One hidden workspace from which Kiro Crew makes all copies. In a test it missed a `git commit` that jj hadn't seen, and in a repository copied with `cp -r` it made the copy in the original |
| **Copies for new work start from `trunk()`:** follow-ups, Bots and Slack channels. **Sub-agents and task runs start from your last finished change,** the one below yours | That's what they do in git today. Without a remote, `trunk()` is an empty commit. In a test, a copy from there had no files, and jj called it a success. So then the first group starts from your local `main`, or else from your last finished change too. If nothing is finished yet, no copy is made for either group, and the text says why | One start for all of them |
| **A folder is deleted only when jj has recorded every file in it,** and when you were told about every change that was made there. One ignored file, such as build output, is enough to keep it | `jj workspace remove` deletes ignored files without a word, and it deletes whatever folder has that workspace's name by then. So Kiro Crew [never runs it](technical-design.md#removing-a-workspace) | Trusting jj's exit code. It was 0 when a file was lost |
| **"Ask the agent to undo" takes back one operation, or what one turn did to your files,** and tries it first. It writes a message for your agent, and you send it or don't | Someone else may have worked since. In 124 cases, [the trial](technical-design.md#undo) always said what would really happen. The message has five signs at which the agent stops | `jj op restore`. It also drops what other workspaces did after that point. Plain `jj undo`, which can take your newest edits off the disk |
| **`kirocrew update` moves your own changes onto the new version,** after a trial. If one doesn't fit, it stops, as today | So the new version runs with your changes in it | A new change beside yours, as version 2 planned. It took your changes out of the running version |
| **Apps ask fixed questions, and can have a workspace made, moved and removed.** They never run jj | The parts of an app that do the work run in a sandbox where Kiro Crew refuses to start jj | A function that takes any jj command from a list, as version 2 had. [It would have been refused](technical-design.md#what-apps-can-call) where apps need it |
| **jj 0.47.1 or later** | 0.47.0 fixed three timing bugs between jj and git, and 0.47.1 came out the same day. Homebrew, cargo, mise and jj's own downloads have it. No released Debian or Ubuntu does | 0.46.0. It has every command the design needs, but [supporting it](technical-design.md#oldest-supported-jj) would cost a third CI run and those bugs. 0.48.0, which adds nothing the design needs |
| **A new jj runner beside git's code,** not a layer over both | There is no such layer today. About 420 places in 89 files that start git, `gh` or `glab` would have to move, and git users would gain nothing | One interface with a git part and a jj part |
| **No new page, no "Source Control", no screen for managing workspaces.** The tab is still called "Git", and a jj repository in it has the tag "jj" | Upstream [wants new pages as apps](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/AGENTS.md?plain=1#L270-L288). One tab can list several repositories | A jj page with buttons |
| **The branches are stacked on each other and on #52949,** instead of each on the latest upstream `main` | Most of them need code from an earlier one. Each one [moves onto `main`](pr-plan.md#how-they-go-upstream) when its turn comes | Every branch on `main` by itself, with its own copy of #52949 and PR 1 |

## What seven critical readings changed

Version 2.1 was read by seven critics, each with one point of view: a maintainer, a sceptic, someone who uses only git, someone who knows jj well, reliability, security, and what people see on screen. All seven said: accept, with changes. Nearly every point was tested again or looked up before it changed anything. These changed the most:

| What they found | What is different now |
|---|---|
| **Maintainer:** an issue can't carry work of this kind. Upstream parks such issues | The RFC comes first. It asks about reading, and writing gets one of its own |
| **Maintainer:** what protects a repository from agents comes too late | PR 11 goes right after PR 3 and PR 1a, which it builds on |
| **Sceptic:** with `.git`, jj's names over git's list are nearly enough | That's now PR 4a, and it's what stays if looks are turned down. It doesn't replace the goal |
| **Sceptic and jj user:** your own `jj squash` can stop jj in an agent's copy | Each copy gets a start of its own. After that, none of nine everyday commands did it |
| **Git only:** a note told people to run `jj describe`, which puts their new files on git's list | No text that a git user can see names a command that records something |
| **Git only and jj user:** the rule for who moved last was wrong in many cases | A new rule. It's right in 165 of 178 states, up from 125. The 13 wrong ones all say "git", so nothing is written there |
| **Reliability:** a stop at the wrong moment leaves half a copy, which then counts as a good one | Each step is written down first. A script stopped Kiro Crew and its command before every single change to the disk, [and nothing was lost](technical-design.md#what-was-tried) |
| **Security:** a folder could be swapped between the check and the deletion | It gets another name first, and is deleted a day later |
| **Security:** each look copied every new file into jj's store | It names them and leaves them alone |
| **Screen and jj user:** "Undo this" did harm on some rows | A trial first, and no button where it can't work |
| **jj user:** the update took your own changes out of the running version | It moves them along |

**Turned down,** with a test: that all copies are made from one hidden workspace of Kiro Crew's own. The reason is under [Decisions](#decisions).

**Then all seven read version 3,** and said that building can start. They still found things, and version 3.1 has them. These mattered most:

- **An agent's fix could get lost.** `jj absorb` can put it into the start of its copy, and that start is thrown away in the end. Now the start is put back after each turn, and the fix goes into the agent's own change.
- **A folder of your own could be deleted.** Kiro Crew knew its half-made copy by a number, and a disk can give that number to your new folder. Now it looks through the folder first.
- **Beside three busy agents,** 25 of 36 copies weren't made, because jj had two newest operations. Now all are.
- **The command that joins two versions of a change** could do nothing, or put the wrong changes together. The new one was right in 96 of 96 runs.
- **What one turn did** took in new files that you had made before it, and the undo would have taken them off the disk. Now they're left out.
- **The reason for PR 5b was wrong.** Kiro Crew shows today what a turn changed, except by a shell command. So 5b comes last before the pause.
- **The RFC** asks for phase 1 by itself, and who builds it.

**Then one more reader tried version 3.1,** mostly its commands, in states that the tests didn't have. Three of the commands could do harm there without a word. Version 3.2 has others:

- **To join two versions of a change** when one sits on top of the other. `jj converge` drops what both have in common then, and says that all went well. Now Kiro Crew looks for that state first, and names another command.
- **To repair a conflict further down** when the change above has one in the same file. The one command could put that whole change into the lower one. Now there are three commands, and both changes stay.
- **To undo one operation** when a bookmark was moved again after it. The bookmark then pointed to two changes. Now the agent stops there too.

**Version 3.3** has what three more things showed: a check of PR 3, a first run in the strict sandbox, and a reader of the RFC.

- **A `.jj` can come with a git repository.** Without a `.git` beside it, nothing keeps `git add .` from taking it along, and then every clone has it. Its folder looked like a jj repository, and hid the git repository around it. Now git answers there.
- **A search for a repository has to end where git's own ends.** The first version of PR 3 went on further up. Where a folder there is slow, such as a network share, each search waited for it.
- **PR 3 names no jj command any more.** The one it named gives a repository a `.git`. But if a second workspace has one already, git stops working in that workspace.
- **In the strict sandbox,** a look, a commit and a second workspace worked, in small repositories on one Linux computer.
- **The RFC asks four questions,** and all of them are about reading or about who builds it.

**The price of all this:** since version 2.1, the plan grew from 35 to 42 pull requests. The guess for its size went from 10,000 to 38,000 lines up to 13,550 to 45,000.

## Least sure of

1. **How much of this the maintainers want.** Upstream has no stated position on jj, and no issue asks for it. It merged [a fix that helps jj users](https://github.com/kirodotdev/KiroCrew/pull/47410), and [one pull request about jj](https://github.com/kirodotdev/KiroCrew/pull/52949) by the same contributor is open.
2. **jj in Kiro Crew's strict sandbox.** That's where Kiro Crew runs its own jj. A look, a commit and a second workspace worked there on 26 December, with both versions of jj. That was one Linux computer and small repositories. [Several things](technical-design.md#not-proven-yet) weren't tried there, such as a large repository, a jj in your home folder, and this design's own way of making and removing a copy. If a look fails, the page [shows less, and says so](technical-design.md#if-a-look-fails). If a write fails, stage 3, the update and most of Dev Fleet need another way to run jj.
3. **Whether a look is good enough.** It listed the right files each time jj agreed to look.
   - jj refuses when another workspace has rewritten the files of your change, and after a `git commit` with an edit that jj hadn't recorded. The page has [an answer for both](technical-design.md#if-a-look-fails).
   - What looks leave in jj's store stays there until someone runs `jj util gc`, which removes what is older than two weeks. Without `.git`, about 19,000 looks fill it so far that Kiro Crew stops asking jj. The page then says so, and the help page says what to run. One jj tool, jjui, looked every two seconds and [stopped doing it](https://github.com/idursun/jjui/issues/694).
   - Nobody has used it in Kiro Crew yet. Without `.git`, the list can be old during a long agent turn, and the page says so.
4. **Whether agents do better when they're told about jj.** It sounds obvious, and nobody has measured it. So PR 11 starts with a comparison, and gets shorter if it doesn't help.
5. **Who looks after it.** jj brings out a release every month, and the last six list 29 breaking changes. A job tries each new one and opens an issue when something breaks. Who reads that issue is [for this fork's owner to decide](pr-plan.md#pr-2-test-with-two-jj-versions), before PR 4a goes up. I recommend the owner.
6. **Which settings to pass to jj.** An earlier list passed all its tests and still missed some. With it, jj would have recorded files that you ignore. Now every setting that jj knows [has a decision](technical-design.md#settings), and a test keeps it so. A value that nobody tried could still change an answer.
7. **The order of stages 1 and 3.** Separate copies are where work goes missing, so one could argue they come first. They also delete folders, so I want jj's answers to be proven on screen before anything is deleted because of them.
8. **Speed.** In the strict sandbox, on one Linux computer, a read took 0.26 to 0.33 seconds, and the slowest start of all 0.66. Outside a sandbox, with 34,522 files, a look [took](technical-design.md#when-kiro-crew-reads) less than 0.3 seconds when one of them had changed. With 5,000 files that all had new content it took up to 1.8. Making a copy with the 34,522 files took 14 to 23 seconds. macOS and Windows weren't tried.

## Objections and answers

| Objection | Answer |
|---|---|
| **"Only 3% of people use jj."** | That number is for Arch Linux only, where people try tools early, so the real one may be lower. In November 2026 at least 402 people opened GitHub pull requests from branches that jj named, after 417 a year before. So jj has stopped growing by that count, which misses everyone who names their own branches. That's why stage 1 is mostly about not showing false things, and why there's a pause after stage 2 |
| **"With `.git`, jj's names over git's list would do."** | For most lists, yes. That's why PR 4a does just that. It isn't enough for the goal, which is jj's own answers, also without `.git`. And it leaves the list wrong in a merge |
| **"A third of this is for repositories without `.git`, and one command gives them one."** | True. The command is `jj git colocation enable`. The help page of PR 11 names it, and says when it does harm. The owner of this fork asked for both kinds. That part has [a row of its own](pr-plan.md#how-big-and-what-depends-on-what) in the sizes: 4,150 to 15,050 lines |
| **"What does this cost people who use git?"** | [Very little](#what-changes-if-you-use-only-git). The real cost is for maintainers: more code and texts to carry, for a small group |
| **"42 pull requests are too many, and too large."** | It is a lot for so few users. Twelve of them, with #52949, are the smallest useful set. The rest is split so that each one is useful if the next never comes, except two that only carry what others share. Size still counts against them. Of the outside pull requests that were merged or closed since 30 October, upstream merged 84% of those with 100 to 499 lines, and 26% of those with 5,000 or more. For people with only one or two so far, as here, it was 72% under 500 lines and 27% from 2,000 on. Larger ones also [took longer](pr-plan.md#merge-rates). So each one that could pass 1,000 lines says how it would be split again |
| **"Refuse in a jj repository, say why, and stop there."** | That would take away things that work. With `.git`, `kirocrew update` works in a jj checkout, and a git copy still works for someone who uses git in it. So if the RFC for phase 2 is turned down, the git copy stays. Some small fixes do refuse, where going on would do harm. A remote session, for example, no longer offers a second repository on top of yours |
| **"In jj workspaces every agent sees every change, so one can rewrite another's work."** | True, and git worktrees make that harder to do by accident. jj keeps every version, so the work can be found again. Kiro Crew keeps a folder whose files were rewritten from elsewhere, and the prompts tell agents to leave the changes of others alone (PR 11). That's advice, not a lock |
| **"Your page will lag behind the files."** | For moments, as git's does. The page looks when you open it, come back to it or press Refresh, and when an agent's turn ends. With `.git` it also looks when git sees a different list of files, as today. It always says when it last looked |
| **"Just tell agents to use jj."** | That is PR 11. It's cheap and comes early. It fixes nothing you see on screen, and nothing that Kiro Crew does by itself, such as making or deleting copies |
| **"It could be an app."** | Partly. A full jj page should be one. An app can't correct the project chip, the Files panel, or the code that makes separate copies |
| **"jj changes every month and isn't at 1.0."** | True. The design reads fixed fields, [with one exception](technical-design.md#finding-and-starting-jj). CI runs two pinned versions, and a job on a schedule tries the newest one, so a new jj can't turn someone else's pull request red |
| **"It depends on someone else's pull request."** | Yes. If #52949 merges, the rest builds on it. If it stalls for 14 days, we ask who should finish it, and its commits keep their author. The plan has [an answer for each way it can end](pr-plan.md#the-base-pull-request-52949) |
| **"Git worktrees are fine for separate copies."** | Not in a jj repository. In a test the copy had no jj, and it left an extra bookmark behind. An agent that was told to use jj can't work there |
| **"One more program in folders we don't trust."** | True, and it's the most serious cost. Kiro Crew runs jj in its strict sandbox, with limits on time and output. It doesn't start jj at all in a repository that belongs to another account, has settings inside its `.jj` folder, keeps its git data somewhere else, or has a `.jj` folder that git tracks |

## How sure these pages are

- **Seen:** most statements about today come from running Kiro Crew's own code or pages on test repositories, with jj 0.47.1.
- **Tested:** the statements about jj come from small scripts, run on 0.47.1 and 0.48.0. [They're here, with their results](checks/README.md), and with a list of what was tested without one.
- **Counted:** git commands and files in [upstream's source](https://github.com/kirodotdev/KiroCrew/tree/35b836b2a9b0aac900f6722d868dc1834b42df7e), and programs a minute by watching one open Git tab.
- **Guessed:** what maintainers will say. The sizes are guesses too, but from counted examples.
- **Tried once:** jj in the strict sandbox, on one Linux computer, in small repositories.
- **Not tried:** macOS, Windows and a real remote machine.
