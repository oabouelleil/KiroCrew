# Technical design

[Back to the summary](README.md)

How Kiro Crew recognises a jj repository, reads it, writes to it and cleans up. jj behaviour was tested on 0.47.1 and 0.48.0 unless a line says otherwise. [Seven small scripts, with their results](checks/README.md), are here to read or run. That page also says what was tested without one.

- [Words](#words)
- [Five kinds of checkout](#five-kinds-of-checkout)
- [Recognising a repository](#recognising-a-repository) · [Did git move last?](#did-git-move-last)
- [Finding and starting jj](#finding-and-starting-jj)
- [Settings](#settings) · [What apps can call](#what-apps-can-call)
- [When Kiro Crew reads](#when-kiro-crew-reads) · [If a look fails](#if-a-look-fails) · [What each screen reads](#what-each-screen-reads)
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
| `trunk()` | The main branch on the remote. Without a remote, it's the empty commit that every jj repository starts with |
| Workspace | Another folder with its own working copy of the same repository |
| Operation | One entry in the list of everything jj did. Any of them can be undone |
| Record, or snapshot | jj copies the files on disk into `@`. Every ordinary jj command does this first |
| Stale | jj's word for a folder whose files don't match what jj expects there. There are two causes. git moved `HEAD` and changed files: the next ordinary jj command repairs that by itself. Or another workspace rewrote the files of your change: then you run `jj workspace update-stale` |
| Read | This design's word for a jj command that shows only what is recorded |
| Look | This design's word for a jj command that also sees the files on disk, and still doesn't record them |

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
- **To recognise a repository, only three of jj's own files are read:** these two, and the name and time of the [newest operation](#when-kiro-crew-reads). CI checks them on both versions, because jj may change them.

## Recognising a repository

1. **Walk up from the chat's folder.** Stop at the first folder that has `.jj` or `.git`.
2. **Only `.git`:** a git repository. git answers, as today, except in the [two rare cases](pr-plan.md#pr-3-recognise-a-jj-repository-everywhere) that PR 3 names.
3. **`.jj`:** a jj repository. If the same folder has the `.git` that jj uses, check whether git moved last. `git_target` names that one. Any other `.git` doesn't count, such as one from a `git init` that someone typed in a repository with only `.jj`.
4. **Neither:** say that there's no repository.

**Where jj answers, never run `git worktree add`.** jj doesn't work in the folder it makes. Where jj doesn't answer, [git still makes the copy](#writing), as today.

### Did git move last?

This is only asked where `.jj` and the `.git` that jj uses share a folder. Both tools can move the repository there. git keeps a log of `HEAD`, and adds a line with the time each time `HEAD` moves. When jj moves it, the message of that line is exactly "export from jj". Kiro Crew asks in this order, and stops at the first answer:

1. **Is the last line of that log jj's, and does it name the commit that `HEAD` is at?** Then jj moved last. The second half matters after `git gc`. That drops old lines, so an older one of jj's can be the last again.
2. **Is that line newer than jj's newest operation?** Then git moved last. The log's times are whole seconds, so the same second is no answer.
3. **Is git's `HEAD` a parent of `@`, or a commit that jj has replaced itself?** Then jj moved last. If it's neither, git did.

The first two only read that log, and the name and time of jj's newest operation. The third starts jj, for one read. That happens when jj ran after git without moving `HEAD`, or when there is no log. The log is `.git/logs/HEAD`, and for a workspace `.git/worktrees/<name>/logs/HEAD` in the main folder.

| What happened last | What is shown |
|---|---|
| Any jj command that records something, a merge, `jj new root()` and a new repository without a commit included | jj's view |
| `git status`, `git fetch` or `git gc` | jj's view. They don't move `HEAD` |
| `git commit`, `git switch`, `git pull` or `git stash` | git's view with a note, until jj records something |
| One of these, and then `jj status`, `jj log` or `jj bookmark list` when there's nothing new to record | Still git's view. The note names a command that does record something: `jj describe` |
| Someone tried jj once, left the `.jj` folder there and uses only git | git's view, from their first of those commands on |
| Another workspace rewrote the parent of `@` | jj's view |

- **[Tested](checks/README.md) in 39 ordinary states:** right in 38, on both versions, and in 30 or 31 of them without starting jj. The one it missed is a git user's repository copied with `cp -r`. That gives jj's files a new time, so it shows jj's view until git moves again. With only the third question, 31 were right. Comparing the times of the files gave 35, because `git gc` makes git's log look new.
- **And in 14 that were picked because they could fool it:** right in 11. The other three can't be told apart this way: git keeps no log of `HEAD`, or a git command was given a made-up date, or both tools ran in the same second. The wrong view then stays until one of them moves again. A look lists the right files in all three. Asked last, the time of the file `HEAD` gets these three right too, and the 39 stay as they are, so PR 1b can add that question. The log's time mustn't count, because `git gc` makes it new.
- **Why git's view?** After a `git commit`, `git pull` or `git switch` that changed files, a [look](#when-kiro-crew-reads) fails, and says that the working copy is stale. The next ordinary jj command sorts that out by itself. So this is checked before every look, and nobody gets advice they don't need. Someone who went back to git also expects branches and staged files, not change IDs.
- **The price:** after an agent types `git commit` or `git switch`, a jj user sees git's view until jj records something. A separate copy that is made in that time is [a git worktree](#writing), as today.

## Finding and starting jj

- **Finding it.** Kiro Crew already has a rule for `gh`, `glab` and `az`: use a copy that your own user could run, and refuse one that belongs to another account, that anyone can change, or that is inside the project ([decided on 3 December](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/2026-12-03-pull-request-monitors-run-a-user-owned-gh-glab-or-az-by-default.md?plain=1#L8)). jj should get the same rule, and [the issue asks for that](pr-plan.md#what-the-issue-asks). The stricter rule for git accepts only system folders. It would miss a jj from Homebrew, cargo, mise or a download.
- **Version.** Read `jj --version` once and compare the three numbers. Too old is a reason of its own, and the text names both versions.
- **One runner.** In Kiro Crew itself, all jj commands go through one function: strict sandbox, fixed flags, a time limit, a limit on output, and only one write at a time per repository. A test fails if jj is started anywhere else. [#52949](https://github.com/kirodotdev/KiroCrew/pull/52949) puts it beside the Git tab's code. [PR 1a](pr-plan.md#pr-1-run-jj-from-one-place-and-the-project-chip) moves it to a place that everything can use, before anything else needs it.
- **Two programs can't import it:**
  - *The scripts of the pull request skill* get [one small `kirocrew` command](pr-plan.md#pr-12-the-pull-request-skill-and-conductors-checks) that calls it.
  - *The program on a remote machine* is [one file that needs only Python 3.9](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/remote_session/workspace_tools.py#L1-L6). It carries a short list of its own: a jj that isn't inside the project, and its version. The checks on the repository: its owner, links, settings that came with it, and a `.jj` folder that git tracks. A settings folder of its own and the same fixed flags. Limits on time and output. A test gives both the same repositories and compares the answers. The rule that jj runs only in a sandbox [has to be settled for that machine first](pr-plan.md#pr-23-remote-sessions).
- **Only local work runs there.** The strict sandbox [hides your sign-ins](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/architecture/security-deep-dive.md?plain=1#L98-L104), SSH keys included. A read, a look, a commit and a new workspace don't need them, and the follow-up card [makes its git worktree there](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/dashboard/handlers/worktree.py#L181-L191) today. Two things can need them:
  - *The fetch of `kirocrew update`* stays git's, with the checks it has now. Then `jj git import` takes over what git fetched. In a test, with and without `.git`, the new version was on disk afterwards, and edits that weren't recorded before were safe in their own change.
  - *A push* is started by an agent, in the agent's own sandbox.
- **Flags.** A read has `--ignore-working-copy --at-operation=@`. A look has `--no-integrate-operation`. Both have `--no-pager --color never`, and a template that prints JSON.
- **Fixed fields only, with one exception.** jj names the files it refused to record only in text meant for people. Kiro Crew needs those names, so CI checks that text on both versions.
- **Git LFS.** jj doesn't apply LFS. In a repository that uses it, jj would see every large file as changed. So Kiro Crew shows git's view there and says why.
- **Where the rest goes.** The Git tab's jj answers go in a new file next to git's, and each route picks one at the start. Git's code isn't touched.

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
- **Where Kiro Crew's own jj goes its own way:**
  - It doesn't sign commits. The jj commands that an agent types follow your own settings.
  - `snapshot.auto-update-stale` is left out. In a test with it, `jj status` took newer edits off the disk and put them in a second version of the change, and nothing said that the workspace was stale. So a [removal](#removing-a-workspace) would have gone on.
  - `experimental-advance-branches` is left out, because Kiro Crew moves no bookmark that nobody asked it to move.
  - `templates.commit_trailers` is left out, so a change that [a task run](pr-plan.md#pr-16-task-runs) finishes has no `Signed-off-by` line.
  - A value that you set for one command only, such as `jj log`, doesn't count, because `jj config list` doesn't show it.
- **Is that all of them?** `jj util config-schema` prints every setting that jj knows, about 150. Each one has a decision: passed in, set by Kiro Crew, or left out on purpose. A test in PR 1a fails when one has none, so a new jj can't bring one unseen.
- **How they're read:** one `jj config list` in the repository's folder. It's the only command that sees your settings, and it prints them. In a repository that was copied with `cp -r` or came from another computer, it also does what your own next jj command would do there: jj makes a new entry for it in your settings folder. It took 13 to 14 ms. Kiro Crew keeps the answer until one of the settings files changes: yours, the repository's or the workspace's.
- **How they're passed in:** each one as `--config=<name>=<value>`, on every command.
- **One settings folder for each checkout.** jj puts an ID into a repository that has settings of its own. In a test, someone copied such a repository with `cp -r`, and Kiro Crew's jj was the first to run in the copy. With one folder for all checkouts, jj gave the copy a new ID, and the person's own jj no longer found their settings there. With a folder for each checkout, it did.
- **Repositories last used with a jj before 0.38.** Those versions kept settings inside `.jj`. The first newer jj that runs there [moves them](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/CHANGELOG.md?plain=1#L1444-L1451) to the settings folder it was given. If Kiro Crew's read did that, your own jj would no longer find them. So Kiro Crew doesn't start jj there. It names the file, so you can read it first. Once your own jj has moved it, Kiro Crew works normally. jj [leaves a link](https://github.com/jj-vcs/jj/blob/d16ee1fc88a72c54142241b079a34bbf3b033bc0/lib/src/secure_config.rs#L286-L316) in the file's place, or a copy on Windows, and Kiro Crew accepts that one once the repository has an ID. In a test, with and without `.git`, a read, a look and `trunk()` were right, and the person's own jj still found its settings. A [note in jj's code](https://github.com/jj-vcs/jj/blob/d16ee1fc88a72c54142241b079a34bbf3b033bc0/lib/src/secure_config.rs#L324-L325) says that 0.49 may only warn about such a file, and no longer move it.
- **Repositories where git tracks the `.jj` folder.** jj tells git to leave that folder out, so its files only get there when someone adds them on purpose. Kiro Crew shows git's view there and doesn't start jj.

## What apps can call

Apps use Kiro Crew through its SDK, not through its inner code. [PR 19](pr-plan.md#pr-19-make-live-and-two-functions-for-apps) adds two functions there, if the RFC agrees. They follow [the one that apps have for git](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/apps/backend_sdk/git_isolated.py#L178-L217).

| | `repository_kind(path)` | `run_jj_isolated(args, cwd)` |
|---|---|---|
| What it does | [Walks up](#recognising-a-repository) and reads files. It never starts jj | Runs one jj command through the runner, with all its checks, flags and limits |
| What it takes | A folder | The command and its arguments as a list, and a folder |
| What it gives back | `git`, `jj` or nothing, the top folder, whether jj uses a `.git` there, whether it's a second workspace, and [which tool moved last](#did-git-move-last), if the files alone can tell | jj's exit code, output and error text |
| When it can't | It still says `jj` when jj is missing or git moved last, because the folder is still a jj repository | Two different errors. One means that no jj was started, and has one of the reasons under [What can go wrong](#what-can-go-wrong). The other means that jj took too long. After that one, read again before you repeat a write |

- **Only commands on a list,** by their full names, and only with the options that the list allows. It starts with what Dev Fleet needs. Anything else is refused.
  - `op log` and `workspace list` are reads.
  - `log` and `diff` are [looks](#when-kiro-crew-reads), so an app sees edits that jj hasn't recorded. An app asks when something happened, as the page does, and not on a timer.
  - `git import`, `new` and `rebase` write. `workspace add` joins the list with PR 13b, and `workspace remove` with PR 14.
- **A write follows [the same rule](#writing) as Kiro Crew's own.** Where git moved last, no jj is started, and the error says so. The app then does it with git, as today.
- **`workspace add` writes Kiro Crew's record first.** Without one, step 1 of [a removal](#removing-a-workspace) would keep the folder for good.
- **`workspace remove` always runs [every check](#removing-a-workspace) first,** so an app can't skip them. When it keeps the folder, the exit code is 1 and the error text is the reason, such as "kept: not recorded: ignored.txt".
- **Fetching stays git's,** with the function that apps already have.

## When Kiro Crew reads

jj learns about an edit when someone runs a jj command, and that command also records it.

- **Kiro Crew must not record by itself.** Recording adds an operation and puts your new files into your change. That should happen when you or your agent run jj, and not because a page is open.
- **Reading only what is recorded isn't enough.** After an agent has edited files, that list can be empty.
- **A look solves both.** With the option [`--no-integrate-operation`](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/CHANGELOG.md?plain=1#L1108-L1109), jj compares the files on disk with your change and keeps the result to itself.

**What a look leaves behind.** A look adds nothing to your change, your history or an ordinary push. It leaves a copy of the edited files in jj's store: about ten small files for each look after an edit. Until jj records your newest edits, every look also leaves one commit that `git log --all` shows, because jj keeps it under a name of its own.

| [Tested](checks/README.md) with and without `.git` | Result of a look |
|---|---|
| One file edited, one added, one ignored | The first two are listed. A read lists nothing |
| Before and after | The same: list of operations, jj's state, git's `HEAD` and index, branches and tags, files on disk |
| An ordinary jj command later | Records the edits as usual. No second version of the change |
| A new file that's too large to record | jj names it in a warning, so the page can say so |
| `git commit` typed last, with no file changed | The right parent |
| `git commit` typed last, with an edit that jj hadn't recorded | An error, "The working copy is stale". An ordinary jj command then works. [Checking who moved last](#did-git-move-last) comes first, so the page seldom gets here. If a look is stale all the same, it asks once more who moved last, because git can move in between |
| Another workspace rewrote the files of your change | The same error. The page then shows what is recorded, and says so. If only a description was rewritten, the look works |
| One edit, then five looks | Five commits in `git log --all`, one for each look |
| A new file, a look, and then the file is deleted | The file stays in that look's commit |
| Ten edits, with a look after each | `git log` still had 3 commits, and `git log --all` had 10 more. An ordinary `git push` sent the 3. `jj util gc` removes such leftovers when they're older than two weeks. jj doesn't run it by itself |

**When the page looks**

- You open the tab, come back to the window or press Refresh.
- An agent's turn ends.
- A timer finds that a small file changed: the name of jj's newest operation in `.jj/repo/op_heads/heads`, git's `HEAD` and its log, or a settings file. In a test the name stayed the same after a read, an edit and a `git commit`, and changed after every jj command that did something.
- With `.git`, a timer also runs `git status`, as today. A new answer starts a look. So the list is never older than it is today.

**Fewer programs than today, but not one.** An open tab runs 13 git programs each time its timer fires now. The questions about branches and commits go away, because jj's one answer has them. The [checks before each `git status`](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/dashboard/file_api/git_panel.py#L520-L592) stay: does git accept this folder, is `HEAD` usable, and do the repository's settings name hooks or filters? PR 4 counts what is left.

**What to know**

- **Without `.git`, nothing announces an edit** in the middle of an agent's turn. The list is then as old as the last look or the last jj command. That's why the page shows the time, as in "No changes at 14:02". If people find it too old, the chat knows when an agent's tool writes a file, and that could start a look too.
- **Looks add up.** In a test with 200 edits and a look after each, every look left 10 to 12 new files, 2 to 9 KB together. `jj util gc` took most of them away. #52949 [refuses a repository](https://github.com/kirodotdev/KiroCrew/blob/a35923c70140f96c8491f26607093990ad666f82/src/kiro_crew/dashboard/handlers/files.py#L1335-L1337) with more than 200,000 files and folders below `.jj`. Without `.git`, 16,000 to 20,000 looks get there. The page then [says so](#what-can-go-wrong), and names `jj util gc`. The help page of PR 11 names it too.
- **Never on a timer alone.** Each look after an edit gives `@` another commit ID and leaves a little behind. One jj tool, jjui, looked every two seconds and [stopped doing it](https://github.com/idursun/jjui/issues/694). The page never shows that commit ID, only the change ID, which stays the same.
- **How often jj starts for one look:** once, or twice when the files alone can't say [who moved last](#did-git-move-last). If the look fails, there's one read more.
- **One look for everyone.** The chip, the header and the changed files share one command, and so do several pages with the same folder.
- **Two jj commands at the same moment** can leave a repository with two newest operations. The next ordinary jj command joins them. A look would do that too, so Kiro Crew counts them first. While there are two, the page keeps its last answer with the time, and looks again as soon as the small file changes. If it has no answer yet, it reads one of the two by its ID, which joins nothing. It says something only when there are still two after a minute.

**How long a look takes.** In the strict sandbox, a read took 0.26 to 0.33 seconds, on a busy Linux computer. The limit is 1.5 seconds. Outside a sandbox, with 5,000 files, a read took 0.02 seconds. A look [took this long](checks/README.md):

| What changed since jj last recorded | First look | Each one after it |
|---|---|---|
| Nothing | 0.03 to 0.05 s | The same |
| One file | 0.06 to 0.09 s | The same |
| Every file has a new time and the old content | 0.2 to 0.5 s | The same, until someone runs an ordinary jj command |
| Every file has new content | 1.8 to 2.6 s | 0.3 to 0.6 s |
| 10,000 new files that nobody ignored | 5.1 to 8.3 s | 0.2 to 0.4 s |

**A look that is stopped isn't wasted,** because jj keeps what it has stored so far. Stopped after 1.5 seconds each time, 10,000 new files were done at the third or fourth look. So the page tries up to four times and then waits for the next reason to look. That was outside the sandbox, where everything starts faster, so PR 4 counts again inside it. Until a look succeeds, the page shows the next best thing.

### If a look fails

A look has to write into jj's store, and a read doesn't. Only a read has been tried in the strict sandbox. If looks fail there, the sandbox isn't opened up for them. The page then shows less, as it does after four looks that took too long:

| | The change, its description and bookmark | The changed files |
|---|---|---|
| With `.git` | From a read | From the `git status` that runs anyway. It compares the files on disk with the parent of your change, so your newest edits are in it. In two cases that list is wrong, and it's the one below instead. If the parent has a conflict, git's list is full of names that jj made up. If your change is a merge, git compares it with one parent only: in a test, one edit gave five rows |
| Without `.git` | From a read | What jj has recorded, with its time and "Newer edits may be missing. Run `jj status` to see them." |

The same goes for the chip and Files (PR 7). "Since trunk" (PR 6) then shows what jj has recorded. Everything else in stage 1 needs only a read. A workspace that is stale, and two newest operations, are [cases of their own](#what-can-go-wrong).

Two later parts need a look too. Without one, a pod's stamp is unknown and the pod builds again (PR 18), and a cloud launch stops and says why (PR 24).

**A read can write one file.** In a repository that has settings of its own, jj writes its ID file again when it first meets Kiro Crew's [settings folder](#settings). The ID stays the same. If the sandbox doesn't allow that, jj stops with an error, and the page shows git's view or the reason.

## What each screen reads

| Screen | What it asks jj | How | When |
|---|---|---|---|
| Project chip | `@`: change ID, bookmark, conflict, how far from `trunk()` | Look | As above |
| Git tab, header and changed files | The same command, plus the changed files of `@` | Look | As above |
| Files tree | The list of files, and the changed files from the header's command | Look | As above |
| Git tab, history | `@`, the changes after it and the newest ones before it | Read | When it's open and something changed |
| Git tab, operations | The newest operations: number, time, description, and [Kiro Crew's mark](#writing) | Read | Only when you open it |
| Git tab, since trunk | The difference from `trunk()` to `@` | Look | Only when you open it |
| File diff | The file in `@-`. In a merge, `@-` is two changes. Then the left side comes from `jj diff` with all lines, which compares with both parents merged | Read | When the file is open |
| About, doctor | Bookmark and change of Kiro Crew's own checkout | Read | Once per visit |
| Code tab of a Slack channel (PR 17b) | One difference for each helper: from the channel's start to the `@` of the helper's workspace | Look, in each helper's folder | When it's open and something changed |
| Build stamp (PR 18) | The commit of `@`. git then reads its tree ID from the store | Look | When a pod starts, or when its build is checked |
| `log` and `diff` for apps (PR 19) | What [the app asks](#what-apps-can-call) | Look | When the app asks |
| Files for a cloud crew (PR 24) | The list of files in `@`, and whether any has a conflict | Look. A read would miss a new file | Once, at the launch |

- **The build stamp needs a look.** In a [test](checks/README.md), a read gave the tree without the newest edits, so a pod would call an old build current. A look gave the tree of the files on disk.
- **In a merge whose parents conflict in a file,** the left side has conflict markers.

**Which bookmark?** The nearest one at or below `@`. After a fetch there may be none, because the bookmark has moved ahead of your work. The chip then shows how far you are from `trunk()` instead: in a test, "3 ahead, 3 behind". Your current change counts only when something is in it. **Without a remote it shows no distance,** because it would count every commit you ever made.

**What git ideas become:**

| git | jj |
|---|---|
| Current branch | The nearest bookmark, or the change ID |
| Uncommitted, staged, clean | "3 files changed", or "No changes at 14:02". jj has no staging area |
| Detached HEAD | Never shown. It's normal in jj |
| Ahead and behind | Changes in `trunk()..@`, without `@` while it's empty, and in `@..trunk()`, if there is a remote |
| Worktree | "jj workspace", always with both words, because Kiro Crew already uses "workspace" for something else |

## Writing

**Kiro Crew's own jj writes only where jj answers.** Where [git moved last](#did-git-move-last) or [jj can't run](#what-can-go-wrong), and jj uses a `.git` there, a separate copy and the update stay git's, as today. The card says that jj won't work in that copy. Without `.git` there's no copy, and the text says why.

In a test, someone had tried jj once and gone back to git, with an edit and a new file that they had never added:

| Kiro Crew runs | Their next `git commit -a` | Their checkout |
|---|---|---|
| Nothing, a look, or `git worktree add` | Has the edit | As before |
| `jj workspace add`, for a separate copy | **Also has the new file** | On their branch |
| `jj git import` and `jj new main@origin`, for an update | Not tried | On no branch. A commit that they hadn't pushed is off the disk, and still on `main` |

- **Never with `--ignore-working-copy`.** With it, jj doesn't see edits on disk, and it doesn't list files that are too large to record.
- **Always with `-m`.** Without it, jj opens an editor and waits.
- **No name, no commit.** jj doesn't read git's name and email. Without its own, it commits with no author, and [refuses to push that later](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/cli/src/commands/git/push.rs#L874-L883). So Kiro Crew checks first. If one of the two is missing, it writes nothing and shows the command that sets it.
- **Check, decide and write under one lock,** so that two chats can't act on the same old state. The lock covers one Kiro Crew. A pod has its own lock and its own record of folders. Between the two, only jj's own handling of parallel commands helps.
- **Check for conflicts after every write.** jj doesn't stop at a conflict. It exits with 0 and records it.
- **After a failure, read again.** Don't assume that nothing happened.
- **No bookmark until something is published.** Extra bookmarks are clutter in everyone's list. The one exception is the last step of a task run, which gets a branch today too.
- **Each write carries a mark:** `--config=kirocrew.run=<id>`. jj ignores that setting, and keeps it with the operation, where the template `attributes()` shows it. The list of operations (PR 5) uses it to say which ones Kiro Crew made, and the update (PR 21b) to find the ones to take back.

## Making a workspace

`jj workspace add --name <name> -r <start> <folder>`

| Who asks | Starts from | Why |
|---|---|---|
| Follow-up card, Bots, code channels | `trunk()` | New work shouldn't sit on your unfinished change |
| Isolated sub-agent, task run | `@-`. If that is the empty first commit, no copy is made | Today's meaning: your finished work, without the change in progress |
| Nobody | `@` | In a test, the copy broke with "The working copy is stale" as soon as the person edited again |

**Without a remote, `trunk()` can't be the start.** It's then the empty first commit. A copy from there had no files, and jj reported success. So the first group starts from the first of these that exists:

1. `trunk()`, if it isn't that empty commit
2. your local `main`
3. `@-`, your last finished change

jj finds it with one expression: `coalesce(trunk() ~ root(), present(main), @- ~ root())`. The card, or the Bot's or channel's first note, says which one it was. This [gave the right files](checks/README.md) in five repositories: two without a remote, one that was git's before, and clones whose main branch is `main` or `develop`.

**If there is nothing to start from,** nobody has finished a change yet. Then no copy is made, for either group, and the text says why. In a test, a sub-agent's copy in such a repository had no files, and jj reported success.

**What else the start can bring,** all three tested:

- *A conflict in it:* the copy's files have conflict markers, and jj reports success. The card says so.
- *Two versions of your local `main`:* jj stops with "Name `main` is conflicted". No copy is made, and [the text](#what-can-go-wrong) says how to keep one of them.
- *A main branch with another name,* such as `trunk`, and no remote: it isn't found, so new work starts from your last finished change. The card says that too.

**How it's made**

- **The folder goes where today's git worktree goes,** with the same name. For a follow-up card that's beside your repository: `<repository>-wt-<title>`.
- **The workspace gets the folder's name and a few random letters,** and a name is never used twice.
- **After a try that failed,** Kiro Crew removes the folder only if it's empty, and then forgets the workspace. Where jj uses a `.git`, it then runs `git worktree remove <that folder>`, because git keeps an entry for it. In a test without that, the same folder failed, also under a new name. With it, the folder worked again, and the other workspaces weren't touched. Never `git worktree prune`: that can [drop the entries of other chats](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/dashboard/handlers/worktree.py#L711-L733). If anything is in the folder, all of it stays, and the card says so. From PR 14 on, the [checks before a removal](#removing-a-workspace) can clear it.
- **Always with `-r`.** The default start changed in 0.48.0.
- **With a `.git` file when the main folder has one,** so that tools that only know git keep working there. Kiro Crew says `--colocate` or `--no-colocate` itself, because a setting of yours can change jj's default.
- **jj starts git for that,** with the same limits as Kiro Crew's own git calls.
- **A record is written first,** with the kind, the path, the start and the ID of jj's newest operation, so that a copy cut off half way can be found and cleaned up. [Step 7 of a removal](#removing-a-workspace) needs that ID.
- **An old copy is used again** only when jj has just recorded its files and nothing was made in it. That's the question of [step 7](#removing-a-workspace).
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
| 7 | Nothing was made in it. Or the person was given the ID of every change that was | Neither is true, or jj's list of operations can't tell |
| 8 | `jj workspace remove <name>`, without `--ignore-working-copy` | jj refuses, for example because of a file over 1 MiB |
| 9 | Check that the folder and the name are gone | One is left. Say which |

- **What counts as made in it, for step 7?** Every change that the workspace's own operations made or altered. And every change between its start and its current one, except those that the main folder's change sits on. A change only counts while it's still there, and while no remote and no tag has it. So what a fetch brings in doesn't count.
- **Why both?** The current change alone says too little: after `jj commit` or `git commit` it's new and empty.
  - *The operations:* in a test, someone typed `jj new` with the old start after that. Then even the place was the old one, and only jj's list of operations still showed the work. It names the workspace of each operation, and puts the name in quotes unless it's a plain one: `"my copy"@`.
  - *The place:* after `git commit` on a branch in the workspace, a jj command in the main folder can take that commit in first. In the list it's then the main folder's.
- **When the list can't tell, the folder stays, and the text says why.** That's so when it no longer has the operation that was the newest before the copy was made, because someone cut it with `jj op abandon`. It's also so when a newer operation names no workspace, and after any error.
- **It can name a change of yours too,** and then the folder stays until you've been told about it. Three cases did that in a test:
  - The person typed `git commit` on a branch in the main folder, and the `jj status` of step 3 took it in.
  - Someone fetched in the workspace after upstream had rewritten the branch below the person's change, so jj moved that change.
  - Someone moved the workspace onto a change that the person had left aside.
- **It names nothing that jj never saw,** such as a `git commit` that someone left with `git checkout` before any jj command ran there. For a sub-agent's git worktree it's the same today: Kiro Crew [asks where its `HEAD` is](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/crewmate_worktree.py#L1117-L1124).
- **A copy in which someone built the project stays,** because build output is ignored. Today's git version keeps such a folder too, for sub-agents, Bots and channels.
- **Never `jj workspace update-stale` before a check.** In a test it took a late edit off the disk and put it in a second version of the change.
- **Once a copy was made, never delete its folder first.** In a colocated repository, git's own entry stays behind, and [that folder can't be used again](#making-a-workspace), whatever the new name is.
- **What is lost at worst:** nothing that jj recorded. Its operations keep every version, for all workspaces.

**Steps 3 to 9 were [tested](checks/README.md)** on throwaway repositories, one colocated and one jj only. Every answer was the same in both, on both versions:

| In the workspace | Result |
|---|---|
| Nothing was done | Removed |
| A new file | Removed, and the file was found again in its change |
| Work finished with `jj commit`, or with `git commit` where there is a `.git` | Kept, step 7, until the person has its ID. Then removed, and the work was found again |
| Work finished with `jj commit`, then `jj new` with the old start | Kept, step 7 |
| The same, in a workspace whose name jj prints in quotes | Kept, step 7 |
| Work finished with `git commit` on a branch, and jj ran in the main folder first | Kept, step 7 |
| Work finished, then rebased onto a newer `main` | Kept, step 7, and only that change is named |
| Work, and jj had to join two commands that ran at once | Kept, step 7 |
| Work finished, then jj's list of operations was cut | Kept, step 3 or 7 |
| Nothing, while the person finished a change in the main folder | Removed |
| Nothing, while the person typed `git commit` on a branch in the main folder | Kept, step 7, until the person has its ID |
| Nothing, while the person gave the start a new text | Removed |
| Nothing, and someone fetched, there or in the main folder | Removed |
| An ignored file | Kept, step 5 |
| A file over 1 MiB | Kept, step 4 |
| A new file, while automatic tracking is off | Kept, step 4 |
| Another workspace rewrote the files of its change | Kept, step 3 |
| A limited checkout | Kept, step 6 |
| Someone cloned a git repository into it, or made a jj one | Kept, step 5 |

Not in that test: git submodules in step 6, an operation that names no workspace in step 7, and jj refusing in step 8.

**One gap is left.** Something can still arrive between step 5 and step 8. jj records once more before it deletes, so a normal edit was kept in the test. A new *ignored* file was lost. The gap lasts a moment, step 2 rules out Kiro Crew's own programs, and I know of no way to close it.

## Push

- **jj pushes through git,** so your sign-in, SSH keys and the server's own rules work as before.
- **jj runs no git hooks,** so a pre-push hook of your own doesn't run. The skill, the Bot and the channel say so when they publish.
- **Every push names its remote and its bookmark.** Which remote jj takes by itself depends on your settings.
- **The pull request skill shows first what would move,** with `jj git push --dry-run`.
- **`gh` needs two names.** Without a git branch it can't tell which pull request is yours. Kiro Crew passes the repository and the bookmark.
- **No force option is needed.** jj refuses a push when the remote has moved.

## Undo

- **Take back one operation:** find it by its [mark](#writing) or its ID, then `jj op revert <id>`. What others did since stays.
- **Never `jj op restore`.** It puts the whole repository back to one moment. In a test it also dropped work that another workspace had finished after that.
- **Never plain `jj undo`,** because the last operation may be someone else's, and because it can take your newest edits off the disk.
- **A step of a task run is dropped with `jj abandon`.** That isn't an undo. It's one more operation, on a change that the run made itself.
- **For people:** each row in the list of operations has "Ask the agent to undo this". It writes a message with that operation's ID, and you send it or don't. The panel has no button that changes a repository today, and this keeps it so.

## What can go wrong

Every reason gets its own text, in all languages, in the pull request that first shows it.

| Reason | First in PR | What the person reads | With `.git` | Without |
|---|---|---|---|---|
| jj isn't installed | 1a | "jj isn't installed. Showing git's view." | git's view | "This is a jj repository. Install jj 0.47.1 or later to see it." |
| jj is too old | 1a | "jj 0.45.1 is too old. Kiro Crew needs 0.47.1 or later." | git's view | The text only |
| No sandbox here, as on a default Windows install | 1a | "jj can't run here, because this computer has no sandbox that Kiro Crew can use." | git's view | The text only |
| The jj that was found can't be used | 1a | "Kiro Crew found jj but can't use it", with its path and why | git's view | The text only |
| The repository belongs to another account, or has a link inside `.jj` that jj [didn't leave there](#settings) | 1a | "Kiro Crew doesn't run jj here", and which of the two it is, with the name of the link | git's view | The text only |
| Settings inside `.jj`, as a jj before 0.38 kept them | 1a | "This repository brings its own jj settings, in `.jj/repo/config.toml`. Kiro Crew doesn't start jj here. Read that file before you run jj here yourself." | git's view | The text only |
| git tracks the `.jj` folder | 1a | "git tracks the `.jj` folder here, so its files came with the repository. Kiro Crew doesn't start jj here. Check that folder before you run jj here yourself." | git's view | Can't happen |
| Git LFS | 1a | "This repository uses Git LFS, which jj doesn't support." | git's view | The text only |
| [Too many files in `.jj`](#when-kiro-crew-reads) | 1a | "There are too many files in `.jj`. Run `jj util gc`." | git's view | The text only |
| jj reports an error, or a read is too slow | 1a | "jj couldn't read this repository", or "jj took too long" | git's view | The text only |
| [git moved last](#did-git-move-last) | 1b | "The last command here was git's. Showing git's view until jj records something, for example with `jj describe`." | git's view | Can't happen |
| [A look fails](#if-a-look-fails), or takes too long four times | 4a | When git's list is shown: "jj couldn't look at your files, so this list is git's." Otherwise: "Showing what jj recorded at 13:40. Newer edits may be missing. Run `jj status` to see them." | Your change from a read, and [git's list or jj's](#if-a-look-fails) | What is recorded |
| Too much to show | 4a | "Showing the first 500 files. There are more." | jj's view, cut short | The same |
| Two newest operations, for more than a minute | 4b | "Two jj commands ran at the same time. Run any jj command here to join them." | The last answer, with its time | The same |
| Two versions of one change | 4b | "This change has two versions. Keep one, and run `jj abandon` with the ID of the other." | jj's view, with the ID of each version | The same |
| The workspace is stale | 4b | "This workspace is out of date. Run `jj workspace update-stale` in it. Edits that jj hasn't recorded go into a second version of your change." | What is recorded | The same |
| No remote, in "since trunk" | 6 | "This repository has no remote, so there's no main branch to compare with." | The text only | The same |
| Someone asks for a separate copy where [jj doesn't answer](#writing) | 13b | With `.git`: "This copy is made with git, so jj won't work in it", and the reason. Without: "No copy was made", and the reason | A git worktree, as today | Nothing is written |
| Nothing to start a copy from | 13b | "There's no finished change here yet. Run `jj commit` first." | Nothing is written | The same |
| Your local `main` has two versions, and there's no remote | 13b | "Your `main` bookmark has two versions. Run `jj bookmark list` to see them, and `jj bookmark set main -r` with the ID of the one to keep." | Nothing is written | The same |
| jj doesn't know your name and email | 13b | "jj doesn't know who you are yet. Run `jj config set --user user.name "Your Name"`, and the same for `user.email`." | Nothing is written | The same |

- git's view always says that it's git's, because it describes the parent of your change.
- None of the rows that end in git's view or in text only counts as jj support.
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
- **States:** empty, conflict, two versions of one change, merge, first commit, stale, git moved last, two newest operations, no remote, another name for `trunk()`, a file that's too large, an ignored file, one that only your global ignore file names, old settings that the person's own jj has moved, a repository copied with `cp -r`, a `.git` that jj doesn't use.
- **A read must change nothing except [its ID file](#if-a-look-fails), once for each settings folder. A look nothing but [what it leaves behind](#when-kiro-crew-reads).** Every test of one compares the list of operations, git's branches and the files before and after.
- **Git users keep today's answers.** For plain git repositories, each route must return the same values as before, except in the two rare cases that [PR 3](pr-plan.md#pr-3-recognise-a-jj-repository-everywhere) names. New fields may be there, but empty.
- **One test looks for jj anywhere outside the runner.**
- **A missing jj fails in CI** and skips on a contributor's computer.
- **Removing a workspace** has a test for each step in the table above, and one that stops Kiro Crew half way.

Which checks a branch has to pass before it goes up is in the [plan](pr-plan.md#how-they-go-upstream).

## What reviewers asked for

Reviewers raised these points on [#52949](https://github.com/kirodotdev/KiroCrew/pull/52949). Every branch here is checked against them before it goes up.

**Still open there.** These were notes. None of them blocks #52949.

| Point | Which pull request closes it |
|---|---|
| Start jj again only when its newest operation changed | PR 1b for the chip. Every later screen follows the same [rule](#when-kiro-crew-reads) |
| The change ID and the bookmark can be told apart, also when they're cut short | PR 1b |
| The change ID is a field of its own, not cut out of the text on screen | PR 1b |
| Screenshots of every changed state, tooltips included, and of a repository without `.git` | PR 1a and 1b for the chip, then each one that changes a screen |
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

- **Looks and writes in the strict sandbox,** where Kiro Crew runs its own jj. Only one read has been tried there. I expect both to work, because the follow-up card makes its git worktree there today. If a look fails, the page [shows less](#if-a-look-fails). If a write fails, everything that writes needs another way to run jj: stage 3, PR 20 and 21b, and `run_jj_isolated` in PR 19. Agents' own jj commands worked in the default sandbox on Linux.
- **macOS and Windows.**
- **Network disks.** Their clocks can differ from the computer's, and [who moved last](#did-git-move-last) compares two times.
- **Very large repositories.** In a clone with 29,878 commits, the label for a change with no bookmark near took about 50 ms outside the sandbox, twice the usual. The largest folder in which a look was timed had about 25,000 files.
- **Every value of every setting.** Each of jj's settings [has a decision](#settings). The ones that change what is recorded were run, with one or two values each.
- **How often two jj commands collide.** On 25 December, one repository with 18 workspaces had about 240 operations, and jj joined two newest operations twice. That's one day in one repository.
