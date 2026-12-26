# Technical design

[Back to the summary](README.md)

How Kiro Crew recognises a jj repository, reads it, writes to it and cleans up. jj behaviour was tested on 0.47.1 and 0.48.0 unless a line says otherwise. [The scripts, with their results](checks/README.md), are here to read or run. That page also says what was tested without one.

- [Words](#words)
- [Six kinds of checkout](#six-kinds-of-checkout)
- [Recognising a repository](#recognising-a-repository) · [Did git move last?](#did-git-move-last)
- [Finding and starting jj](#finding-and-starting-jj) · [Where git leaves something out](#where-git-leaves-something-out)
- [Settings](#settings) · [What apps can call](#what-apps-can-call)
- [When Kiro Crew reads](#when-kiro-crew-reads) · [If a look fails](#if-a-look-fails) · [What each screen reads](#what-each-screen-reads)
- [Writing](#writing)
- Separate copies: [making one](#making-a-workspace) · [removing one](#removing-a-workspace) · [after a stop](#after-a-stop) · [what was tried](#what-was-tried)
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
| `trunk()` | The main branch on the remote. Without a remote, it's the empty commit that every jj repository starts with |
| Workspace | Another folder with its own working copy of the same repository |
| Separate copy | The second folder that Kiro Crew makes for an agent. In a jj repository it's a workspace, in a git one a worktree |
| Operation | One entry in the list of everything jj did. Most of them can be [taken back](#undo) |
| Record, or snapshot | jj copies the files on disk into `@`. Every ordinary jj command does this first |
| Stale | jj's word for a folder whose files don't match what jj expects there. There are two causes. git moved `HEAD` and changed files: the next ordinary jj command repairs that by itself. Or another workspace rewrote the files of your change: then you run `jj workspace update-stale` |
| Read | This design's word for a jj command that shows only what is recorded |
| Look | This design's word for a jj command that also sees the files on disk, and still doesn't record them |

## Six kinds of checkout

| Kind | `.jj` | `.git` |
|---|---|---|
| Main folder, colocated | Folder | Folder |
| Main folder, jj only | Folder | None |
| Workspace of a colocated repository, jj's default since 0.46.0 | Folder, and `.jj/repo` is a file | File |
| Workspace of a colocated repository, made with `--no-colocate` | Folder, and `.jj/repo` is a file | None |
| Workspace of a jj-only repository | Folder, and `.jj/repo` is a file | None |
| Main folder whose git data is in another folder, made with `jj git init --git-repo` | Folder | None. `git_target` names the other folder |

- `.jj/repo` tells a main folder from a workspace. In a workspace it's a file with the path of the main one.
- `.jj/repo/store/git_target` says where the git data is.
- **The last kind gets a text and nothing else.** jj would write into a repository in another place, so Kiro Crew doesn't start it there.
- All of this can be read without starting jj.
- **To recognise a repository, only three of jj's own files are read:** these two, and the name and time of the [newest operation](#when-kiro-crew-reads). CI checks them on both versions, because jj may change them.

## Recognising a repository

1. **Walk up from the chat's folder.** Stop at the first folder that has `.jj` or `.git`.
2. **Only `.git`:** a git repository. git answers, as today.
3. **`.jj`:** a jj repository. If the same folder has a `.git`, check whether [git moved last](#did-git-move-last).
4. **Neither:** say that there's no repository.

**What keeps today's answers for git users**

- **Today's functions stay.** Each of the five that PR 3 touches looks for one more name on its own way up, and no further up than it goes today. In a repository without `.jj`, each gives the answer it gives now. The answers of `main` are recorded in a test before anything changes.
- **Only a `.jj` with a `.jj/repo` in it counts.** An empty folder of that name is nothing.
- **Beside a `.git`, a `.jj` that can't be read means git.**

**Where jj answers, never run `git worktree add`.** jj doesn't work in the folder it makes. Where jj doesn't answer, [git still makes the copy](#writing), as today.

### Did git move last?

This is only asked where `.jj` and `.git` share a folder. Both tools can move the repository there. git keeps a log of `HEAD`, and adds a line with the time each time `HEAD` moves. When jj moves it, the message of that line is exactly "export from jj". Kiro Crew asks in this order, and the first answer counts:

| # | Question | Then it was |
|---|---|---|
| 1 | Is this a `.git` that jj doesn't use, such as one from a later `git init`? | git, if the last line of git's log is newer than jj's newest operation. Without a log, git if `HEAD` is on a branch with a commit. Otherwise jj |
| 2 | Is the last line jj's, and does it name the commit that `HEAD` is at? | jj |
| 3 | Is `HEAD` on a branch with a commit, and no line of the log is jj's? | git. Someone tried jj there and stayed with git |
| 4 | Is `HEAD` on no branch, and did nobody switch since jj's last line? | jj. That's where jj leaves you, so a `git commit` there goes on from jj's work |
| 5 | Is the last line newer than jj's newest operation? Or was the whole folder copied since? | git. The log counts in whole seconds, so the same second is no answer |
| 6 | Is the file `HEAD` newer than jj's newest operation? | git |
| 7 | Ask jj: is git's `HEAD` a parent of `@`, or a commit that jj has replaced itself? | jj. If it's neither, git |

Only the last one starts jj, for one read. The rest read git's log, two small files, and the name and time of jj's newest operation. The log is `.git/logs/HEAD`, and for a workspace `.git/worktrees/<name>/logs/HEAD` in the main folder.

| What happened last | What is shown |
|---|---|
| Any jj command that records something, a merge, `jj new root()` and a new repository without a commit included | jj's view |
| `git status`, `git fetch` or `git gc` | jj's view. They don't move `HEAD` |
| `git commit`, `git commit --amend`, `git stash` or `git rebase`, where jj had left you on no branch | jj's view. The next jj command [takes it in](#what-can-go-wrong) |
| `git switch` or `git checkout`, and anything on a branch after that | git's view with a note, until jj records something |
| Someone tried jj once, left the `.jj` folder there and uses only git | git's view, from the start |
| Another workspace rewrote the parent of `@` | jj's view |

**[Tested](checks/README.md) in 106 states:** 100 are right, on both versions, 94 of them from files alone. The rule of version 2.2 of this design got 82 of them right. **The six wrong ones all say "git", so Kiro Crew writes nothing there:**

- Three are inside an agent's turn: `git checkout -b` with a commit, `git switch main`, and that with a merge. In the files they look the same as "the person went back to git". The prompt was written when the chat started, so it goes on naming jj, and it says: "If you typed a git command that moved `HEAD`, run `jj status`." After that, jj's view is back.
- Two are a new repository before its first `jj new` or `jj commit`. jj's view begins with that.
- One is a jj user's repository on a branch, copied with `cp -r`.

**When the two can't be told apart, git's view is the answer.** It takes nothing from a git user and writes nothing. Someone who went back to git also expects branches and staged files, not change IDs.

**The note** says "This is git's view, because git was used here last." It names no command: of nine that I tried in a git user's checkout, seven put a new file into git's list, `jj status`, `jj describe` and `jj util gc` among them. You can close the note. It goes away by itself once jj's newest operation is seven days older than git's last move. It links to the help page, which says how jj's view comes back, and how to remove `.jj` for good.

**A setting turns jj's view off** (PR 1b). Then git answers wherever there is a `.git`, and jj doesn't start.

## Finding and starting jj

- **Finding it.** Kiro Crew already has a rule for `gh`, `glab` and `az`: use a copy that your own user could run, and refuse one that belongs to another account, that anyone can change, or that is inside the project ([decided on 3 December](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/2026-12-03-pull-request-monitors-run-a-user-owned-gh-glab-or-az-by-default.md?plain=1#L8)). jj should get the same rule, and [the RFC asks for that](pr-plan.md#what-the-rfc-asks). The stricter rule for git accepts only system folders. It would miss a jj from Homebrew, cargo, mise or a download, and no released Debian or Ubuntu has a new enough one.
- **Version.** Read `jj --version` when a `.jj` is first met, and again at Refresh or when that file changes. Compare the three numbers. Too old is a reason of its own, and the text names both versions.
- **One runner.** In Kiro Crew itself, all jj commands go through one function: strict sandbox, fixed flags, a time limit, a limit on output, and only one write at a time per repository. A test fails if jj is started anywhere else. [#52949](https://github.com/kirodotdev/KiroCrew/pull/52949) puts it beside the Git tab's code. [PR 1a](pr-plan.md#pr-1-run-jj-from-one-place-and-the-project-chip) moves it to a place that everything can use, before anything else needs it.
- **Two programs can't import it:**
  - *The scripts of the pull request skill* get [one small `kirocrew` command](pr-plan.md#pr-12-the-pull-request-skill-and-conductors-checks) that calls it.
  - *The program on a remote machine* is [one file that needs only Python 3.9](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/remote_session/workspace_tools.py#L1-L6). It carries a short list of its own: a jj that isn't inside the project, and its version. The checks on the repository: its owner, links, settings that came with it, and a `.jj` folder that git tracks. A settings folder of its own and the same fixed flags. Limits on time and output. A test gives both the same repositories and compares the answers. The rule that jj runs only in a sandbox [has to be settled for that machine first](pr-plan.md#pr-23-remote-sessions).
- **Only local work runs there.** The strict sandbox [hides your sign-ins](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/architecture/security-deep-dive.md?plain=1#L98-L104), SSH keys included. A read, a look, a commit and a new workspace don't need them, and the follow-up card [makes its git worktree there](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/dashboard/handlers/worktree.py#L181-L191) today. Two things can need them:
  - *The fetch of `kirocrew update`* stays git's, with the checks it has now. Then `jj git import` takes over what git fetched, and the update goes on from exactly the commit that was fetched.
  - *A push* is started by an agent, in the agent's own sandbox.
- **Flags.** A read has `--ignore-working-copy --at-operation=@`. A look has [two of its own](#when-kiro-crew-reads). Both have `--no-pager --color never`, and a template that prints JSON.
- **Fixed fields only, with one exception.** The text of `jj status` names the operation of a look, and the files that jj didn't record. No template has either. CI checks that text on both versions, and a line that doesn't fit counts as "can't tell".
- **Limits.** 1.5 seconds for a read or a look, and the page waits 2. After a read that took too long, one more gets ten seconds, because jj may have to build its index again. A write gets two minutes, and the step that fills a new copy with files gets ten.
- **One function writes every name.** jj reads a name on its command line as an expression, so a bookmark called `a|b` would mean two. Kiro Crew writes bookmarks as `exact:"…"` and files as `root-file:"…"`, with the name as a JSON string, and changes by their full ID. That was right for each name that was tried. Plain quotes weren't.
- **One function cleans every name and text before it's shown,** or put into a message for an agent. Branch names, file names and descriptions come from other people, and can hold line breaks or marks that turn the reading direction.
- **Where the rest goes.** The Git tab's jj answers go in a new file next to git's, and each route picks one at the start. Git's code isn't touched, with one exception: the files that jj makes up for a conflict are [left out of git's list](#if-a-look-fails).

### Where git leaves something out

git can be told to change a file on its way into the repository, or to leave it alone. jj knows none of this, so it would see such files as changed or deleted:

- **a filter,** such as Git LFS, from any of git's attributes files
- **a sparse checkout** that git made
- **the marks "skip-worktree" and "assume-unchanged"** on single files

There, Kiro Crew shows git's view with the reason. It doesn't look and it doesn't write. It asks before every look and every write, because any of these can change at any time. In a clone with 34,522 files that took about 0.1 seconds.

## Settings

jj reads your settings to decide what `trunk()` is, which files it leaves alone and who you are. Kiro Crew gives jj a settings folder of its own, with a link to your git settings, and passes in every jj setting that changes an answer. PR 1a brings this, so every later pull request has it.

| What jj is given | `trunk()` right? | Do files you exclude stay out of history? |
|---|---|---|
| An empty folder | No. It gives another commit, with no error | No |
| An empty folder, plus the value of `trunk()` | Not if it uses another alias of yours | No |
| Your settings as they are | Yes | Yes |
| A folder of its own, plus every jj setting that changes an answer | Yes | No. It doesn't see your global ignore file in `~/.config/git` |
| **The same, and a link to your git settings folder** | **Yes** | **Yes** |

- **Why not your settings as they are?** They also hold templates and aliases, which could change what Kiro Crew reads.
- **Why the link?** jj looks for git's settings folder beside its own. The folder has a link to yours, so your global ignore file counts. `HOME` stays yours, for `~/.gitconfig`. In a test without the link, making a separate copy put an ignored file into the person's own change, and jj didn't mention it. With the link, the file stayed out.
- **What is passed in:**
  - all revset and fileset aliases, `trunk()` and `immutable_heads()` included
  - your name and email, and the names that jj notes with each operation
  - which new files are recorded and how large they can be, and the working copy settings
  - which commits are private, whether jj keeps commits that git no longer names, whether a commit carries its change ID, and what jj notes when git brings another version of one
  - which bookmarks are tracked
  - when a merge is a conflict, and which markers you get in your files
  - for the changes that [a task run](pr-plan.md#pr-16-task-runs) finishes: the lines that you let jj add to each description, such as `Signed-off-by`
- **One kind of alias is dropped:** one with the name of a function that Kiro Crew's own questions use, such as `tags()` or `heads(x)`. With it, jj would answer another question, without an error. The log says so. The ones that jj ships as aliases for people to change stay, `trunk()` among them.
- **Where Kiro Crew's own jj goes its own way:**
  - It doesn't sign commits. The jj commands that an agent types follow your own settings.
  - `snapshot.auto-update-stale` is left out. In a test with it, `jj status` took newer edits off the disk and put them in a second version of the change, and nothing said that the workspace was stale. So a [removal](#removing-a-workspace) would have gone on.
  - `experimental-advance-branches` is left out, because Kiro Crew moves no bookmark that nobody asked it to move.
  - A value that you set for one command only, such as `jj log`, doesn't count, because `jj config list` doesn't show it.
- **Is that all of them?** `jj util config-schema` prints every setting that jj knows, about 150. Each one has a decision: passed in, set by Kiro Crew, or left out on purpose. A test in PR 1a fails when one has none, so a new jj can't bring one unseen.
- **How they're read:** one `jj config list` in the repository's folder, with a template that prints one line of JSON for each setting, because a value can go over several lines. It's the only command that sees your settings, and it prints them. In a repository that was copied with `cp -r` or came from another computer, it also does what your own next jj command would do there: jj makes a new entry for it in your settings folder. It took 13 to 14 ms. Kiro Crew keeps the answer until one of the settings files changes: yours, the repository's or the workspace's.
- **How they're passed in:** in one file, with `--config-file`. jj writes the command line of every operation into its list, and people read that list. In a test, a line had 637 characters with the settings on it, and 167 with the file. Only the [mark](#writing) stays on the command line.
- **One settings folder for each checkout.** jj puts an ID into a repository that has settings of its own. In a test, someone copied such a repository with `cp -r`, and Kiro Crew's jj was the first to run in the copy. With one folder for all checkouts, jj gave the copy a new ID, and the person's own jj no longer found their settings there. With a folder for each checkout, it did.
- **Repositories last used with a jj before 0.38.** Those versions kept settings inside `.jj`. The first newer jj that runs there [moves them](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/CHANGELOG.md?plain=1#L1444-L1451) to the settings folder it was given. If Kiro Crew's read did that, your own jj would no longer find them. So Kiro Crew doesn't start jj there. It names the file, so you can read it first, and the help page says how your own jj moves it. After that, Kiro Crew works normally. jj [leaves a link](https://github.com/jj-vcs/jj/blob/d16ee1fc88a72c54142241b079a34bbf3b033bc0/lib/src/secure_config.rs#L286-L316) in the file's place, or a copy on Windows, and Kiro Crew accepts that one once the repository has an ID. In a test, with and without `.git`, a read, a look and `trunk()` were right, and the person's own jj still found its settings. A [note in jj's code](https://github.com/jj-vcs/jj/blob/d16ee1fc88a72c54142241b079a34bbf3b033bc0/lib/src/secure_config.rs#L324-L325) says that 0.49 may only warn about such a file, and no longer move it.
- **Repositories where git tracks the `.jj` folder.** jj tells git to leave that folder out, so its files only get there when someone adds them on purpose. Kiro Crew doesn't start jj there.

## What apps can call

Apps use Kiro Crew through its SDK, not through its inner code. Two things are added there:

| | `repository_kind(path)`, in [PR 19a](pr-plan.md#pr-19-make-live-and-what-apps-can-ask) | A few fixed questions, in PR 19b |
|---|---|---|
| What it does | [Walks up](#recognising-a-repository) and reads files. It never starts jj | Kiro Crew's gateway runs the jj command through the runner, and gives back fixed fields |
| What it takes | A folder | A folder and the name of the question, such as "the workspaces" or "how far behind is each". An app never passes a jj command |
| What it gives back | `git`, `jj` or nothing, the top folder, whether jj uses a `.git` there, whether it's a second workspace, and [which tool moved last](#did-git-move-last), if the files alone can tell | The fields of that question |
| When it can't | It still says `jj` when jj is missing or git moved last, because the folder is still a jj repository | The reason, as under [What can go wrong](#what-can-go-wrong) |

- **Why doesn't an app run jj itself?** The parts of an app that do the work, such as Dev Fleet's list, its fetch and its rebase, run in Kiro Crew's standard sandbox, and the runner starts jj only in the strict one. An earlier version of this design had a function that runs any jj command from a list. It would have been refused in just those places.
- **The questions are settled together with the first app that needs them,** so 19b goes to review beside a draft of [PR 20a](pr-plan.md#pr-20-dev-fleet). They aren't in the first RFC.
- **Making and removing a workspace** go through the same functions as Kiro Crew's own copies, so an app can't skip a check.
- **Fetching stays git's,** with the function that apps already have.

## When Kiro Crew reads

jj learns about an edit when someone runs a jj command, and that command also records it.

- **Kiro Crew must not record by itself.** Recording adds an operation and puts your new files into your change. That should happen when you or your agent run jj, and not because a page is open.
- **Reading only what is recorded isn't enough.** After an agent has edited files, that list can be empty.
- **A look solves both.** With the option [`--no-integrate-operation`](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/CHANGELOG.md?plain=1#L1108-L1109), jj compares the files on disk with your change and keeps the result to itself.

**A look is two commands:**

1. `jj --no-integrate-operation --config=snapshot.auto-track='none()' status`. When something changed, its text names the operation that it kept to itself. It also names your new files. The second option keeps it from copying them.
2. One read at that operation. It has every list that the page needs, at the same moment: the changed files, the text of a file, the history, and everything since `trunk()`.

**What a look leaves behind** is what `jj status` leaves, or less. It adds nothing to your change, your history or an ordinary push. It leaves copies of edited files in jj's store: about 5 small files for each look after an edit, and 11 without `.git`. Until jj records your newest edits, every look also leaves one commit that `git log --all` shows, because jj keeps it under a name of its own.

| [Tested](checks/README.md) with and without `.git` | Result of a look |
|---|---|
| One file edited, one added, one ignored | The first is listed as changed. The second is named as "jj doesn't track this yet". A read lists nothing |
| Before and after | The same: list of operations, jj's state, git's `HEAD` and index, branches and tags, files on disk |
| Only a new file | Nothing is left behind |
| An ordinary jj command later | Records the edits as usual. No second version of the change |
| `git commit` typed last, with no file changed | The right parent |
| `git commit` typed last, with an edit that jj hadn't recorded | An error, "The working copy is stale". An ordinary jj command then works. [What the page shows](#if-a-look-fails) until then |
| Another workspace rewrote the files of your change | The same error. If only a description was rewritten, the look works |
| One edit, then five looks | Five commits in `git log --all`, one for each look |
| Ten edits, with a look after each | `git log` still had 3 commits, and `git log --all` had 10 more. An ordinary `git push` sent the 3. `jj util gc` removes such leftovers when they're older than two weeks. jj doesn't run it by itself |
| An edit inside a git submodule | Nothing. jj doesn't follow submodules, so with `.git` that row comes from `git status`, and without one the page says so |

**When the page looks**

- You open the tab, come back to the window or press Refresh.
- An agent's turn ends.
- A timer finds that a small file changed: the name of jj's newest operation in `.jj/repo/op_heads/heads`, git's `HEAD` and its log, or a settings file. In a test the name stayed the same after a read, an edit and a `git commit`, and changed after every jj command that did something.
- With `.git`, a timer also runs `git status`, as today. A new answer starts a look. So the list is never older than it is today.

**Fewer programs than today, but not one.** An open tab runs 13 git programs each time its timer fires now. The questions about branches and commits go away, because jj's one answer has them. The [checks before each `git status`](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/dashboard/file_api/git_panel.py#L520-L592) stay: does git accept this folder, is `HEAD` usable, and do the repository's settings name hooks or filters? PR 4b counts what is left.

**What to know**

- **Without `.git`, nothing announces an edit** in the middle of an agent's turn. So during a turn the page says "The agent is working. This list updates when it's done." Otherwise it says how long ago it looked. If people find that too old, the chat knows when an agent's tool writes a file, and that could start a look too.
- **Looks add up.** In a test, 100 looks after an edit left 495 more files and folders below `.jj` with `.git`, and 1,070 without. #52949 [refuses a repository](https://github.com/kirodotdev/KiroCrew/blob/a35923c70140f96c8491f26607093990ad666f82/src/kiro_crew/dashboard/handlers/files.py#L1335-L1337) with more than 200,000 of them, so about 19,000 looks get there without `.git`. The page then [says so](#what-can-go-wrong). `jj util gc` and then `jj debug reindex` take away what is older than two weeks, and leave jj's list of operations whole. The help page names both.
- **Never on a timer alone.** Each look after an edit gives `@` another commit ID and leaves a little behind. One jj tool, jjui, looked every two seconds and [stopped doing it](https://github.com/idursun/jjui/issues/694). The page never shows that commit ID, only the change ID, which stays the same.
- **How often jj starts for one look:** twice, or three times when the files alone can't say [who moved last](#did-git-move-last).
- **One look for everyone.** The chip, the header, the files and the history share it, and so do several pages with the same folder.
- **Two jj commands at the same moment** can leave a repository with two newest operations. The next ordinary jj command joins them. A look would do that too, so Kiro Crew counts them first. While there are two, the page keeps its last answer with the time, and looks again as soon as the small file changes. If it has no answer yet, it reads one of the two by its ID, which joins nothing. It says something only when there are still two after a minute.

**How long a look takes.** In the strict sandbox, one read took 0.26 to 0.33 seconds, on a busy Linux computer. Outside a sandbox, in a clone with 34,522 files and 29,931 commits:

| What changed since jj last recorded | A look | If it copied new files too |
|---|---|---|
| Nothing | 0.07 to 0.13 s | 0.06 to 0.17 s |
| One file | 0.10 to 0.27 s | 0.09 to 0.30 s |
| And 10,000 new files that nobody ignored | 0.13 to 0.21 s | First 6.9 and 8.0 s, then 1.2 to 1.4 s |
| Every file has a new time and the old content | 0.6 to 1.4 s | 0.9 to 1.9 s |

Those are the times of `jj log` as a look. `jj status` took 0.24 and 0.26 seconds with the 10,000 new files. git's own `git status` took over 3 seconds in the same clone.

**A look that is stopped isn't wasted,** because jj keeps what it has stored so far. In a test with 15,000 rewritten files, seven looks were stopped after 1.5 seconds each, and the eighth finished. So the page tries up to four times, and goes on at the next reason to look. PR 4b counts again inside the sandbox, where everything starts more slowly. Until a look succeeds, the page shows the next best thing.

### If a look fails

A look has to write into jj's store, and a read doesn't. Only a read has been tried in the strict sandbox. If looks fail there, the sandbox isn't opened up for them. The page then shows less. That is also what PR 4a shows before PR 4b brings looks, and what is shown after a `git commit` that jj hasn't taken in:

| | The change, its description and bookmark | The changed files |
|---|---|---|
| With `.git` | From a read | From the `git status` that runs anyway. It compares the files on disk with the parent of your change, so your newest edits are in it. If the parent has a conflict, jj hands git made-up files: three or more for each file in the project, and a readme. [Small fix 4](pr-plan.md#before-pr-1-one-list) leaves them out of that list, and never a file of your own with such a name. If your change is a merge, git compares it with one parent only: in a test, one edit gave five rows. There the page shows the list below instead |
| Without `.git` | From a read | What jj has recorded, with its time and "Newer edits may be missing" |

The same goes for the chip and Files (PR 7). "Since trunk" (PR 6) then shows what jj has recorded.

Two later parts need a look too. Without one, a pod's stamp is unknown and the pod builds again (PR 18), and a cloud launch stops and says why (PR 24).

**A read can write one file.** In a repository that has settings of its own, jj writes its ID file again when it first meets Kiro Crew's [settings folder](#settings). The ID stays the same. If the sandbox doesn't allow that, jj stops with an error, and the page shows git's view or the reason.

## What each screen reads

| Screen | What it asks jj | How | When |
|---|---|---|---|
| Project chip | `@`: change ID, bookmark, how far from `trunk()`. Conflicts in `trunk()..@` | Read. From PR 4b on, the look of the tab | As above |
| Git tab, header | The same, and the description | As the chip | As above |
| Git tab, changed files | The changed files of `@`, new files, and each conflict in `trunk()..@` | Look | As above |
| Files tree | The list of files, and the changed files from the look | Look | As above |
| Git tab, history | Your own list, `revsets.log`. Without one, jj's: `@`, the changes after it and the newest ones before it | Read at the look's operation | When it's open and something changed |
| Git tab, what the agent did | The files that changed since the turn began: `jj diff --from 'at_operation(<ID>, @)' --to @`. The ID is from the look at the start of the turn | Read | When you open that turn |
| Git tab, operations | The newest operations: number, time, description, the files each one changed, and whether it's [Kiro Crew's](#writing) | Read | Only when you open it |
| Git tab, since trunk | The difference from the place where your work left `trunk()`: `--from 'fork_point(trunk() \| @)' --to @` | Read at the look's operation | Only when you open it |
| File diff | The file in `@-`. In a merge, `@-` is two changes. Then the left side comes from `jj diff` with all lines, which compares with both parents merged | Read | When the file is open |
| About, doctor | Bookmark and change of Kiro Crew's own checkout | Read | Once per visit |
| Code tab of a Slack channel (PR 17b) | One difference for each helper: from the channel's start to the `@` of the helper's workspace | Look, in each helper's folder | When it's open and something changed |
| Build stamp (PR 18) | The commit of `@`. git then reads its tree ID from the store | A look that also copies new files | When a pod starts, or when its build is checked |
| Questions of an app (PR 19b) | [What the question says](#what-apps-can-call) | Read or look | When the app asks |
| Files for a cloud crew (PR 24) | The list of files in `@`, and whether any has a conflict | Look. New files are named, and you choose | Once, at the launch |

- **The build stamp needs a look that sees new files.** In a [test](checks/README.md), a read gave the tree without the newest edits, so a pod would call an old build current. A look gave the tree of the files on disk.
- **In a merge whose parents conflict in a file,** the left side has conflict markers, and the page says why.
- **The place where your work left `trunk()`** is right also after a fetch and after a merge from `main`. A difference from `trunk()` itself would show other people's new work backwards.

**Which bookmark?** The nearest one between `trunk()` and `@`: `heads((trunk()..@) & bookmarks())`. If there are several, the chip says "4 bookmarks". If there is none, it shows how far you are from `trunk()`, as "↑3 ↓3". Your current change counts only when something is in it. **Without a remote it shows no distance,** because it would count every commit you ever made.

**The conflict sign covers `trunk()..@`,** not only `@`. In a test, someone fixed the file, and `@` had no conflict any more. The change below still had one, and `jj git push` refused.

**What git ideas become:**

| git | jj |
|---|---|
| Current branch | The nearest bookmark, or the change ID |
| Uncommitted, staged, clean | "3 files changed" or "No files changed", and beside it "Checked 8 min ago". jj has no staging area |
| Detached HEAD | Never shown. It's normal in jj |
| Ahead and behind | Changes in `trunk()..@`, without `@` while it's empty, and in `@..trunk()`, if there is a remote |
| Worktree | "jj workspace", always with both words, because Kiro Crew already uses "workspace" for something else |

## Writing

**Kiro Crew's own jj writes only where jj answers.** Where [git moved last](#did-git-move-last), [jj can't run](#what-can-go-wrong) or [git leaves something out](#where-git-leaves-something-out), and there is a `.git`, a separate copy and the update stay git's, as today. A line in the new chat says that jj doesn't work in that copy. Without `.git` there's no copy, and the text says why.

In a test, someone had tried jj once and gone back to git, with an edit and a new file that they had never added:

| Kiro Crew runs | Their next `git commit -a` | Their checkout |
|---|---|---|
| Nothing, a look, or `git worktree add` | Has the edit | As before |
| `jj workspace add`, for a separate copy | **Also has the new file** | On their branch |
| `jj git import` and `jj new main@origin`, for an update | Not tried | On no branch. A commit that they hadn't pushed is off the disk, and still on `main` |

- **Never with `--ignore-working-copy`.** With it, jj doesn't see edits on disk, and it doesn't list files that are too large to record. There's one exception: dropping the [start of a removed copy](#removing-a-workspace), which no folder uses any more.
- **Never your new files.** In your own folder, a command of Kiro Crew's leaves automatic tracking off, so your new files stay unrecorded. Edits of files that jj knows are recorded, as with any jj command.
- **Always with `-m`.** Without it, jj opens an editor and waits.
- **No name, no commit.** jj doesn't read git's name and email. Without its own, it commits with no author, and [refuses to push that later](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/cli/src/commands/git/push.rs#L874-L883). So Kiro Crew checks first. If one of the two is missing, it writes nothing and shows the commands that set them.
- **Check, decide and write under one lock,** so that two chats can't act on the same old state. The lock covers one Kiro Crew. A pod has its own lock and its own record of folders. Between the two, only jj's own handling of parallel commands helps.
- **Check for conflicts after every write.** jj doesn't stop at a conflict. It exits with 0 and records it. Before a write that moves your own change, [try it first](#undo).
- **After a failure, read again.** Don't assume that nothing happened.
- **No bookmark until something is published.** Extra bookmarks are clutter in everyone's list. The one exception is the last step of a task run, which gets a branch today too.
- **Kiro Crew notes the ID of each operation it makes,** in its own records. That list decides what is Kiro Crew's. Each write also carries a mark, `--config=kirocrew.run=<id>`. jj ignores that setting and keeps it with the operation, so a person can see in `jj op log` who it was. The mark is only a hint, because anyone can type it.

## Making a workspace

| Who asks | Starts from | Why |
|---|---|---|
| Follow-up card, Bots, code channels | `trunk()` | New work shouldn't sit on your unfinished change |
| Isolated sub-agent, task run | `@-`. If that is the empty first commit, no copy is made | Today's meaning: your finished work, without the change in progress |

**Without a remote, `trunk()` can't be the start.** It's then the empty first commit. A copy from there had no files, and jj reported success. So the first group starts from the first of these that exists:

1. `trunk()`, if it isn't that empty commit
2. your local `main`
3. `@-`, your last finished change

jj finds it with one expression: `coalesce(trunk() ~ root(), present(main), @- ~ root())`. A notice at the top of the new chat, or the Bot's or channel's first note, says which one it was. This [gave the right files](checks/README.md) in five repositories: two without a remote, one that was git's before, and clones whose main branch is `main` or `develop`.

**If there is nothing to start from,** nobody has finished a change yet. Then no copy is made, for either group, and the text says why.

**A copy never sits on a change of yours.** If it did, jj would treat it as part of your work. In a test, the person typed nine everyday commands in their own folder, one at a time. After six of them, `jj squash` and `jj absorb` among them, the copy was stale: jj stopped working in it until someone ran `jj workspace update-stale`, and that took a new file off the copy's disk. So a copy whose start you can still rewrite gets **a start of its own**: one change with the same files, on the newest one below that nobody can rewrite. Then all nine left the copy alone, and seven commands of the agent, a rebase onto `trunk()` included, left the person's side alone. jj gives [the same reason](https://github.com/jj-vcs/jj/blob/v0.48.0/cli/src/commands/workspace/add.rs#L74-L80) for where its own new workspaces start since 0.48.0.

- **What it's called:** `private: start of the separate copy "<title>"`. Those rows show up in your `jj log`, so each says what it is. "private:" is the word that jj's own help uses for changes that shouldn't be pushed: if you have set `git.private-commits` as in that example, jj refuses to push it, or anything on top of it.
- **Taking the work over:** `jj rebase -s <the first change of the work> -o default@-`. That was right in 12 of 12 tries. The copy's note says this, and that the "private:" change stays behind.

**The steps.** Everything happens under Kiro Crew's lock for that repository, after [clearing](#after-a-stop) what an earlier try left.

1. **Is something at that place already,** or does git have an entry for it? Then no copy is made, and nothing is touched. The folder goes where today's git worktree goes, with the same name: `<repository>-wt-<title>`. The workspace gets the title and six random letters, and a name is never used twice.
2. **Write the record,** with the state `making`. Make the empty folder, and note its identity: the number that the disk gives it. Note which part of the repository you have checked out, because the copy gets the same part.
3. **`jj workspace add`, without files,** at the newest change below the start that nobody can rewrite. It's the only command in your own folder, and it's short. It gets `--colocate` when your folder has a `.git`, so that tools that only know git keep working there.
4. **In the copy: go to the start.** `jj new <start>`, or the start of its own: `jj restore --from <start>` and `jj commit`.
5. **In the copy: `jj sparse reset`,** which writes the files. It takes the longest and holds no lock that others wait for.
6. **Look at the result.** `jj status` finds no changes, the folder has the right name, and the files on disk are those of the start. Only now the state is `made`, and only now an agent may start.

After each turn in the copy, Kiro Crew runs `jj status` there and notes jj's newest operation. So a folder that someone deletes by hand loses nothing from before the last turn.

**Why two commands instead of one?** jj holds a lock while it makes a workspace, and every other jj command waits for it. In the clone with 34,522 files, one command took 16 and 18 seconds, and a look beside it waited 14.6 and 17.1 seconds. With two, a copy took 14 to 23 seconds, and of 292 looks beside it none waited a second.

**What the start can bring,** all tested:

- *A conflict in it:* the copy's files have conflict markers, and jj reports success. The notice says so.
- *Two versions of your local `main`:* jj stops with "Name `main` is conflicted". No copy is made, and [the text](#what-can-go-wrong) says how to keep one of them.
- *A main branch with another name,* such as `trunk`, and no remote: it isn't found, so new work starts from your last finished change. The notice says that too.
- *A git submodule:* its folder is empty in the copy, as it is in a new git worktree.

**What a copy costs you**

- Your edits of files that jj knows are recorded when it's made. If you sign your changes, that one has no signature until your next jj command that changes it.
- One more row in `jj log` while it lasts, and two with a start of its own.
- If your own folder is stale, no copy is made, and the text names the command.

**Copies that exist already** as git worktrees keep working as they do today, until they're removed. The record says which kind each one is. **Your yes** to a project's hooks and settings, and its AWS profile, carry over to a jj workspace exactly as they do to a git worktree today, and no further (PR 13a).

## Removing a workspace

The hardest part of the design. Three things look safe and aren't:

- Asked from another folder, a workspace with a new edit looks **empty**.
- A file over 1 MiB isn't recorded, and `jj status` still exits with 0.
- `jj workspace remove` **deletes ignored files without a word**, and it deletes whatever folder has that name by then. In a test, two workspaces had swapped their names.

So Kiro Crew never runs that command. It gives the folder another name first, checks it there, and deletes it a day later. Every "no", every error and every time limit gives the folder its old name back, and the card says why.

| Step | What happens | The folder stays when |
|---|---|---|
| 1 | Is it ours? The state is `made`, it's still the same folder by its number, and jj knows it by our name | Any of the three is a no |
| 2 | Is it in use? By a chat, a sub-agent or another program that Kiro Crew started. It can't see your own editor or terminal | Something uses it |
| 3 | The state is `removing`. The folder gets a new name beside the old one: `<folder>.removed-<six letters>` | It can't be renamed, as can happen on Windows while a file in it is open |
| 4 | `jj status` in it. This records the latest edits, new files included | It fails, or says "stale" |
| 5 | Does that name a file as not recorded? | It does |
| 6 | Walk the folder and compare it with the files that jj recorded. This finds ignored files, which jj never mentions | A file is left over |
| 7 | Is the same part of the repository checked out as at the start? | It isn't |
| 8 | Was the person told about every change that was made in it? | One is missing, or jj's list of operations can't tell |
| 9 | Ask for the name once more, and note every file with its size and time | The name changed |
| 10 | Leftover edits get the description `wip: left in the separate copy "<title>"`. Then `jj workspace forget`, `git worktree remove` for git's entry, and the copy's own start goes, if nothing sits on it. The state is `removed` | One of them fails. The next try goes on from there |

**A day later the folder is deleted.** Kiro Crew does that when it starts, when it makes or removes a copy, and in the clean-up that runs anyway. If a file in it is new or changed since step 9, the folder stays, and the card names that file. So a removed copy takes disk space for a day, and not for good.

- **What does "told" mean, for step 8?** The card with the ID and the description of each change was on your screen, or the message arrived in the channel. A note to the agent isn't enough. The card isn't folded, and has the command that gives a change a branch name: `jj bookmark create <name> -r <ID>`.
- **What counts as made in it?** Every change that the workspace's own operations made or altered. And every change between its start and its current one, except those that were there before the copy was made, and those that the main folder's change sits on. A change only counts while it's still there, and while no remote and no tag has it. So what a fetch brings in doesn't count.
- **Why both?** The current change alone says too little: after `jj commit` or `git commit` it's new and empty.
  - *The operations:* in a test, someone typed `jj new` with the old start after that. Then even the place was the old one, and only jj's list of operations still showed the work. It names the workspace of each operation, and puts the name in quotes unless it's a plain one: `"my copy"@`.
  - *The place:* after `git commit` on a branch in the workspace, a jj command in the main folder can take that commit in first. In the list it's then the main folder's.
- **When the list can't tell, the folder stays, and the text says why.** That's so when it no longer has the operation from before the copy was made, or the one from after its last turn, because someone cut it with `jj op abandon`. It's also so when a newer operation names no workspace, and after any error.
- **It can name a change of yours too,** and then the folder stays until you've been told about it. Three cases did that in a test:
  - The person typed `git commit` on a branch in the main folder, and the `jj status` of step 4 took it in.
  - Someone fetched in the workspace after upstream had rewritten the branch below the person's change, so jj moved that change.
  - Someone moved the workspace onto a change that the person had made since then and left aside.
- **It names nothing that jj never saw,** such as a `git commit` that someone left with `git checkout` before any jj command ran there. For a sub-agent's git worktree it's the same today: Kiro Crew [asks where its `HEAD` is](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/crewmate_worktree.py#L1117-L1124).
- **A copy in which someone built the project stays,** because build output is ignored. Today's git version keeps such a folder too, for sub-agents, Bots and channels.
- **Never `jj workspace update-stale` before a check.** In a test it took a late edit off the disk and put it in a second version of the change.
- **What is lost at worst:** nothing that jj recorded, as long as nobody cuts jj's list of operations and then runs `jj util gc`. This guards against accidents. It doesn't stop someone who wants to lose the work.

### After a stop

Kiro Crew can end at any moment, and so can the command that it was running. The record says how far it got. It's read when Kiro Crew starts, and before a copy is made or removed:

| State in the record | What happens |
|---|---|
| Any, and the command from before still runs | Nothing. It's left alone. The record has its process number and start time. A start time that couldn't be read means that the command was already over |
| `making` | All that this one try made is taken back. Nobody had been let in yet |
| `removing`, and jj has already forgotten the name | Step 10 is finished |
| `removing` otherwise | The folder gets its old name back |
| `made`, and the folder is gone | Someone deleted it by hand. The name and git's entry are cleared, and the card names the work that jj has |

- **git's entry is found in git's own files,** not with `git worktree list`. If git was stopped while it wrote one, that command fails, and so do `git branch` and `git worktree add`, in the whole repository. Kiro Crew removes that one half-written entry, if it's from its own try. Never `git worktree prune`: that can [drop the entries of other chats](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/dashboard/handlers/worktree.py#L711-L733).
- **git's lock files are never deleted.** If git was stopped with one in place, every later command says so. The text names the file, and when you may delete it.

### What was tried

[One script](checks/README.md) runs both procedures on throwaway repositories, with and without `.git`, on both versions. **The ordinary cases, all as wanted:**

| In the copy | Result |
|---|---|
| Nothing was done | Removed, and deleted a day later. The same title works again |
| A new file, or an edit | Kept, step 8. Once the person has seen it: removed, and their list says `wip: left in the separate copy "…"` |
| Work finished with `jj commit`, or with `git commit` where there is a `.git` | Kept, step 8. Then removed, and the work was found again by its ID |
| Work folded into the copy's start with `jj squash` | Kept, step 8 |
| Work finished, then `jj new` with the old start, also in a workspace whose name jj prints in quotes | Kept, step 8 |
| Work finished with `git commit` on a branch, and jj ran in the main folder first | Kept, step 8 |
| Work finished, then rebased onto a newer `main` | Kept, step 8, and only that change is named |
| Work, and jj had to join two commands that ran at once | Kept, step 8 |
| Work finished, then jj's list of operations was cut, at the end or in the middle | Kept, step 8 |
| Nothing, while the person finished, reworded or squashed changes in the main folder | Removed |
| Nothing, while the person typed `git commit` on a branch in the main folder | Kept, step 8 |
| Nothing, and someone fetched, there or in the main folder | Removed |
| An ignored file | Kept, step 6, back at its place, and jj works in it |
| A file over 1 MiB, or a new file while automatic tracking is off | Kept, step 5 |
| Another workspace rewrote the files of its change | Kept, step 4 |
| Someone limited its checkout | Kept, step 7. If the person's own checkout was limited from the start, the copy has the same part and is removed |
| A git submodule: empty, or filled by someone | Removed, or kept at step 6 |
| Someone cloned a git repository into it | Kept, step 6 |
| Two copies swapped their names | Both kept, step 1 |
| Someone deleted the folder by hand | Cleared, the work is named, and the same title works again |

| Something arrives while Kiro Crew removes it | Result |
|---|---|
| An edit or an ignored file after the checks | Removed, but not deleted: a day later the folder stays, and the card names that file |
| A program writes to the old place | It gets "No such file or directory" |
| A program makes the old folder again | That folder is left alone |

**And every stop.** The script also ends Kiro Crew between all steps, and stops the running command before each single change that it makes to the disk. That's 615 stops with `.git` and 468 without, on each version of jj. **After every one, everything came right again, and no work was lost.** At the next start, Kiro Crew took back what was half done, or finished it. In at most 30 of the first and 9 of the second, that took a little help:

| What it took | With `.git` | Without |
|---|---|---|
| A person deletes a lock file that git left. The text names it | 19 | None |
| A person runs `jj workspace update-stale`, as the text says | 5 | 5 |
| A second try works | 5 or 6 | 2 or 4 |

## Push

- **jj pushes through git,** so your sign-in, SSH keys and the server's own rules work as before.
- **jj runs no git hooks,** so a pre-push hook of your own doesn't run. The skill, the Bot and the channel say so when they publish.
- **Every push names its remote and its bookmark.** Which remote jj takes by itself depends on your settings.
- **The pull request skill shows first what would move,** with `jj git push --dry-run`.
- **`gh` needs names.** Without a git branch it can't tell which pull request is yours. Kiro Crew passes the repository and the bookmark. For stacked pull requests it also passes the base: `heads((trunk()..<bookmark>-) & remote_bookmarks())`, which was right for each of three.
- **No force option is needed.** jj refuses a push when the remote has moved.

## Undo

- **Take back one operation:** find it by its ID, and run `jj op revert <ID>`. What others did since stays.
- **Try it first.** `jj --no-integrate-operation op revert <ID>` does it without telling the repository, and `jj op show` on that trial says what would come out. If that is two versions of a change, a conflict or nothing, don't. In 44 cases the trial always said what then really happened, and changed nothing.
- **Never take back an operation that only recorded files.** That takes your newest edits off the disk.
- **Never `jj op restore`.** It puts the whole repository back to one moment. In a test it also dropped work that another workspace had finished after that.
- **Never plain `jj undo`,** because the last operation may be someone else's, and because it can take your newest edits off the disk.
- **A step of a task run is dropped with `jj abandon '<end of the last step>..@'`,** because a step can be more than one change. That isn't an undo. It's one more operation, on changes that the run made itself.

**For people,** the Git tab has two ways, and both only write a message for your agent. You send it or don't. The panel has no button that changes a repository today, and this keeps it so.

- **What one turn did to your files:** `jj restore --from 'at_operation(<ID>, @)' --into @ <files>`, with the ID from the start of that turn and only the files you pick. In a test, the person's own files stayed, also when the agent had run `jj commit` in the middle.
- **One operation in the list:** open the row to see the files it changed, then "Ask the agent to undo". The message asks for the trial first, for the files that will change, and for your yes.
  - A row says what happened, as in "Finished 'Fix the login'", and "while the agent worked" when it was in a turn.
  - There's no button on the first operation, on one that joined two, on one that only recorded files and on one that added a workspace. jj refuses the first two.
  - On a push it says: "This can't take back what's on the remote."

## What can go wrong

**One list decides which reason wins,** in one place in the code. The first group that applies is the one you read:

1. **Kiro Crew doesn't start jj in this repository.** Always first.
2. **[git leaves something out](#where-git-leaves-something-out)** here.
3. **[git moved last](#did-git-move-last).** That needs only files. So someone who went back to git and removed jj doesn't read "jj is missing" for good.
4. **jj itself:** not found, too old, not usable, or no sandbox.
5. **jj was started,** and gave an error or took too long.

**In group 1 and 2, no text names a jj command,** on screen or for agents. The prompt then says: use git here, and run no jj command, not even `jj status`. Without `.git` it says: ask the person.

Every reason gets its own text, in all languages, in the pull request that first shows it. A command stands on a line of its own, with a copy button. With `.git`, git's view is shown and the text begins with "This is git's view." Without, there's only the text.

| Reason | Group | First in PR | What the person reads |
|---|---|---|---|
| The repository belongs to another account, or has a link inside `.jj` that jj [didn't leave there](#settings) | 1 | 1a | "Kiro Crew doesn't run jj here, because another account owns this repository." Or: "…because jj didn't make the link `name` in `.jj`." |
| Its git data [is somewhere else](#six-kinds-of-checkout) | 1 | 1a | "This repository keeps its git data in another folder. Kiro Crew doesn't run jj here." |
| Settings inside `.jj`, as a jj before 0.38 kept them | 1 | 1a | "An older jj kept settings for this repository in `.jj/repo/config.toml`. Read that file first." With a link to the help page, which says what to do then |
| git tracks the `.jj` folder | 1 | 1a | "The `.jj` folder came with this repository, because git tracks it. So Kiro Crew doesn't run jj here. Look through that folder before you do." |
| [Too many files in `.jj`](#when-kiro-crew-reads) to check it | 1 | 1a | "Kiro Crew couldn't check `.jj`, because it has too many files." With a link to the help page |
| Git LFS or another filter, a sparse checkout, or files that git was told to skip | 2 | 1a | "This repository uses Git LFS, and jj doesn't support that." One text for each |
| git moved last | 3 | 1b | "This is git's view, because git was used here last." |
| jj isn't found | 4 | 1a | "Kiro Crew can't find jj 0.47.1 or later on the machine it runs on." Without `.git`: "This is a jj repository. Install jj 0.47.1 or later on the machine Kiro Crew runs on, then refresh." |
| jj is too old | 4 | 1a | "The jj here is 0.45.1. Update it to 0.47.1 or later, then refresh." |
| The jj that was found can't be used | 4 | 1a | "Kiro Crew doesn't use the jj at `path`, because another account owns it. Install one for your own account." One text for each cause |
| No sandbox, as on a default Windows install | 4 | 1a | "Kiro Crew runs jj only in a sandbox, and the machine it runs on has none." With a link to the help page |
| jj reports an error | 5 | 1a | "jj couldn't read this repository. To see why:" `jj log --ignore-working-copy` |
| jj took too long | 5 | 1a | "jj took too long. Refresh to try again." |

**Where jj answers, but something is special:**

| Reason | First in PR | What the person reads |
|---|---|---|
| Without `.git`, before PR 4b or when [a look fails](#if-a-look-fails) | 4a | "This list is from 20 min ago. Newer edits may be missing. To record and show them:" `jj status` |
| With `.git`, a look fails | 4b | "This list is git's, because jj couldn't check your files. Refresh to try again." |
| New files | 4b | "jj doesn't track this yet", beside each one |
| Too much to show | 4b | "The first 500 of 2,310 files. To list them all:" `jj diff --summary` |
| A git submodule, without `.git` | 4b | "jj doesn't follow submodules, so changes in `path` aren't listed." |
| git made a commit that jj hasn't seen | 4c | "git made a commit here. The next jj command takes it in. Until then this list is git's." |
| A conflict in your change | 4c | "`login.py` has a conflict. Edit the file and take out the marks." |
| A conflict in a change below it | 4c | "`login.py` still has a conflict in your change 'Fix the login'. Fix the file, then run:" `jj squash -u login.py` |
| Two newest operations, for more than a minute | 4c | "Two jj commands ran at the same time. To join them:" `jj status` |
| The folder is stale | 4c | "Another folder changed this work. To bring this one up to date:" `jj workspace update-stale`. "Edits that jj hasn't recorded leave this folder, and are kept as a second version." |
| Two versions of one change | 4c | "This change has two versions. This folder has `qpvuntsm/1`. Newer edits may be in `qpvuntsm/0`. To join them:" `jj converge --no-interactive`. "If that stops, run this instead:" `jj squash -u --from qpvuntsm/0 --into @` |
| No remote, in "since trunk" | 6 | "This repository has no remote, so there's no main branch to compare with." |

**Why two commands for two versions?** Each one alone falls short. In [eight cases](checks/README.md), with a second between the commands as when people work, `jj converge` joined seven with 0.48.0, but only three with 0.47.1, which [can't choose between two times](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/CHANGELOG.md?plain=1#L121-L123) of the same author. Where it stops, it changes nothing. The squash always joined the two, but in three cases it put an older text of a new file on the disk. `jj converge`, and the squash if it stops, was right in all eight, with both versions of jj.

**When a separate copy is asked for or removed:**

| Reason | First in PR | What the person reads |
|---|---|---|
| Someone asks for a copy where [jj doesn't answer](#writing) | 3, 13c | With `.git`: "This copy is made with git, so jj doesn't work in it." Without: "No copy was made, because jj can't run here. You can add the follow-up to this session instead." |
| Nothing to start from | 13c | "Nothing is finished here yet, so there's nothing to copy. Run this first:" `jj commit -m "what you did"` |
| Your local `main` has two versions, and there's no remote | 13c | "Your `main` bookmark has two versions: `abcd` First, `efgh` Second. To keep one:" `jj bookmark set main -r abcd` |
| jj doesn't know your name and email | 13c | "jj doesn't know your name yet, so no copy was made. Run both:" and two full commands |
| Your own folder is stale | 13c | "No copy was made, because this folder is out of date. To bring it up to date:" `jj workspace update-stale` |
| Something is at that place | 13c | "No copy was made, because there's something at `path` already." |
| git left a lock file | 13c | "git left the file `.git/packed-refs.lock` behind. If no git command is running, delete it and try again." |
| Which start | 13c | "This copy starts from your last finished change, because there's no main branch on a remote." |
| The start has a conflict | 13c | "This copy starts with a conflict in `login.py`. Fix that file first." |
| What was made in it | 14a | "2 changes were made in this copy: `pzzssuon` Add a test, `vmrrvmls` Fix the login. They stay in your repository. To give them a branch name:" `jj bookmark create fix-login -r pzzssuon` |
| The folder stays | 14b | "This folder stays, because jj hasn't recorded `notes.log` and `node_modules/`. Move what you need out of it. Then run this, which deletes the rest:" and `jj workspace remove` with the name. One reason for each step of [the removal](#removing-a-workspace) |
| It arrived too late | 14b | "The removed copy at `path` stays, because `notes.log` changed after the checks." |

- None of the rows with git's view counts as jj support.
- "No files changed" appears only after a look, with its time. "Clean" never appears.
- **For everyone:** a new reason is announced by screen readers without moving the focus. Every mark has a name, as in "jj change qpvuntsm, bookmark fix-login, has a conflict". No mark is only a colour. Each command has "Ask the agent" beside it, because someone on a phone has no terminal.

## Oldest supported jj

**0.47.1.** It came out on 4 November 2026. CI runs it and one newer release, both pinned with a checksum. A job on a schedule tries jj's newest release, and opens an issue when something breaks. So a new jj can't turn someone else's pull request red.

- **Who has it?** [Debian testing has 0.47.1 and Debian unstable 0.48.0](https://tracker.debian.org/pkg/jujutsu). No released Debian or Ubuntu has a jj that is new enough. Homebrew, cargo, mise and the downloads on GitHub do.
- **Why not 0.47.0?** It came out the same day as 0.47.1.
- **Why not 0.46.0?** It has every command this design needs. Supporting it would cost:
  - Three timing bugs between jj and git, [fixed in 0.47.0](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/CHANGELOG.md?plain=1#L324-L334). They hit when git and jj work on the same colocated repository at once, which is what a running agent and a refreshing page do.
  - A third CI run, for as long as it's supported.
  - One more difference to work around: in 0.46.0 a template can't tell which workspace is the current one.
- **Why not 0.45.1?** It has no workspaces with a `.git` file and no JSON objects in templates.
- **Why not 0.48.0?** Nothing here needs it.

**Three rules make both versions behave the same:**

- Always pass `-r` to `jj workspace add`. The default start changed in 0.48.0.
- Never count on `jj bookmark set` to refuse moving a bookmark backwards.
- Name [a second command](#what-can-go-wrong) beside `jj converge`, which stops more often in 0.47.1.

**How much changes each month?** The last six releases have 29 entries under "Breaking changes", and nine new settings. Someone has to read the issue when that job opens one. Who that is [isn't settled yet](pr-plan.md#pr-2-test-with-two-jj-versions).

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
- **Every kind of checkout** is tested: the six above, one inside another repository, and a plain git one as a control.
- **States:** empty, conflict here and below, two versions of one change, merge, first commit, stale, git moved last, a git commit that jj hasn't seen, two newest operations, no remote, another name for `trunk()`, a file that's too large, an ignored file, one that only your global ignore file names, a limited checkout, a submodule, old settings that the person's own jj has moved, a repository copied with `cp -r`, a `.git` that jj doesn't use, a filter, git's sparse checkout, files that git was told to skip.
- **A read must change nothing except [its ID file](#if-a-look-fails), once for each settings folder. A look nothing but [what it leaves behind](#when-kiro-crew-reads).** Every test of one compares the list of operations, git's branches and the files before and after.
- **Git users keep today's answers.** Four tests hold that:
  - The answers of `main` for every shape of git repository, recorded before PR 3 changes anything.
  - A `jj` that fails the test when it's started. Every route runs with it, in a repository without `.jj` and in one where git moved last.
  - Prompts and tool texts for a git project, compared with `main` letter by letter. Every wanted change is on a list.
  - Someone who tried jj and went back to git, in all the ways of the [rule](#did-git-move-last), also after 100 days and `git gc`.
- **One test looks for jj anywhere outside the runner.**
- **A missing jj fails in CI** and skips on a contributor's computer.
- **Making and removing a workspace** has a test for each row of [what was tried](#what-was-tried), and one that stops Kiro Crew and its command before each change to the disk.
- **At the limit of files in `.jj`,** each new jj version runs the two clean-up commands once.

Which checks a branch has to pass before it goes up is in the [plan](pr-plan.md#how-they-go-upstream).

## What reviewers asked for

Reviewers raised these points on [#52949](https://github.com/kirodotdev/KiroCrew/pull/52949). Every branch here is checked against them before it goes up.

**Still open there.** These were notes. None of them blocks #52949.

| Point | Which pull request closes it |
|---|---|
| Start jj again only when its newest operation changed | PR 1c for the chip. Every later screen follows the same [rule](#when-kiro-crew-reads) |
| The change ID and the bookmark can be told apart, also when they're cut short | PR 1c |
| The change ID is a field of its own, not cut out of the text on screen | PR 1c |
| Screenshots of every changed state, tooltips included, and of a repository without `.git` | PR 1b and 1c for the chip, then each one that changes a screen |
| One search for the top of a repository, instead of a second copy of git's | PR 3, or PR 1a if #52949 merges after PR 3 |

**Settled there, and kept here**

- **Finding jj:** look for it first, and [do no work without it](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7916965578). Look [only in absolute folders](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7741757374).
- **Links:** [check where a link leads](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7872105883) before following it. Check the folder that `.jj/repo` names [in the same way](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7867156720). On Windows, [junctions count as links too](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7750111718).
- **Sandbox:** run jj only where [a sandbox is really active](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7873080508), and [test with a real jj in it](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7719696248).
- **Time and size:** [limit what happens before jj starts](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7916965578), such as reading folders. Too much output [shortens the answer](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7931522581) and doesn't drop it.
- **Screen:** a button [copies what its name says](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7936872400).
- **Tests:** jj is [pinned by version and checksum](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7750111718). A test [fails, and doesn't skip](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7936872400), on the fault it's there for. The real program behind a version manager is [found before a test changes `HOME`](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7957003399).
- **The pull request itself:** [nothing outside the agreed goal](https://github.com/kirodotdev/KiroCrew/pull/52949#issuecomment-7935696427), and a description that matches the code after every push.

## Not proven yet

- **Looks and writes in the strict sandbox,** where Kiro Crew runs its own jj. Only one read has been tried there. I expect both to work, because the follow-up card makes its git worktree there today. That test comes before the RFC opens. If a look fails, the page [shows less](#if-a-look-fails). If a write fails, everything that writes needs another way to run jj: stage 3, and PR 19b, 20 and 21b. Agents' own jj commands worked in the default sandbox on Linux.
- **macOS and Windows.** On Windows a folder that's in use can't be renamed, so a copy would stay there.
- **Network disks and a full disk.** Clocks can differ, and [who moved last](#did-git-move-last) compares times.
- **Very large repositories.** The largest one here had 34,522 files and 29,931 commits.
- **Every value of every setting.** Each of jj's settings [has a decision](#settings). The ones that change what is recorded were run, with one or two values each.
- **How often two jj commands collide.** On 25 December, one repository with 18 workspaces had about 240 operations, and jj joined two newest operations twice. That's one day in one repository.
- **The pages with a screen reader,** and whether people understand the texts.
