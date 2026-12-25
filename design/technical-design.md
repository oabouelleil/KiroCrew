# Technical design

[Back to the summary](README.md)

How Kiro Crew recognises a jj repository, reads it, writes to it and cleans up. jj behaviour was tested on 0.47.1 and 0.48.0 unless a line says otherwise. [Three of the scripts, with their results](checks/README.md), are here to read or run.

- [Words](#words)
- [Five kinds of checkout](#five-kinds-of-checkout)
- [Recognising a repository](#recognising-a-repository)
- [Finding and starting jj](#finding-and-starting-jj)
- [Settings](#settings)
- [When Kiro Crew reads](#when-kiro-crew-reads) · [What each screen reads](#what-each-screen-reads)
- [Writing](#writing)
- [Making a workspace](#making-a-workspace) · [Removing a workspace](#removing-a-workspace)
- [Push](#push) · [Undo](#undo)
- [What can go wrong](#what-can-go-wrong)
- [Oldest supported jj](#oldest-supported-jj)
- [What still needs git](#what-still-needs-git)
- [Tests and CI](#tests-and-ci)
- [What reviewers asked for](#what-reviewers-asked-for)
- [Not proven yet](#not-proven-yet)

## Words

| Word | Meaning |
|---|---|
| Change | A commit that keeps its ID when you edit it. The change ID is made of letters |
| Working copy, `@` | The change you're editing now. `@-` is its parent |
| Bookmark | jj's branch. It doesn't move when you commit |
| `trunk()` | The main branch on the remote |
| Workspace | Another folder with its own working copy of the same repository |
| Operation | One entry in the list of everything jj did. Any of them can be undone |
| Record, or snapshot | jj copies the files on disk into `@`. Every ordinary jj command does this first |
| Read | This design's word for a jj command that shows only what is recorded |
| Look | This design's word for a jj command that also sees the files on disk, and still records nothing |

## Five kinds of checkout

| Kind | `.jj` | `.git` |
|---|---|---|
| Main folder, colocated | Folder | Folder |
| Main folder, jj only | Folder | None |
| Workspace of a colocated repository, jj's default since 0.46.0 | Folder, and `.jj/repo` is a file | File |
| Workspace of a colocated repository, made with `--no-colocate` | Folder, and `.jj/repo` is a file | None |
| Workspace of a jj-only repository | Folder, and `.jj/repo` is a file | None |

- `.jj/repo` tells a main folder from a workspace. In a workspace it's a file with the path of the main one.
- `.jj/repo/store/git_target` says where the git data is.
- All of this can be read without starting jj.
- **Only three of jj's own files are read:** these two, and the name of the [newest operation](#when-kiro-crew-reads). CI checks them on both versions, because jj may change them.

## Recognising a repository

1. **Walk up from the chat's folder.** Stop at the first folder that has `.jj` or `.git`.
2. **Only `.git`:** a git repository. Today's code runs unchanged.
3. **`.jj`:** a jj repository. If the same folder has `.git` too, check whether git moved last.
4. **Neither:** say that there's no repository.

**Did git move last?** In a colocated folder, git's `HEAD` and jj's `@-` normally name the same commit. Kiro Crew reads `HEAD` from its file and compares:

| `HEAD` and `@-` | What happened | What is shown |
|---|---|---|
| The same | Nothing unusual | jj's view |
| Different, and jj has never seen that commit | Someone typed `git commit`, or uses only git here and forgot the `.jj` folder | git's view, with a note, until the next jj command |
| Different, and jj still lists that commit | Someone typed `git switch` | The same |
| Different, and jj has replaced that commit | Another workspace rewrote it | jj's view |

- All six cases I tried gave the right row on both versions. On 0.48.0, the next jj command in that workspace also brings git's `HEAD` up to date. On 0.47.1 it stays behind, and the last row covers it.
- **Why git's view, when a [look](#when-kiro-crew-reads) finds the right commit here too?** Someone who went back to git expects branches and staged files, not change IDs. The price is that a jj user sees git's view for a while after an agent types `git commit`.

**Never run `git worktree add` in a jj repository.** jj doesn't work in the folder it makes.

## Finding and starting jj

- **Finding it.** Kiro Crew already has a rule for `gh`, `glab` and `az`: use a copy that your own user could run, and refuse one that belongs to another account, that anyone can change, or that is inside the project ([decided on 3 December](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/2026-12-03-pull-request-monitors-run-a-user-owned-gh-glab-or-az-by-default.md?plain=1#L8)). jj should get the same rule, and [the issue asks for that](pr-plan.md#what-the-issue-asks). The stricter rule for git accepts only system folders. It would miss a jj from Homebrew, cargo, mise or a download.
- **Version.** Read `jj --version` once and compare the three numbers. Too old is a reason of its own, and the text names both versions.
- **One runner.** In Kiro Crew itself, all jj commands go through one function: strict sandbox, fixed flags, a time limit, a limit on output, and only one write at a time per repository. A test fails if jj is started anywhere else. The pull request skill's scripts can't import it, so they get [one small command](pr-plan.md#pr-12-the-pull-request-skill-and-conductors-checks) that calls it.
- **Only local work runs there.** The strict sandbox [hides your sign-ins](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/architecture/security-deep-dive.md?plain=1#L98-L104), SSH keys included. A read, a look, a commit and a new workspace don't need them, and the follow-up card [makes its git worktree there](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/dashboard/handlers/worktree.py#L181-L191) today. Two things can need them:
  - *The fetch of `kirocrew update`* stays git's, with the checks it has now. Then `jj git import` takes over what git fetched. In a test, with and without `.git`, the new version was on disk afterwards, and edits that weren't recorded before were safe in their own change.
  - *A push* is started by an agent, in the agent's own sandbox.
- **Flags.** A read has `--ignore-working-copy --at-operation=@`. A look has `--no-integrate-operation`. Both have `--no-pager --color never`, and a template that prints JSON.
- **Fixed fields only, with one exception.** jj names the files it refused to record only in text meant for people. Kiro Crew needs those names, so CI checks that text on both versions.
- **Git LFS.** jj doesn't apply LFS. In a repository that uses it, jj would see every large file as changed. So Kiro Crew shows git's view there and says why.
- **Where the code goes.** [#52949](https://github.com/kirodotdev/KiroCrew/pull/52949) puts the runner beside the Git tab's code. PR 10 moves it to a shared place, because `kirocrew doctor` needs it too. The Git tab's jj answers go in a new file next to git's, and each route picks one at the start. Git's code isn't touched.

## Settings

jj reads your settings to decide what `trunk()` is, which files it leaves alone and who you are. Kiro Crew gives jj a settings folder of its own and passes in every setting that changes an answer.

| What jj is given | `trunk()` right? | Do files you exclude stay out of history? |
|---|---|---|
| An empty folder | No. It gives another commit, with no error | No |
| An empty folder, plus the value of `trunk()` | Not if it uses another alias of yours | No |
| Your settings as they are | Yes | Yes |
| **A folder of its own, plus every setting that changes an answer** | **Yes** | **Yes** |

- **Why not your settings as they are?** They also hold templates and aliases, which could change what Kiro Crew reads.
- **What is passed in:** all revset aliases, which include `trunk()` and `immutable_heads()`; your name and email; `snapshot.auto-track` and the size limit for new files; the working copy settings; and which commits are private.
- **How they're read:** one `jj config list`, kept until a settings file changes. It took 13 to 14 ms.
- **Repositories last used with a jj before 0.38.** Those versions kept settings inside `.jj`. The first newer jj that runs there [moves them](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/CHANGELOG.md?plain=1#L1444-L1451) to the settings folder it was given. If Kiro Crew's read did that, your own jj would no longer find them. So Kiro Crew doesn't start jj there. It names the file, so you can read it first. After your own jj has taken it over, Kiro Crew works normally.
- **Repositories where git tracks the `.jj` folder.** jj tells git to leave that folder out, so its files only get there when someone adds them on purpose. Kiro Crew shows git's view there and doesn't start jj.

## When Kiro Crew reads

jj learns about an edit when someone runs a jj command, and that command also records it.

- **Kiro Crew must not record by itself.** Recording adds an operation, and it puts new files into history, a `.env` file included.
- **Reading only what is recorded isn't enough.** After an agent has edited files, that list can be empty.
- **A look solves both.** With the option [`--no-integrate-operation`](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/CHANGELOG.md?plain=1#L1108-L1109), jj compares the files on disk and leaves the repository as it was.

| [Tested](checks/README.md) with and without `.git` | Result of a look |
|---|---|
| One file edited, one added, one ignored | The first two are listed. A read lists nothing |
| Before and after | The same: list of operations, jj's state, git's `HEAD` and index, branches and tags, files on disk |
| An ordinary jj command later | Records the edits as usual. No second version of the change |
| A new file that's too large to record | jj names it in a warning, so the page can say so |
| `git commit` was typed last | The right parent |
| The workspace is stale | An error. The page then shows what is recorded, and says so |
| What stays behind | A few small objects in jj's own store, with a copy of each edited or new file, as after any jj command. They aren't in your history, and an ordinary push leaves them out, but `git log --all` shows them. `jj util gc` removes those older than two weeks. jj doesn't run it by itself |

**When the page looks**

- You open the tab, come back to the window or press Refresh.
- An agent's turn ends.
- A timer finds that a small file changed: the name of jj's newest operation in `.jj/repo/op_heads/heads`, git's `HEAD`, or a settings file. In a test the name stayed the same after a read, an edit and a `git commit`, and changed after every jj command that did something.
- With `.git`, a timer also runs one `git status`, where today it runs 13 git programs. A new answer starts a look. So the list is never older than it is today.

**What to know**

- **Without `.git`, nothing announces an edit** in the middle of an agent's turn. The list is then as old as the last look or the last jj command. That's why the page shows the time, as in "No changes at 14:02". If people find it too old, the chat knows when an agent's tool writes a file, and that could start a look too.
- **Never on a timer alone.** Each look after an edit gives `@` another commit ID and leaves a little behind. A jj tool that looked every two seconds [took it back](https://github.com/idursun/jjui/issues/694). The page never shows that commit ID, only the change ID, which stays the same.
- **One look for everyone.** The chip, the header and the changed files share one command, and so do several pages with the same folder.
- **Two jj commands at the same moment** can leave a repository with two newest operations. The next ordinary jj command joins them, and in the test a look did too. So Kiro Crew counts them first. If there are two, it doesn't look, and it shows the reason.
- **Speed.** A read took 0.26 to 0.33 seconds in the strict sandbox, on a busy Linux computer. The limit is 1.5 seconds. With 5,000 files, a look took up to 0.1 seconds more than a read, outside a sandbox. In a very large repository it could pass the limit. Then the page shows what is recorded, and says so.

## What each screen reads

| Screen | What it asks jj | How | When |
|---|---|---|---|
| Project chip | `@`: change ID, bookmark, conflict, how far from `trunk()` | Look | As above |
| Git tab, header and changed files | The same command, plus the changed files of `@` | Look | As above |
| Files tree | The list of files, and the changed files from the header's command | Look | As above |
| Git tab, history | `@`, the changes after it and the newest ones before it | Read | When it's open and something changed |
| Git tab, operations | The newest operations: number, time, description | Read | Only when you open it |
| Git tab, since trunk | The difference from `trunk()` to `@` | Look | Only when you open it |
| File diff | The file in `@-` | Read | When the file is open |
| About, doctor | Bookmark and change of Kiro Crew's own checkout | Read | Once per visit |

**Which bookmark?** The nearest one at or below `@`. After a fetch there may be none, because the bookmark has moved ahead of your work. The chip then shows how far you are from `trunk()` instead: in a test, "3 ahead, 3 behind".

**What git ideas become:**

| git | jj |
|---|---|
| Current branch | The nearest bookmark, or the change ID |
| Uncommitted, staged, clean | "3 files changed", or "No changes at 14:02". jj has no staging area |
| Detached HEAD | Never shown. It's normal in jj |
| Ahead and behind | Changes in `trunk()..@` and in `@..trunk()` |
| Worktree | "jj workspace", always with both words, because Kiro Crew already uses "workspace" for something else |

## Writing

- **Never with `--ignore-working-copy`.** With it, jj doesn't see edits on disk, and it doesn't list files that are too large to record.
- **Always with `-m`.** Without it, jj opens an editor and waits.
- **No name, no commit.** jj doesn't read git's name and email. Without its own, it commits with no author, and [refuses to push that later](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/cli/src/commands/git/push.rs#L874-L883). So Kiro Crew checks first. If one of the two is missing, it writes nothing and shows the command that sets it.
- **Check, decide and write under one lock,** so that two chats can't act on the same old state. The lock covers one Kiro Crew. A pod has its own lock and its own record of folders. Between the two, only jj's own handling of parallel commands helps.
- **Check for conflicts after every write.** jj doesn't stop at a conflict. It exits with 0 and records it.
- **After a failure, read again.** Don't assume that nothing happened.
- **No bookmark until something is published.** Extra bookmarks are clutter in everyone's list. The one exception is the last step of a task run, which gets a branch today too.
- **Each write carries a mark,** `kirocrew.run=<id>`, that shows up in jj's list of operations. Undo uses it.

## Making a workspace

`jj workspace add --name <name> -r <start> <folder>`

| Who asks | Starts from | Why |
|---|---|---|
| Follow-up card, Bots, code channels | `trunk()` | New work shouldn't sit on your unfinished change |
| Isolated sub-agent, task run | `@-` | Today's meaning: your finished work, without the change in progress |
| Nobody | `@` | In a test, the copy broke with "The working copy is stale" as soon as the person edited again |

- **Always with `-r`.** The default start changed in 0.48.0.
- **With a `.git` file when the main folder has one.** That's jj's default, and tools that only know git keep working there.
- **jj starts git for that,** with the same limits as Kiro Crew's own git calls.
- **A record is written first,** with the kind, the path and the start, so that a copy cut off half way can be found and cleaned up.
- **An old copy is used again** only when jj has just recorded its files and its change is still empty.
- **Copies that exist already** as git worktrees keep working as they do today, until they're removed. The record says which kind each one is.
- **The person's yes** to a project's hooks and settings, and the project's AWS profile, carry over to the new folder. Today that works for git worktrees only.

## Removing a workspace

The hardest part of the design. Three things look safe and aren't:

- Asked from another folder, a workspace with a new edit looks **empty**.
- A file over 1 MiB isn't recorded, and `jj status` still exits with 0.
- `jj workspace remove` **deletes ignored files without a word**, also with exit code 0.

So Kiro Crew checks in this order. Every "no", every error and every time limit keeps the folder and says why.

| Step | Check | Keeps the folder when |
|---|---|---|
| 1 | Kiro Crew made this folder: its own record names it, and `jj workspace list` agrees | Either one doesn't |
| 2 | No chat, sub-agent or other program that Kiro Crew started is using it. It can't see your own editor or terminal | Something is |
| 3 | Run `jj status` **inside** the workspace. This records the latest edits | It fails, or says "stale" |
| 4 | Read what `jj status` lists as not recorded | It lists anything |
| 5 | Walk the folder and compare it with the files jj recorded | A file is left over. This finds ignored files, which jj never mentions |
| 6 | Check for limited checkouts (`jj sparse list`) and git submodules | There are any |
| 7 | Its change is empty, or its ID has been given to the person | Neither is true |
| 8 | `jj workspace remove <name>`, without `--ignore-working-copy` | jj refuses, for example because of a file over 1 MiB |
| 9 | Check that the folder and the name are gone | One is left. Say which |

- **A copy in which someone built the project stays,** because build output is ignored. Today's git version keeps such a folder too, for sub-agents, Bots and channels.
- **Never `jj workspace update-stale` before a check.** In a test it took a late edit off the disk and put it in a second version of the change.
- **Never delete the folder first.** In a colocated repository, git's own entry stays behind, and the next workspace with that name fails.
- **What is lost at worst:** nothing that jj recorded. Its operations keep every version, for all workspaces.

**Steps 3 to 9 were [tested](checks/README.md)** on throwaway repositories, one colocated and one jj only. Every answer was the same in both, on both versions:

| In the workspace | Result |
|---|---|
| Nothing was done | Removed |
| A new file | Removed, and the file was found again in its change |
| An ignored file | Kept, step 5 |
| A file over 1 MiB | Kept, step 4 |
| A new file, while automatic tracking is off | Kept, step 4 |
| Another workspace rewrote its change | Kept, step 3 |
| A limited checkout | Kept, step 6 |
| Someone cloned a git repository into it, or made a jj one | Kept, step 5 |

Not in that test: git submodules in step 6, a folder kept by step 7, and jj refusing in step 8.

**One gap is left.** Something can still arrive between step 5 and step 8. jj records once more before it deletes, so a normal edit was kept in the test. A new *ignored* file was lost. The gap lasts a moment, step 2 rules out Kiro Crew's own programs, and I know of no way to close it.

## Push

- **jj pushes through git,** so your sign-in, SSH keys and git's own server rules work as before.
- **The pull request skill shows first what would move,** with `jj git push --dry-run`.
- **`gh` needs two names.** Without a git branch it can't tell which pull request is yours. Kiro Crew passes the repository and the bookmark.
- **No force option is needed.** jj refuses a push when the remote has moved.

## Undo

- **Take back one operation:** find it by its mark, then `jj op revert <id>`. What others did since stays.
- **Never `jj op restore`.** It puts the whole repository back to one moment. In a test it also dropped work that another workspace had finished after that.
- **Never plain `jj undo`,** because the last operation may be someone else's.
- **A step of a task run is dropped with `jj abandon`.** That isn't an undo. It's one more operation, on a change that the run made itself.
- **For people:** each row in the list of operations has "Ask the agent to undo this". The panel has no button that changes a repository today, and this keeps it so.

## What can go wrong

Every reason gets its own text, in all languages, in the pull request that first shows it.

| Reason | What the person reads | With `.git` | Without |
|---|---|---|---|
| jj isn't installed | "jj isn't installed. Showing git's view." | git's view | "This is a jj repository. Install jj 0.47.1 or later to see it." |
| jj is too old | "jj 0.45.1 is too old. Kiro Crew needs 0.47.1 or later." | git's view | The text only |
| No sandbox here, as on a default Windows install | "jj can't run here, because this computer has no sandbox that Kiro Crew can use." | git's view | The text only |
| The jj that was found can't be used | "Kiro Crew found jj but can't use it", with its path and why | git's view | The text only |
| The repository belongs to another account, or has links inside `.jj` | "Kiro Crew doesn't run jj here", and which of the two it is | git's view | The text only |
| Settings inside `.jj`, as a jj before 0.38 kept them | "This repository brings its own jj settings, in `.jj/repo/config.toml`. Kiro Crew doesn't start jj here. Read that file before you run jj here yourself." | git's view | The text only |
| git tracks the `.jj` folder | "git tracks the `.jj` folder here, so its files came with the repository. Kiro Crew doesn't start jj here. Check that folder before you run jj here yourself." | git's view | Can't happen |
| Git LFS | "This repository uses Git LFS, which jj doesn't support." | git's view | The text only |
| jj reports an error, or a read is too slow or too large | "jj couldn't read this repository", "jj took too long", or "There is too much to show" | git's view | The text only |
| A look fails or takes too long | "Showing what jj recorded at 13:40. Newer edits may be missing." | What is recorded | The same |
| Two newest operations | "Two jj commands ran at the same time. Run any jj command here to join them." | git's view | The text only |
| The workspace is stale | "This workspace is out of date. Run `jj workspace update-stale` in it. Edits that jj hasn't recorded go into a second version of your change." | What is recorded | The same |
| jj doesn't know your name and email, from PR 13 on | "jj doesn't know who you are yet. Run `jj config set --user user.name "Your Name"`, and the same for `user.email`." | Nothing is written | The same |

- git's view always says that it's git's, because it describes the parent of your change.
- None of these cases counts as jj support.
- "No changes" appears only after a look, with its time. "Clean" never appears.

## Oldest supported jj

**0.47.1.** It came out on 4 November 2026. CI runs it and the newest release.

- **Why not 0.47.0?** It came out the same day. 0.47.1 is the one that Debian 14 and Ubuntu 27.04 have ([versions by system](https://repology.org/project/jujutsu/versions)).
- **Why not 0.46.0?** It has every command this design needs, and one of the inventories recommends it. Supporting it would cost:
  - Three timing bugs between jj and git, [fixed in 0.47.0](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/CHANGELOG.md?plain=1#L324-L334). They hit when git and jj work on the same colocated repository at once, which is what a running agent and a refreshing page do.
  - A third CI run, for as long as it's supported.
  - One more difference to work around: in 0.46.0 a template can't tell which workspace is the current one.
- **Why not 0.45.1?** It has no `jj workspace remove`, no workspaces with a `.git` file and no JSON objects in templates.
- **Why not 0.48.0?** Nothing here needs it.

Two rules make both versions behave the same: always pass `-r` to `jj workspace add`, and never count on `jj bookmark set` to refuse moving a bookmark backwards.

## What still needs git

| What | Why |
|---|---|
| Fetch, push and clone | Hosts speak git, and jj calls git for it. It needs git 2.42 or later |
| Pull requests, through `gh` | It's GitHub's tool. It gets the repository and bookmark by name |
| Installing apps and reading store lists | Kiro Crew makes these clones for itself, and nobody works in them |
| CI and releases | GitHub makes the checkout, and a release is a git tag |
| The settings files that Claude Code, Codex and Copilot load for themselves | Those programs decide |
| The comparison behind every diff | It compares two loose files and reads no repository |
| The build stamp | It's a git tree ID. jj's own git store has the same one |
| Git LFS, hooks and filters | They are git's features |

In a repository without `.git`, git can still read the store inside `.jj`, but only by commit ID. The store has no branch names. So Kiro Crew asks jj for the commit first.

## Tests and CI

- **The main test repository has no `.git`.** In a colocated one, git's answer can look right even when jj never ran.
- **Every kind of checkout** is tested: the five above, one inside another repository, and a plain git one as a control.
- **States:** empty, conflict, two versions of one change, merge, first commit, stale, no remote, another name for `trunk()`, a file that's too large, an ignored file.
- **A read or a look must not add an operation.** Every test of one compares the list of operations, git's state and the files before and after.
- **Git users see no change.** For plain git repositories, each route must return the same values as before. New fields may be there, but empty.
- **One test looks for jj anywhere outside the runner.**
- **A missing jj fails in CI** and skips on a contributor's computer.
- **Removing a workspace** has a test for each step in the table above, and one that stops Kiro Crew half way.

## What reviewers asked for

Reviewers raised these points on [#52949](https://github.com/kirodotdev/KiroCrew/pull/52949). Every branch here is checked against them before it goes up.

**Still open there.** These were notes. None of them blocks #52949.

| Point | Which pull request closes it |
|---|---|
| Start jj again only when its newest operation changed | PR 1 for the chip. Every later screen follows the same [rule](#when-kiro-crew-reads) |
| The change ID and the bookmark can be told apart, also when they're cut short | PR 1 |
| The change ID is a field of its own, not cut out of the text on screen | PR 1 |
| Screenshots of every changed state, tooltips included, and of a repository without `.git` | PR 1 for the chip, then each one that changes a screen |
| One search for the top of a repository, instead of a second copy of git's | PR 3 |

**Settled there, and kept here**

- **Finding jj:** look for it first, and [do no work without it](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7916965578). Look [only in absolute folders](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7741757374).
- **Links:** [check where a link leads](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7872105883) before following it. Check the folder that `.jj/repo` names [in the same way](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7867156720). On Windows, [junctions count as links too](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7750111718).
- **Sandbox:** run jj only where [a sandbox is really active](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7873080508), and [test with a real jj in it](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7719696248).
- **Time and size:** [limit what happens before jj starts](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7916965578), such as reading folders. Too much output [shortens the answer](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7931522581) and doesn't drop it.
- **Screen:** a button [copies what its name says](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7936872400).
- **Tests:** jj is [pinned by version and checksum](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7750111718). A test [fails, and doesn't skip](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7936872400), on the fault it's there for. The real program behind a version manager is [found before a test changes `HOME`](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7957003399).
- **The pull request itself:** [nothing outside the agreed goal](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7935696427), and a description that matches the code after every push.

## Not proven yet

- **Looks and writes in the strict sandbox,** where Kiro Crew runs its own jj. Only one read has been tried there. I expect both to work, because the follow-up card makes its git worktree there today. In the default sandbox on Linux, which is what agents get, commits and pushes from a jj workspace worked, with the main repository in another folder. The stricter levels weren't tried.
- **macOS and Windows.**
- **Very large repositories.** In a clone with 29,878 commits, the label for a change with no bookmark near took about 50 ms outside the sandbox, twice the usual. A look at more than 5,000 files wasn't timed.
- **Whether the list of settings to pass in is complete.**
- **How often two jj commands collide.** On 25 December, one repository with 18 workspaces had about 240 operations, and jj joined two newest operations twice. That's one day in one repository.
