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
- Separate copies: [making one](#making-a-workspace) · [putting its start back](#putting-the-start-back) · [removing one](#removing-a-workspace) · [after a stop](#after-a-stop) · [what was tried](#what-was-tried)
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
- **To recognise a repository, only four of jj's own files are read:** these two, the name and time of the newest operation in `.jj/repo/op_heads/heads/`, and the time of `.jj/repo/op_heads/type`. jj writes that last one once, when it makes `.jj`, and `cp -r` gives it a new time. jj may change any of them, so CI checks all four on both versions.

## Recognising a repository

1. **Walk up from the chat's folder.** Stop at the first folder that has `.jj` or `.git`. Never go up into a folder that `GIT_CEILING_DIRECTORIES` names, which is git's own setting against slow folders. So a search ends where git's own ends, or before.
2. **Only `.git`:** a git repository. git answers, as today.
3. **`.jj` and `.git`:** a jj repository, unless [git moved last](#did-git-move-last).
4. **Only `.jj`:** a jj repository, unless a git repository further up [keeps files of that folder](#a-jj-inside-a-git-repository).
5. **Neither:** say that there's no repository.

**What keeps today's answers for git users**

- **Today's functions stay.** Each of the five that PR 3 touches looks for one more name on its own way up, and no further up than it goes today. In a repository without `.jj`, each gives the answer it gives now. The answers of `main` are recorded in a test before anything changes.
- **Only a `.jj` with a `.jj/repo` in it counts.** An empty folder of that name is nothing.
- **Beside a `.git`, a `.jj` that can't be read means git.**

**Where jj answers, never run `git worktree add`.** jj doesn't work in the folder it makes. Where jj doesn't answer, [git still makes the copy](#writing), as today.

### A `.jj` inside a git repository

Without a `.git` beside it, nothing keeps a `.jj` folder out of git. In a test, one `git add .` in the git repository around it took 72 of its files along, and then every clone has them. Someone can also have tried jj in a sub-folder and gone on with git. In both cases the git repository keeps the folder's files, so git's answer is right there, and a copy of that repository has the files.

- **How Kiro Crew finds out:** it asks git once, in the repository further up: `git ls-files --error-unmatch -- <the folder with .jj>`. If git names a file, git answers, as today. If it ends with 1, git has none, and it's a jj repository. Any other end is git's to explain, so git answers.
- **When it asks:** only for a `.jj` without a `.git` beside it, inside a git repository. Nobody else gets a program more.
- **Three places don't ask in PR 3,** because they start no git today: the project chip, the Git tab's list of repositories, and the project list. There such a folder counts as a jj repository. Nothing is lost by that, but the chip no longer shows the branch of the git repository around it.
- **The price:** someone who works with jj on purpose in a folder whose files a git repository keeps gets git's view, as today.

### Did git move last?

This is only asked where `.jj` and `.git` share a folder. Both tools can move the repository there. git keeps a log of `HEAD`, and adds a line with the time each time `HEAD` moves. When jj moves it, the message of that line is exactly "export from jj". Kiro Crew asks in this order, and the first answer counts:

| # | Question | Then it was |
|---|---|---|
| 0 | Is a git merge, rebase, cherry-pick, revert, bisect or `git am` still unfinished there? | git, until you finish or abort it. `jj new` would delete what that command still has to do |
| 1 | Is this a `.git` that jj doesn't use, such as one from a later `git init`? | git, if git's last move is newer than jj's newest operation, or if jj has recorded nothing since `.jj` was made or copied. Otherwise jj, and also while git has no commit |
| 2 | Is the last line jj's, and does it name the commit that `HEAD` is at? | jj |
| 3 | Is no line of the log jj's? And is `HEAD` on a branch with a commit, or is the last line from before `.jj` was made or copied? | git. Someone tried jj there and stayed with git |
| 4 | Is `HEAD` on no branch, and did nobody switch since jj's last line? | jj. That's where jj leaves you, so a `git commit` there goes on from jj's work |
| 5 | Is the last line newer than jj's newest operation? Or is it from before `.jj` was made or copied, and jj has recorded nothing since? | git. The log counts in whole seconds, so the same second is no answer |
| 6 | Is the file `HEAD` newer than jj's newest operation? | git |
| 7 | Ask jj: is git's `HEAD` a parent of `@`, or a commit that jj has replaced itself? | jj. If it's neither, git |

Only the last one starts jj, for one read. The rest read a few small files:

- **Six names in git's folder,** for question 0: `MERGE_HEAD`, `CHERRY_PICK_HEAD`, `REVERT_HEAD`, `BISECT_LOG`, `rebase-merge` and `rebase-apply`. A linked worktree and a second workspace have their own. jj [deletes them](https://github.com/jj-vcs/jj/blob/v0.48.0/lib/src/git.rs#L2181) when it moves your change, and with them an edit that `git rebase --autostash` had put aside. git's log can't answer this: a git command that stops before it moves `HEAD` writes nothing there. The folder `sequencer` isn't one of the names. Where it's alone, `jj new` leaves it, and `git cherry-pick --continue` picks the rest.
- **git's log,** `logs/HEAD`, for questions 1 to 5. **`HEAD`,** its text and its time, for 1 to 6. **The file of its branch,** for 1 and 3: `refs/heads/<name>`, or `packed-refs`, or `reftable/tables.list` in git's newer format.
- **jj's [four files](#six-kinds-of-checkout).** "Made or copied" is the time of `op_heads/type`. "Recorded nothing since" means that the newest operation is at most a second newer than that.
- **A `.git` can be a file,** as in a linked worktree, a submodule and a second workspace. Follow the path in it, which can be relative to that file. Do the same when `git_target` names such a file, and follow `commondir` if there is one. Compare the two folders only then, or a jj user's `git commit` in a linked worktree gets git's view.
- **git's last move,** for question 1, is the newest of three times: the last line of the log, the file `HEAD`, and the file of its branch. `packed-refs` counts only where there's no log, because `git gc` writes it too.
- **A file that can't be read means git.** So does no answer from 1 to 6 where jj isn't started, as in PR 3. #52949's chip asks this rule from PR 3 on, or from PR 1a on if it's merged after PR 3.

| What happened last | What is shown |
|---|---|
| Any jj command that records something, a merge, `jj new root()` and a new repository without a commit included | jj's view |
| `git status`, `git fetch` or `git gc` | jj's view. They don't move `HEAD` |
| `git commit`, `git commit --amend`, `git stash` or `git rebase`, where jj had left you on no branch | jj's view. The next jj command [takes it in](#what-can-go-wrong) |
| A git merge, rebase, cherry-pick, revert, bisect or `git am` that isn't finished | git's view with a note, until it's finished or aborted |
| `git switch` or `git checkout`, and anything on a branch after that | git's view with a note, until `jj new` or `jj commit` |
| Someone tried jj once, left the `.jj` folder there and uses only git | git's view, from the start |
| Someone began with jj alone, then ran `git init` and `git add .`, and uses only git | git's view, also in a copy of that folder |
| Another workspace rewrote the parent of `@` | jj's view |

**What ends git's view?** `jj new` and `jj commit` always do: in 89 of 89 states each. `jj describe` did it in 53 of them, and `jj status` in 30. A command that finds nothing to record never does. After `git switch main`, with `main` right below your change, `jj status` has nothing to record. Then git's view stays until the next edit that jj records, or `jj new`.

**[Tested](checks/README.md) in 178 states:** 165 are right, on both versions, about 150 of them from files alone. The rule of version 2.2 of this design got 125 of them right. Nobody who used only git got jj's view. **The 13 wrong ones all say "git", so Kiro Crew writes nothing there:**

- Five are a repository where jj is new, before its first `jj new` or `jj commit`. jj's view begins with that.
- Three are [inside an agent's turn](#a-turn-that-ends-in-git): `git checkout -b` with a commit, `git switch main`, and that with a merge.
- Two are after `jj git colocation enable`, which tells git to keep no log: a `git commit`, and a `git switch main` that jj has taken in.
- Two are a jj user's folder that was copied with `cp -r`.
- One is a `.git` that jj doesn't use, after `git gc`, once its log has run out.

**Question 0 came later, and the script doesn't have it yet.** The [small fix for the update](pr-plan.md#before-pr-1-one-list) showed that it was missing. I then stopped a git command half way in ten ways. By the other questions, nine of the ten would be jj's. `jj new` deleted what git had left in all ten, on both versions. A look, `jj status` and `jj describe` left it alone. The pull request that builds the rule adds these ten, and the way back after each.

#### A turn that ends in git

In the files, an agent that typed `git switch main` looks the same as a person who went back to git. So Kiro Crew asks before each turn and after it. If the answer was jj before and is git after, the agent did that, and Kiro Crew keeps the last line of git's log. **As long as it's still the last line, prompts go on naming jj,** in a new chat too. They say: "If you typed a git command that moved `HEAD`, run `jj status`." That ends git's view if there was something to record, as said above. This changes only the words for agents. What Kiro Crew shows and writes follows the folder alone, so it's git's until jj has answered.

If the turn left a git command unfinished, prompts say that first: "A git rebase isn't finished in this folder. Finish it with git, or abort it, before you run `jj new`."

**When the two can't be told apart, git's view is the answer.** It takes nothing from a git user and writes nothing. Someone who went back to git also expects branches and staged files, not change IDs.

**The note** says "This is git's view, because git was used here last." It names no command: of nine that I tried in a git user's checkout, seven put a new file into git's list, `jj status`, `jj describe` and `jj util gc` among them. It links to the help page, which says how jj's view comes back, and how to remove `.jj` for good. The page says first: finish or abort a git merge or rebase before you type `jj new`.

**Every text with git's view can be closed,** and Kiro Crew remembers that for the repository. That goes for the note and for the [reasons](#what-can-go-wrong) that win over it, such as Git LFS. Where git moved last, each of them also goes away by itself: once jj's newest operation is seven days older than git's last move. Where git keeps no log, that's when jj's newest operation is seven days old.

**A setting turns jj's view off** (PR 1b). Then git answers wherever there is a `.git`, and jj doesn't start. Where there is none, [the text](#what-can-go-wrong) says that the setting is off. Agents are told nothing about jj then, as if there were no `.jj`.

## Finding and starting jj

- **Finding it.** Kiro Crew already has a rule for `gh`, `glab` and `az`: use a copy that your own user could run, and refuse one that belongs to another account, that anyone can change, or that is inside the project ([decided on 3 December](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/decisions/2026-12-03-pull-request-monitors-run-a-user-owned-gh-glab-or-az-by-default.md?plain=1#L8)). jj should get the same rule, and [the RFC asks for that](pr-plan.md#what-the-rfc-asks). The stricter rule for git accepts only system folders. It would miss a jj from Homebrew, cargo, mise or a download, and no released Debian or Ubuntu has a new enough one.
- **Version.** Read `jj --version` when a `.jj` is first met, and again at Refresh or when that file changes. Compare the three numbers. Too old is a reason of its own, and the text names both versions.
- **One runner.** In Kiro Crew itself, all jj commands go through one function: strict sandbox, fixed flags, a time limit, a limit on output, and only one write at a time per repository. A test fails if jj is started anywhere else. [#52949](https://github.com/kirodotdev/KiroCrew/pull/52949) puts it beside the Git tab's code. [PR 1a](pr-plan.md#pr-1-run-jj-from-one-place-and-the-project-chip) moves it to a place that everything can use, before anything else needs it. It brings what the chip and PR 11 use. The lock and the time limits for writes come with the first pull request that writes, PR 13b.
- **Two programs can't import it:**
  - *The scripts of the pull request skill* get [one small `kirocrew` command](pr-plan.md#pr-12-the-pull-request-skill-and-conductors-checks) that calls it.
  - *The program on a remote machine* is [one file that needs only Python 3.9](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/remote_session/workspace_tools.py#L1-L6). It carries a short list of its own: a jj that isn't inside the project, and its version. The checks on the repository: its owner, links, settings that came with it, and a `.jj` folder that git tracks. A settings folder of its own, the same fixed flags, and the same [place for every setting](#settings). The same [rule for names](#finding-and-starting-jj). Limits on time and output. A test gives both the same repositories and compares the answers. The rule that jj runs only in a sandbox [has to be settled for that machine first](pr-plan.md#pr-23-remote-sessions).
- **Only local work runs there.** The strict sandbox [hides sign-ins](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/docs/architecture/security-deep-dive.md?plain=1#L98-L104) such as your SSH keys. A read, a look, a commit and a new workspace don't need them, and the follow-up card [makes its git worktree there](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/dashboard/handlers/worktree.py#L181-L191) today. Two things can need them:
  - *The fetch of `kirocrew update`* stays git's, with the checks it has now. Then `jj git import` takes over what git fetched, and the update goes on from exactly the commit that was fetched.
  - *A push* is started by an agent, in the agent's own sandbox.
- **Flags.** A read has `--ignore-working-copy --at-operation=@`. A look has [two of its own](#when-kiro-crew-reads). Both have `--no-pager --color never`, and a template that prints JSON.
- **Fixed fields only, with one exception.** The text of `jj status` names the operation of a look, and the files that jj didn't record. No template has either. CI checks that text on both versions, and a line that doesn't fit counts as "can't tell".
- **Limits.** 1.5 seconds for a read or a look, and the page waits 2. After a read that took too long, one more gets ten seconds, because jj may have to build its index again. A write gets two minutes, and the step that fills a new copy with files gets ten.
- **One function writes every name.** jj reads most names on its command line as an expression, so a bookmark called `a|b` would mean two. PR 4c brings this function, because its texts are the first with a name in a command. If another pull request needs it earlier, that one brings it. The form depends on the place. This is it for the name `fix(login)`:

  | Where the name stands | How it's written |
  |---|---|
  | The bookmark of a push | `exact:"fix(login)"` |
  | A bookmark in an expression, as after `-r` | `bookmarks(exact:"fix(login)")` |
  | The new or changed bookmark of `jj bookmark create` and `jj bookmark set` | `"fix(login)"`. With `exact:`, jj stops with an error |
  | A workspace in an expression | `"fix(login)"@` |
  | The workspace of `jj workspace remove` and `jj workspace forget` | `fix(login)`. With jj's quotes or with `exact:`, jj says "No such workspace", exits with 0 and does nothing |
  | A file | `root-file:"fix(login)"` |
  | A change | Its full ID |

  Inside the quotes, `"` and `\` get a backslash, a control character becomes `\x` with two digits, and every other letter stays as it is. That isn't JSON, because jj doesn't know `\u00e9`. It was right for each of 56 files and 14 bookmarks.
  - *A command that a person copies or an agent gets* goes through it too. A plain name stays as it is there: letters, digits, `_` and `/`, with single dots or dashes between them. Any other gets the form from the table, and then the whole word is quoted for a shell, as [`shlexQuote`](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/website/src/utils/posixQuote.ts#L30) does today. In a test, a file called `x|login.py` had a conflict, and the plain command took `login.py`.
  - *A push* is typed by an agent, outside the runner. So Kiro Crew hands it the bookmark's name in the right form (PR 12b, 15 and 17a). In a test, a push of `x|main` would have moved `main`.
- **One function cleans every name and text before it's shown,** or put into a message for an agent. Branch names, file names and descriptions come from other people, and can hold line breaks or marks that turn the reading direction. PR 1a brings this, because agents are told the reason why jj doesn't answer from PR 11 on, and one of the reasons names a file from the repository.
- **Where the rest goes.** The Git tab's jj answers go in a new file next to git's, and each route picks one at the start. Git's code isn't touched, with one exception: the files that jj makes up for a conflict are [left out of git's list](#if-a-look-fails).

### Where git leaves something out

git can be told to change a file on its way into the repository, or to leave it alone. jj knows none of this, so it would see such files as changed or deleted:

- **a filter,** such as Git LFS, from any of git's attributes files
- **a sparse checkout** that git made
- **the marks "skip-worktree" and "assume-unchanged"** on single files

There, Kiro Crew shows git's view with the reason. It doesn't look and it doesn't write. It asks before every look and every write, because any of these can change at any time. In a clone with 34,522 files that took 0.2 to 0.3 seconds.

## Settings

jj reads your settings to decide what `trunk()` is, which files it leaves alone and who you are. Kiro Crew gives jj a settings folder of its own, with a link to your git settings, and passes in every jj setting that changes an answer.

| What jj is given | `trunk()` right? | Do files you exclude stay out of history? |
|---|---|---|
| An empty folder | No. It gives another commit, with no error | No |
| An empty folder, plus the value of `trunk()` | Not if it uses another alias of yours | No |
| A folder of its own, plus every jj setting that changes an answer | Yes | No. It doesn't see your global ignore file in `~/.config/git` |
| **The same, and a link to your git settings folder** | **Yes** | **Yes** |

- **Why the link?** jj looks for git's settings folder beside its own. The folder has a link to yours, so your global ignore file counts. `HOME` stays yours, for `~/.gitconfig`. In a test without the link, making a separate copy put an ignored file into the person's own change, and jj didn't mention it. With the link, the file stayed out.
- **What is passed in:**
  - all revset and fileset aliases, `trunk()` and `immutable_heads()` included
  - your name and email, and the names that jj notes with each operation
  - which new files are recorded and how large they can be, and the working copy settings
  - which commits are private, whether jj keeps commits that git no longer names, whether a commit carries its change ID, and what jj notes when git brings another version of one
  - which bookmarks are tracked
  - when a merge is a conflict, and which markers you get in your files
  - for the changes that [a task run](pr-plan.md#pr-16-task-runs) finishes: the lines that you let jj add to each description, such as `Signed-off-by`
- **When each one comes:** PR 1a brings the aliases, and the list with a decision for each setting. What only a look or a write needs comes with the first one: which files are recorded, the working copy, conflicts and the markers with PR 4b, and what jj puts into a commit, private commits and tracked bookmarks with PR 13b.
- **One kind of alias is dropped:** one with the name of a function that Kiro Crew's own questions use, such as `tags()` or `heads(x)`. With it, jj would answer another question, without an error. The log says so. The ones that jj ships as aliases for people to change stay, `trunk()` among them.
- **Where Kiro Crew's own jj goes its own way:**
  - It doesn't sign commits. The jj commands that an agent types follow your own settings.
  - `snapshot.auto-update-stale` is left out. In a test with it, `jj status` took newer edits off the disk and put them in a second version of the change, and nothing said that the workspace was stale. So a [removal](#removing-a-workspace) would have gone on.
  - `experimental-advance-branches` is left out, because Kiro Crew moves no bookmark that nobody asked it to move.
  - A value that you set for one command only, such as `jj log`, doesn't count, because `jj config list` doesn't show it.
- **Is that all of them?** `jj util config-schema` prints every setting that jj knows, about 150. Each one has a decision: passed in, set by Kiro Crew, or left out on purpose. A test in PR 1a fails when one has none, so a new jj can't bring one unseen.
- **How they're read:** one `jj config list` in the repository's folder, with a template that prints one line of JSON for each setting, because a value can go over several lines. It's the only command that sees your settings, and it prints them. In a repository that was copied with `cp -r` or came from another computer, it also does what your own next jj command would do there: jj makes a new entry for it in your settings folder. It took 13 to 14 ms. Kiro Crew keeps the answer until one of the settings files changes: yours, the repository's or the workspace's.
- **Where they stand on the command line:** after the subcommand, all of them, and `snapshot.auto-track` last. A look is `jj --no-integrate-operation status --config-file=<file> --config=snapshot.auto-track='none()'`. jj drops a `--config` in front of the subcommand without a word when another one follows it. In a test, the new files of a person with `auto-track = "all()"` were then copied by a look, and recorded by `jj workspace add`. A test with that setting comes with PR 4b.
- **How they're passed in:** in one file, with `--config-file`. jj writes the command line of every operation into its list, and people read that list. In a test, a line had 637 characters with the settings on it, and 167 with the file. Only `snapshot.auto-track` and the [mark](#writing) stay on the command line.
- **One settings folder for each checkout.** jj puts an ID into a repository that has settings of its own. In a test, someone copied such a repository with `cp -r`, and Kiro Crew's jj was the first to run in the copy. With one folder for all checkouts, jj gave the copy a new ID, and the person's own jj no longer found their settings there. With a folder for each checkout, it did.
- **Repositories last used with a jj before 0.38.** Those versions kept settings inside `.jj`. The first newer jj that runs there [moves them](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/CHANGELOG.md?plain=1#L1444-L1451) to the settings folder it was given. If Kiro Crew's read did that, your own jj would no longer find them. So Kiro Crew doesn't start jj there. It names the file, so you can read it first, and the help page says how your own jj moves it. After that, Kiro Crew works normally. jj [leaves a link](https://github.com/jj-vcs/jj/blob/d16ee1fc88a72c54142241b079a34bbf3b033bc0/lib/src/secure_config.rs#L286-L316) in the file's place, or a copy on Windows, and Kiro Crew accepts that one once the repository has an ID. In a test, with and without `.git`, a read, a look and `trunk()` were right, and the person's own jj still found its settings. A [note in jj's code](https://github.com/jj-vcs/jj/blob/d16ee1fc88a72c54142241b079a34bbf3b033bc0/lib/src/secure_config.rs#L324-L325) says that 0.49 may only warn about such a file, and no longer move it.
- **Repositories where git tracks the `.jj` folder.** Beside a `.git`, jj tells git to leave that folder out. Its files get there when someone adds them on purpose, or where there was no `.git` beside it: with `git init` and `git add .` later, or with one `git add .` in [the git repository around it](#a-jj-inside-a-git-repository). Kiro Crew doesn't start jj there.

## What apps can call

Apps use Kiro Crew through its SDK, not through its inner code. Three things are added there. Two of them answer questions:

| | `repository_kind(path)`, in [PR 19a](pr-plan.md#pr-19-make-live-and-what-apps-can-ask) | A few fixed questions, in PR 19b |
|---|---|---|
| What it does | [Walks up](#recognising-a-repository) and reads files. It never starts jj | Kiro Crew's gateway runs the jj command through the runner, and gives back fixed fields |
| What it takes | A folder | A folder and the name of the question, such as "the workspaces" or "how far behind is each". An app never passes a jj command |
| What it gives back | `git`, `jj` or nothing, the top folder, whether jj uses a `.git` there, whether it's a second workspace, and [which tool moved last](#did-git-move-last), if the files alone can tell | The fields of that question |
| When it can't | It still says `jj` when jj is missing or git moved last, because the folder is still a jj repository | The reason, as under [What can go wrong](#what-can-go-wrong) |

- **Why doesn't an app run jj itself?** The parts of an app that do the work, such as Dev Fleet's list, its fetch and its rebase, run in Kiro Crew's standard sandbox, and the runner starts jj only in the strict one. An earlier version of this design had a function that runs any jj command from a list. It would have been refused in just those places.
- **The questions are settled together with the first app that needs them,** so 19b goes to review beside a draft of [PR 20a](pr-plan.md#pr-20-dev-fleet). They aren't in the RFC for phase 1.
- **The third one makes a workspace, moves its work onto the newest `trunk()`, and removes it.** It also comes with PR 19b. It goes through the same functions as Kiro Crew's own copies (PR 13b and 14b), so an app can't skip a check.
- **Fetching stays git's,** with the function that apps already have.

## When Kiro Crew reads

jj learns about an edit when someone runs a jj command, and that command also records it.

- **Kiro Crew must not record by itself.** Recording adds an operation and puts your new files into your change. That should happen when you or your agent run jj, and not because a page is open.
- **Reading only what is recorded isn't enough.** After an agent has edited files, that list can be empty.
- **A look solves both.** With the option [`--no-integrate-operation`](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/CHANGELOG.md?plain=1#L1108-L1109), jj compares the files on disk with your change and keeps the result to itself.

**A look is two commands:**

1. `jj --no-integrate-operation status --config=snapshot.auto-track='none()'`. When something changed, its text names the operation that it kept to itself. It also names your new files. The second option keeps it from copying them. It has to be the [last one](#settings).
2. One read at that operation. It has every list that the page needs, at the same moment: the changed files, the text of a file, the history, and everything since `trunk()`.

**What a look leaves behind** is what `jj status` leaves, or less. It adds nothing to your change, your history or an ordinary push. It leaves a copy of the edited file and of its folders: 9 to 11 small files for each look after an edit, as many as `jj status` leaves. With `.git`, about half of them are in there. Until jj records your newest edits, every look also leaves one commit that `git log --all` shows, because jj keeps it under a name of its own.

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
- **Two jj commands at the same moment** can leave a repository with two newest operations. The next ordinary jj command joins them. A look would do that too, so Kiro Crew counts them first. While there are two, the page keeps its last answer with the time, and looks again as soon as the small file changes. If it has no answer yet, it reads one of the two by its ID, which joins nothing. It says something only when there are still two after a minute. Making and removing a copy is different: that writes anyway, so it [joins them itself](#making-a-workspace).

**How long a look takes.** In the strict sandbox, one read took 0.26 to 0.33 seconds, on a busy Linux computer. In a later test there, with small repositories, the slowest start of all took 0.66. Outside a sandbox, in a clone with 34,522 files and 29,931 commits:

| What changed since jj last recorded | A look | If it copied new files too |
|---|---|---|
| Nothing | 0.07 to 0.13 s | 0.06 to 0.17 s |
| One file | 0.10 to 0.27 s | 0.09 to 0.30 s |
| And 10,000 new files that nobody ignored | 0.13 to 0.21 s | First 6.9 and 8.0 s, then 1.2 to 1.4 s |
| Every file has a new time and the old content | 0.6 to 1.4 s | 0.9 to 1.9 s |

Those are the times of `jj log` as a look. `jj status` took 0.24 and 0.26 seconds with the 10,000 new files. git's own `git status` took over 3 seconds in the same clone.

**The slowest look here** was in a repository with 5,000 files that all had new content: [1.8 seconds with 0.47.1](checks/time-0.47.1.txt), and [1.7 with 0.48.0](checks/time-0.48.0.txt). That's over the limit of 1.5, so it takes a second try.

**A look that is stopped isn't wasted,** because jj keeps what it has stored so far. In a test with 15,000 rewritten files, looks were stopped after 1.5 seconds each. On a busy computer the eighth one finished, and on a quieter one the fifth or sixth. So the page tries up to four times, and goes on at the next reason to look. PR 4b counts again inside the sandbox, where everything starts more slowly. Until a look succeeds, the page shows the next best thing.

### If a look fails

A look has to write into jj's store, and a read doesn't. In the strict sandbox [both worked](#not-proven-yet), on one Linux computer and in small repositories. If looks fail somewhere else, such as on macOS, the sandbox isn't opened up for them. The page then shows less. That is also what PR 4a shows before PR 4b brings looks, and what is shown after a `git commit` that jj hasn't taken in:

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
| Git tab, history | What `jj log` shows: your own `revsets.log`, or else jj's. `jj config list --include-defaults revsets.log` prints the one that counts. jj's has the work in every separate copy too | Read at the look's operation | When it's open and something changed |
| Git tab, what changed while the agent worked | [The list of a turn](#undo), from the look at its start and the one at its end | Read, at the operation of the second look | When you open that turn |
| Git tab, operations | The newest operations: number, time, description, the files each one changed, and whether it's [Kiro Crew's](#writing) | Read | Only when you open it |
| Git tab, since trunk | The difference from the place where your work left `trunk()`: `--from 'fork_point(trunk() \| @)' --to @` | Read at the look's operation | Only when you open it |
| File diff | The file in `@-`. In a merge, `@-` is two changes. Then the left side comes from `jj diff` with all lines, which compares with both parents merged | Read | When the file is open |
| About, doctor | Bookmark and change of Kiro Crew's own checkout | Read | Once per visit |
| Code tab of a Slack channel (PR 17b) | One difference for each helper: from the channel's start to the `@` of the helper's workspace | Look, in each helper's folder | When it's open and something changed |
| Build stamp (PR 18) | The commit of `@`. git then reads its tree ID from the store | When a person starts a pod, a look that also copies new files. When its build is only checked, an ordinary look | At those two moments |
| Questions of an app (PR 19b) | [What the question says](#what-apps-can-call) | Read or look | When the app asks |
| Files for a cloud crew (PR 24) | The list of files in `@`, and whether any has a conflict | Look. New files are named, and you choose | Once, at the launch |

- **The build stamp needs a look that sees new files.** In a [test](checks/README.md), a read gave the tree without the newest edits, so a pod would call an old build current. A look gave the tree of the files on disk.
  - *Copying new files* happens only when a person starts a pod. [An app can ask whether a build is current](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/apps/backend_sdk/checkout_build.py#L82), at any time. That gets an ordinary look, and if it names a new file, the answer is that the build may be old.
- **In a merge whose parents conflict in a file,** the left side has conflict markers, and the page [says why](#what-can-go-wrong).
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

- **Never with `--ignore-working-copy`.** With it, jj doesn't see edits on disk, and it doesn't list files that are too large to record. There are two exceptions, and neither changes a file: joining [two newest operations](#making-a-workspace), and dropping the [start of a removed copy](#removing-a-workspace), which no folder uses any more.
- **Never your new files.** In your own folder, a command of Kiro Crew's leaves automatic tracking off, as the [last setting](#settings) on its command line. So your new files stay unrecorded. Edits of files that jj knows are recorded, as with any jj command.
- **Always with `-m`.** Without it, jj opens an editor and waits.
- **No name, no commit.** jj doesn't read git's name and email. Without its own, it commits with no author, and [refuses to push that later](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/cli/src/commands/git/push.rs#L874-L883). So Kiro Crew checks first. If one of the two is missing, it writes nothing and shows the commands that set them.
- **Check, decide and write under one lock,** so that two chats can't act on the same old state. It's a lock on a file, so it also holds between two programs of the same Kiro Crew. What Kiro Crew has noted is read again once the lock is held. A pod has its own lock and its own record of folders. Between the two, only jj's own handling of parallel commands helps.
- **Check for conflicts after every write.** jj doesn't stop at a conflict. It exits with 0 and records it. Before a write that moves your own change, [try it first](#undo).
- **What only git's index holds.** jj doesn't use the index, and sets it back when it moves your change. A version that you staged with `git add`, and edited again since, is gone then. So before such a write, Kiro Crew asks `git status --porcelain`. If a file has two letters there and none of them is `U`, as in `MM`, it writes nothing and names the file.
- **After a failure, read again.** Don't assume that nothing happened.
- **No bookmark until something is published.** Extra bookmarks are clutter in everyone's list. The one exception is the last step of a task run, which gets a branch today too. In a jj repository it gets the bookmark after [its work has moved off the copy's start](#making-a-workspace), and never before.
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

jj finds it with one expression: `coalesce(trunk() ~ root(), bookmarks(exact:"main"), default@- ~ root())`. The second part isn't a plain `main`, because an alias of yours with that name would give another change. `default` stands for the name of your own workspace. The steps below ask this in the copy, where a plain `@-` is the copy's own parent: in a test, no copy was made then, or one with the files of an older version. A notice at the top of the new chat, or the Bot's or channel's first note, says which one it was. This [gave the right files](checks/README.md) in five repositories: two without a remote, one that was git's before, and clones whose main branch is `main` or `develop`.

**If there is nothing to start from,** nobody has finished a change yet. Then no copy is made, for either group, and the text says why.

**A copy never sits on a change of yours.** If it did, jj would treat it as part of your work. In a test, the person typed nine everyday commands in their own folder, one at a time. After six of them, `jj squash` and `jj absorb` among them, the copy was stale: jj stopped working in it until someone ran `jj workspace update-stale`, and that took a new file off the copy's disk. So a copy whose start you can still rewrite gets **a start of its own**: one change with the same files, on the newest one below that nobody can rewrite. Then all nine left the copy alone, and seven commands of the agent, a rebase onto `trunk()` included, left the person's side alone. jj gives [the same reason](https://github.com/jj-vcs/jj/blob/v0.48.0/cli/src/commands/workspace/add.rs#L74-L80) for where its own new workspaces start since 0.48.0.

- **What it's called:** `private: start of the separate copy "<title>"`. Those rows show up in your `jj log`, so each says what it is. "private:" is the word that jj's own help uses for changes that shouldn't be pushed: if you have set `git.private-commits` as in that example, jj refuses to push it, or anything on top of it.
- **It stays as it was made.** Everyday commands such as `jj absorb` can put an agent's work into it. Nobody takes that change over, so Kiro Crew [puts it back](#putting-the-start-back) after each turn.
- **Taking the work over: first the place, then a name.** `jj rebase -s <the first change of the work> -o default@-`, and then the command that gives it a branch name. The other way round, a push also publishes the "private:" change with all your unpushed work in it, unless you have set `git.private-commits`. [The card](#what-can-go-wrong) has both commands in this order.
- **Before the name, one check: is the start still below the work?** An agent can rebuild its history. After `jj parallelize` of the start and its first change, the start is still there once the first command has run, and a push would publish it. This finds it: `(present(<the start>) | description(substring:"private: start of the separate copy ")) & (trunk()..<the last change of the work>)`. The first half finds a start that got another text, and the second one a copy of the start, as `jj duplicate` makes it. `jj abandon` of what it finds takes the start out, and every file stays. For the card, Kiro Crew asks this of a trial of the first command: `jj --no-integrate-operation rebase …`, and then `jj log` with `--at-operation=<trial ID>`. In [12 of 12 runs](checks/README.md) of six ways to rebuild it, the trial said the same as the real one, and no start was left.
- **Publishing from inside the copy:** the agent moves its work first, with `jj rebase -s <the first change of the work> -o 'trunk()'`, and then it pushes. Wherever a copy has a start of its own, the first message for the agent says so: "Before you push, move your work: `jj rebase -s <first change> -o 'trunk()'`." On `default@-`, that push would also publish finished changes of yours that you haven't pushed.
- **Three commands of yours still stop jj in a copy.** One is `jj abandon` of its "private:" row. The second is a rebase of everything you have after a fetch, `jj rebase -s 'roots(trunk()..mutable())' -o 'trunk()'`. `jj rebase -b @ -o 'trunk()'` doesn't do it. The third is the card's own first command, if you changed your work since the copy was made. Then the copy is out of date, and [the text](#what-can-go-wrong) has the commands. In a test they brought back every file of the agent, also one that jj hadn't recorded yet.

**The steps.** Everything happens under Kiro Crew's lock for that repository, after [clearing](#after-a-stop) what an earlier try left. `<start>` is the expression from above, such as `default@-`, in every command, and never an ID from before. jj may still have to take in a `git commit` of yours, and then the expression names another change.

1. **Is something at that place already,** or does git have an entry for it? Then no copy is made, nothing is touched, and [the text](#what-can-go-wrong) says which of the two it is. The folder goes where today's git worktree goes, with the same name: `<repository>-wt-<title>`. The workspace gets the title and six random letters, and a name is never used twice.
2. **Write the record,** with the state `making`. Make the empty folder, and note its number on the disk. Not the number of the disk: that one can be another after a restart. Note which part of the repository you have checked out, because the copy gets the same part.
3. **`jj workspace add`, without files,** at the newest change below the start that nobody can rewrite: `-r 'heads(::(<start>) & immutable())'`. It's the only command in your own folder, and it's short. It gets `--colocate` when your folder has a `.git`, so that tools that only know git keep working there.
4. **In the copy: go to the start.** First note its commit ID, before any file is written, because the [clean-up](#after-a-stop) compares with it. If the copy gets a start of its own, note the change ID of its current change as well, because that one becomes the start. Then `jj new <start>`, or for a start of its own `jj restore --from <start>` and `jj commit -m 'private: start of the separate copy "<title>"'`.
   - *If your change is a merge,* `<start>` is two changes, and `jj restore` takes only one. Then `jj --no-integrate-operation new --no-edit <start>` merges them as a trial. Note that one, and restore from it: `--from 'at_operation(<operation of the trial>, <commit ID in it>)'`. The ID alone doesn't work, because the trial isn't part of the repository.
5. **In the copy: `jj sparse reset`,** which writes the files. If your own checkout is limited to some parts, it's `jj sparse set --clear` with `--add <path>` for each of them. This takes the longest and holds no lock that others wait for.
6. **Look at the result.** `jj status` finds no changes, the folder has the right name, and the files on disk are those of the start. Note jj's newest operation, and the commit ID that the copy's start has now. That one is "the start as it was made" from here on. The one from step 4 won't do for that: once you have two finished changes that you haven't pushed, a comparison with it finds a difference where there's none. Only now the state is `made`. That has to be safely on the disk before an agent may start. Otherwise the clean-up after a power cut would take the agent's folder for a half-made one.

**When jj has two newest operations,** a read stops with an error. That happens often while other agents work. When it makes, removes or clears a copy, Kiro Crew joins the two with an ordinary command, `jj --ignore-working-copy op log -n 1`, and asks again. Beside three busy agents, 25 of 36 copies weren't made without that. With it, all 24 were.

After each turn in the copy, Kiro Crew runs `jj status` there, [puts the start back](#putting-the-start-back) and notes jj's newest operation. So a folder that someone deletes by hand loses nothing from before the last turn.

**Why two commands instead of one?** jj holds a lock while it makes a workspace, and every other jj command waits for it. In the clone with 34,522 files, one command took 16 and 18 seconds, and a look beside it waited 14.6 and 17.1 seconds. With two, a copy took 14 to 23 seconds, and of 292 looks beside it none waited a second.

**What the start can bring,** all tested:

- *A conflict in it:* the copy's files have conflict markers, and jj reports success. The notice says so.
- *Two versions of your local `main`,* and no remote: no copy is made, and [the text](#what-can-go-wrong) says how to keep one of them. jj itself wouldn't stop: the copy would sit on a merge of both. So Kiro Crew counts first.
- *Your current change is a merge,* so `@-` is two changes: the copy gets the files of both, merged as jj merges them. Taken over, the work sits on both.
- *A main branch with another name,* such as `trunk`, and no remote: it isn't found, so new work starts from your last finished change. The notice says that too.
- *A git submodule:* its folder is empty in the copy, as it is in a new git worktree.

**What a copy costs you**

- Your edits of files that jj knows are recorded when it's made. If you sign your changes, that one has no signature until your next jj command that changes it.
- One more row in `jj log` while it lasts, and two with a start of its own.
- If your own folder is stale, no copy is made, and the text names the command.

**Copies that exist already** as git worktrees keep working as they do today, until they're removed. The record says which kind each one is.

**Your yes counts in a copy as far as it does today,** and no further (PR 13a). For a git worktree of the same repository, Kiro Crew doesn't ask again about the settings for Claude Code, Codex and the like, for the same files at the same place in the project. The AWS profile comes along too. It does ask again about the folder's own hooks and about a project's MCP servers.

### Putting the start back

`jj absorb`, `jj squash -u` and `jj edit @-` can each put an agent's work into the start of its copy. PR 11 even recommends the first one. After each turn, and once more before a removal, the work comes out again, into the change above:

1. **Is there anything to do?** `jj interdiff --from <the start as it was made> --to <the start> --summary` compares what the two change. If it prints nothing, all is well. If the start is gone, or nobody can rewrite it any more, there's nothing to do either. Comparing their files would be wrong: once an agent has moved the start onto a newer `main`, they have other files, although nobody wrote into it.
2. **Something has to sit on it.** If the agent works in the start itself, `jj new`. If nothing sits on it, `jj new --no-edit <the start>`, with the description `wip: left in the separate copy "<title>"`.
3. **If the start sits somewhere else now,** a trial says what it would be there: `jj --no-integrate-operation duplicate <the start as it was made> -o <where it sits>`. What it makes is called `at_operation(<operation of the trial>, <commit ID in it>)`. The ID alone gives an error, because the trial isn't part of the repository.
4. **`jj restore --from <the start as it was made> --into <the start> --restore-descendants`,** or after step 3 with the one from the trial. The start is then as it was made. The changes above it keep all their files, so the work is in the first of them.

- **Why not just the last command?** It's right after `jj absorb` and `jj squash -u`. But in three of nine cases it lost sight of the fix or mixed in other people's news: after `jj edit @-` and an edit, after `jj squash -u` and `jj new 'trunk()'`, and after a rebase onto a newer `main`.
- **With all four, the takeover was right after each of [ten turns](#what-was-tried),** also when the person had changed the same file in the meantime. The copy's files on disk stayed as they were each time.
- **A stop in the last step** can leave two versions of the start. The next time they're joined first, in the one that the copy sits on. If anything here fails, the folder stays, as at step 5 below.

## Removing a workspace

The hardest part of the design. Three things look safe and aren't:

- Asked from another folder, a workspace with a new edit looks **empty**.
- A file over 1 MiB isn't recorded, and `jj status` still exits with 0.
- `jj workspace remove` **deletes ignored files without a word**, and it deletes whatever folder has that name by then. In a test, two workspaces had swapped their names.

So Kiro Crew never runs that command. It gives the folder another name first, checks it there, and deletes it a day later. Up to step 9, every "no", every error and every time limit gives the folder its old name back, and the card says why.

| Step | What happens | The folder stays when |
|---|---|---|
| 1 | Is it ours? The state is `made`, it's still the same folder by its number, and jj knows it by our name | Any of the three is a no |
| 2 | Is it in use? By a chat, a sub-agent or another program that Kiro Crew started. It can't see your own editor or terminal | Something uses it |
| 3 | The state is `removing`. The folder gets a new name beside the old one: `<folder>.removed-<six letters>` | It can't be renamed, as can happen on Windows while a file in it is open |
| 4 | `jj status` in it. This records the latest edits, new files included | It fails, or says "stale" |
| 5 | Does that name a file as not recorded? If not, [put the start back](#putting-the-start-back) | It does, or the start can't be put back |
| 6 | Walk the folder, and note every file with its size and time. Compare them with the files that jj recorded. This finds ignored files, which jj never mentions | A file is left over |
| 7 | Is the same part of the repository checked out as at the start? | It isn't |
| 8 | Was the person told about every change that was made in it? | One is missing, or jj's list of operations can't tell |
| 9 | Ask for the name once more | The name changed |
| 10 | Leftover edits get the description `wip: left in the separate copy "<title>"`. Then `jj workspace forget`, and `git worktree remove` for git's entry. The copy's own start goes too, if nothing sits on it, no bookmark names it and it's [as it was made](#putting-the-start-back). The state is `removed` | One of them fails. Once jj has forgotten the name, the next try goes on from there. Before that, the folder gets its old name back |

**A day later the folder is deleted.** Kiro Crew does that when it starts, when it makes or removes a copy, and in the clean-up that runs anyway. If a file in it is new or changed since step 6, the folder stays, and the card names that file. So a removed copy takes disk space for a day, and not for good.

- **Only that one folder is touched then.** Never git's entry by the old place, because a new copy with the same title can be there by now.
- **Kiro Crew has a function that deletes a folder this way:** [`remove_leftover`](https://github.com/kirodotdev/KiroCrew/blob/35b836b2a9b0aac900f6722d868dc1834b42df7e/src/kiro_crew/dashboard/handlers/worktree_leftovers.py#L131) compares the folder and its files with a receipt while it deletes. It gets a new receipt right before that. The folder's number in it has to be the one in the record, and its files have to be those of step 6. The number of the disk and the folder's age are read then, because a restart can change the first. A receipt from the day before wouldn't do: it runs out after seven days, and Kiro Crew may not have run for longer than that.
- **If the disk says no,** the card says so, and Kiro Crew goes on with the next folder. It tries again the next time.
- **If nobody has taken the work over by then,** its start is still there. The record keeps the start's ID, with the state `deleted`, and the start goes once nothing sits on it.

**What each part means**

- **What does "told" mean, for step 8?** The card with the ID and the description of each change was on your screen, or the message arrived in the channel. A note to the agent isn't enough. The card isn't folded, and has [the commands that take the work over](#what-can-go-wrong).
- **A way out of every "no".** Each text has a command, or says what to do with the folder. A command has the name that jj has for the folder at that moment, because someone may have renamed the workspace. With the old name, `jj workspace remove` exits with 0 and does nothing. After a no at step 1 or 9 there's no command, because the name may belong to another folder then.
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
| `making` | Kiro Crew walks the folder first, as in step 6. If only files of the start are in it, all that this one try made is taken back. Nobody had been let in yet. If there's anything else, it stays, and the card names that file |
| `removing`, and jj has already forgotten the name | Step 10 is finished |
| `removing` otherwise | The folder gets its old name back |
| `made`, and the folder is gone | Someone deleted it by hand. The name and git's entry are cleared, and the card names the work that jj has |
| `deleted` | The copy's start goes, if nothing sits on it any more |
| A state that this version doesn't know | Nothing. That copy stays, and the log says so |
| The record can't be read: it's empty, or half of it is missing | Nothing is deleted. Kiro Crew starts anyway, says so, and keeps the old file under another name. The copies in it stay until a person looks at them |
| Any, and the repository isn't at its place any more | Nothing. The text names the place. When the repository is back there, everything goes on |

- **Why walk a folder that nobody was let into?** A disk can give the number of a deleted folder to the next new one. Someone deletes the half-made copy by hand and puts a folder of their own there, and both the place and the number fit. Without the walk, 21 of 106 tries deleted the person's file. With it, none did. It also helps when the record is older than the work, as after a power cut or from a backup.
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
| Nothing, and someone fetched, there or in the main folder, also 4,000 commits at once | Removed |
| Nothing but `jj new` on a branch that the person had before | Removed |
| An ignored file | Kept, step 6, back at its place, and jj works in it |
| A file over 1 MiB, or a new file while automatic tracking is off | Kept, step 5 |
| Another workspace rewrote the files of its change | Kept, step 4 |
| Someone limited its checkout | Kept, step 7. If the person's own checkout was limited from the start, the copy has the same part and is removed |
| A git submodule: empty, or filled by someone | Removed, or kept at step 6 |
| Someone cloned a git repository into it | Kept, step 6 |
| Two copies swapped their names | Both kept, step 1 |
| Someone deleted the folder by hand | Cleared, the work is named, and the same title works again |
| Someone put a file, a clone or a workspace of their own where a half-made copy was, and the disk gave it the same number | Kept, and the text names what is in it |
| The person moved the repository | Kept. Once it's back, removed |
| The person renamed the workspace | Kept, step 1, and the text has no command |

| Around it | Result |
|---|---|
| The record is missing, empty or half written, has a state that this version doesn't know, or is older than the work | The copy and its newest file stay, and a new copy can be made |
| Three programs with one record make a copy at once | All three made, all three in the record |
| Three agents work beside it, in workspaces of their own | 8 of 8 copies made and removed |
| Your current change is a merge | The copy has the files of both sides, and the work can go on top of both |
| The work is taken over after ten kinds of turns, each with your side as it was and changed since: `jj commit`, `jj squash -u`, `jj absorb`, `jj edit @-`, a rebase, and mixes of them | Right in all 20. When the copy was out of date after it, the text's command helped |
| You run `jj abandon` of the "private:" row, or a rebase of everything after a fetch | jj stops in the copy. After the texts' commands, every file of the agent was there |
| Someone gave the start a bookmark | The start stays |
| The disk doesn't let a removed copy go | The text says so, the next copy is deleted, and this one the time after |

| Something arrives while Kiro Crew removes it | Result |
|---|---|
| An edit or an ignored file after the checks | Removed, but not deleted: a day later the folder stays, and the card names that file |
| A program writes to the old place | It gets "No such file or directory" |
| A program makes the old folder again | That folder is left alone |

**And every stop.** The script also ends Kiro Crew between all steps, and stops the running command before each single change that it makes to the disk. That's 682 stops with `.git` and 517 without, on each version of jj. **After every one, everything came right again, and no work was lost.** At the next start, Kiro Crew took back what was half done, or finished it. In at most 54 of the first and 9 of the second, that took a little help. One stop is in two of the rows:

| What it took | With `.git` | Without |
|---|---|---|
| A person deletes a lock file that git left. The text names it | 31 | None |
| The card names the same work once more | 15 | None |
| The person's own folder is out of date, and they run the commands of the texts | 4 | 4 |
| The copy is out of date, and a person runs the text's `jj workspace update-stale` | 4 | 4 |
| A second try works. How many varies from run to run | 0 or 1 | 0 or 1 |

## Push

- **jj pushes through git,** so your sign-in, SSH keys and the server's own rules work as before.
- **jj runs no git hooks,** so a pre-push hook of your own doesn't run. The skill, the Bot and the channel say so when they publish.
- **Every push names its remote and its bookmark.** Which remote jj takes by itself depends on your settings.
- **The pull request skill shows first what would move,** with `jj git push --dry-run`.
- **`gh` needs names.** Without a git branch it can't tell which pull request is yours. Kiro Crew passes the repository and the bookmark. For stacked pull requests it also passes the base: `heads((trunk()..<bookmark>-) & remote_bookmarks())`, which was right for each of three.
- **No force option is needed.** jj refuses a push when the remote has moved.

## Undo

- **Take back one operation:** find it by its ID, and run `jj op revert <ID>`. What others did since stays.
- **Try it first.** `jj --no-integrate-operation op revert <ID>` does it without telling the repository, and `jj op show` on that trial says what would come out. If that is two versions of a change, a name on two changes, a new conflict or nothing, don't. In 124 cases the trial always said what then really happened, and changed nothing.
- **Never take back an operation that only recorded files.** That takes your newest edits off the disk.
- **Never `jj op restore`.** It puts the whole repository back to one moment. In a test it also dropped work that another workspace had finished after that.
- **Never plain `jj undo`,** because the last operation may be someone else's, and because it can take your newest edits off the disk.
- **A step of a task run is dropped with `jj abandon '<end of the last step>..@'`,** because a step can be more than one change. That isn't an undo. It's one more operation, on changes that the run made itself.

**For people,** the Git tab has two ways, and both only write a message for your agent. You send it or don't. The panel has no button that changes a repository today, and this keeps it so.

**What one turn did to your files.** The list has the heading "Changed while the agent worked", because your own edits from that time are in it too.

1. *Two looks,* one when the turn starts and one when it ends. `<start>` is the operation of the first.
2. *The list* is what `jj diff --from 'at_operation(<start>, @)' --to @ -T 'source.path() ++ "\n" ++ target.path() ++ "\n"'` prints at the operation of the second look, and the new files that this look names. Not `--name-only`: that leaves out the old name of a renamed file, and after the restore the file was gone under both names.
3. *New files that the first look named were there before the turn.* They're never in the list and never in the restore, but in a line of their own below: "`draft.txt` was there before the turn, and jj hadn't recorded it." If its size or time is another one now, "It has changed since." If it's gone, "It's gone now." A new folder counts as a whole, so what the agent adds to a new folder of yours isn't in the list either. jj may not have the old text, so the page doesn't offer to bring it back. Without this rule, the restore took such files off the disk in 6 of 6 cases. With it, in none.
4. *The restore,* for the files that you pick: `jj restore --from 'at_operation(<start>, @)' --into @ <files>`, each file as `root-file:"…"` and a whole new folder as `root:"…"`. With no file picked there's no command, because `jj restore` alone takes everything back, your own edits too.

> Take back what changed in `login.py` and `test_login.py` while you worked, from 14:02 on. Tell me first whether I edited them since. Wait for my yes, then run `jj restore …`. Then tell me the ID of the operation before it. It still has both files as they are now.

That last sentence matters when the agent has moved a new file of yours: the new name looks like the agent's own file.

**One operation in the list:** open the row to see the files it changed, then "Ask the agent to undo".

> Take back jj operation `fa13a6b4` from 14:02, "Finished 'Fix the login'". Try it first with `jj --no-integrate-operation op revert fa13a6b4`. The last ID that it prints is a trial. Look at that with `jj --ignore-working-copy op show <trial ID> --summary --config=templates.commit_summary='format_commit_summary_with_refs(self, separate(" ", local_bookmarks, local_tags))'`. Stop if there is no trial ID, or if you read "New conflicts appeared", "(divergent)", `??` behind a name, or nothing below "args:". Otherwise run `jj --ignore-working-copy diff --summary --from 'at_operation(<trial ID>-, @)' --to 'at_operation(<trial ID>, @)'`. Tell me the files that it lists, because those will change on disk, and whether I edited them since. Wait for my yes, then run `jj op revert fa13a6b4`.

- Those five signs stopped all 50 cases of the 124 that would have gone wrong or done nothing. Of the other 74 they stopped two, where the description of a change had a `??` in it.
- **`??` is a name that points to two changes.** That happens when a bookmark was moved again after the operation. jj then refuses to push it, and a `main` like that stops every new copy in a repository without a remote.
- **Why the look brings a row of its own:** the one in your settings can leave out "(divergent)" and `??`. This one is jj's own, with the names of tags in it too, because otherwise nothing shows that a tag points to two changes. It leaves out git's copies of the names. In a trial they say `??` where nothing is wrong.
- **Why the files have a command of their own:** `jj op show` doesn't name them when the undo takes you to another change, as after `jj edit`. The command named exactly the right ones in all 124.
- A row says what happened, as in "Finished 'Fix the login'", and "while the agent worked" when it was in a turn.
- There's no button on the first operation, on one that joined two, on one that only recorded files and on one that added a workspace. jj refuses the first two.
- On a push it says: "This can't take back what's on the remote."

## What can go wrong

**One list decides which reason wins,** in one place in the code. PR 1a brings it with a short code for each reason, and PR 1b the texts. The first group that applies is the one you read:

1. **Kiro Crew doesn't start jj in this repository.** Always first.
2. **[git leaves something out](#where-git-leaves-something-out)** here.
3. **[git moved last](#did-git-move-last).** That needs only files. So someone who went back to git and removed jj doesn't read "jj is missing" for good.
4. **jj itself:** not found, too old, not usable, or no sandbox.
5. **jj was started,** and gave an error or took too long.

**In group 1 and 2, no text names a jj command,** on screen or for agents. The prompt then says: use git here, and run no jj command, not even `jj status`. Without `.git` it says: ask the person. If you turned jj's view off yourself, it says nothing about jj.

Every reason gets its own text, in all languages, in the pull request that first shows it. A command stands on a line of its own, with a copy button. With `.git`, git's view is shown and the text begins with "This is git's view." Without, there's only the text.

| Reason | Group | First in PR | What the person reads |
|---|---|---|---|
| The repository belongs to another account, or has a link inside `.jj` that jj [didn't leave there](#settings) | 1 | 1b | "Kiro Crew doesn't run jj here, because another account owns this repository." Or: "…because jj didn't make the link `name` in `.jj`." |
| Its git data [is somewhere else](#six-kinds-of-checkout) | 1 | 1b | "This repository keeps its git data in another folder. Kiro Crew doesn't run jj here." |
| Settings inside `.jj`, as a jj before 0.38 kept them | 1 | 1b | "An older jj kept settings for this repository in `.jj/repo/config.toml`. Read that file. If you trust it, the help page says how to get jj's view back." |
| git tracks the `.jj` folder | 1 | 1b | "git tracks the `.jj` folder here, so it may have come with this repository. Kiro Crew doesn't run jj here. Look through that folder before you do." |
| [Too many files in `.jj`](#when-kiro-crew-reads) to check it | 1 | 1b | "Kiro Crew couldn't check `.jj`, because it has too many files." With a link to the help page |
| jj's view is turned off, and there's no `.git` | 1 | 1b | "jj's view is turned off in Settings, and this repository has no `.git`." With a link to the setting |
| Git LFS | 2 | 1b | "This repository uses Git LFS, and jj doesn't support that." |
| Another filter | 2 | 1b | "This repository uses the git filter `name`, and jj doesn't support that." |
| A sparse checkout that git made | 2 | 1b | "git shows only a part of this repository here. jj would take the rest for deleted." |
| Files that git was told to skip | 2 | 1b | "git was told to leave some files alone here, and jj doesn't know that." |
| git moved last | 3 | 1b | "This is git's view, because git was used here last." |
| jj isn't found | 4 | 1b | "Kiro Crew can't find jj 0.47.1 or later on the machine it runs on." Without `.git`: "This is a jj repository. Install jj 0.47.1 or later on the machine Kiro Crew runs on, then refresh." |
| jj is too old | 4 | 1b | "The jj here is 0.45.1. Update it to 0.47.1 or later, then refresh." |
| The jj that was found belongs to another account | 4 | 1b | "Kiro Crew doesn't use the jj at `path`, because another account owns it. Install one for your own account." |
| Anyone can change it | 4 | 1b | "Kiro Crew doesn't use the jj at `path`, because anyone can change that file. Install one for your own account." |
| It's inside the project | 4 | 1b | "Kiro Crew doesn't use the jj at `path`, because it's inside the project. Install one outside of it." |
| No sandbox, as on a default Windows install | 4 | 1b | "Kiro Crew runs jj only in a sandbox, and the machine it runs on has none." With a link to the help page |
| jj reports an error | 5 | 1b | "jj couldn't read this repository. To see why:" `jj log --ignore-working-copy` |
| jj took too long | 5 | 1b | "jj took too long. Refresh to try again." |

**Where jj answers, but something is special:**

| Reason | First in PR | What the person reads |
|---|---|---|
| Without `.git`, before PR 4b or when [a look fails](#if-a-look-fails) | 4a | "This list is from 20 min ago. Newer edits may be missing. To record and show them:" `jj status` |
| With `.git`, a look fails | 4b | "This list is git's, because jj couldn't check your files. Refresh to try again." |
| No description, as right after `jj commit` | 4a | "No description yet" |
| New files | 4b | "jj doesn't track this yet", beside each one |
| A new file over jj's limit | 4b | "Over 1 MiB, so jj leaves it out", with the limit from `snapshot.max-new-file-size` |
| Too much to show | 4b | "The first 500 of 2,310 files. To list them all:" `jj diff --summary` |
| A git submodule, without `.git` | 4b | "jj doesn't follow submodules, so changes in `path` aren't listed." |
| git made a commit that jj hasn't seen | 4c | "git made a commit here. The next jj command takes it in. Until then this list is git's." |
| A conflict in your change | 4c | "`login.py` has a conflict. Edit the file and take out the marks." |
| One side made the file a folder or a link | 4c | "`page.txt` has a conflict without marks, because one side made it a folder. To keep the file:" `jj restore --from 8c8425e2 root:page.txt` "To keep the folder:" `jj restore --from 1f0a93bd root:page.txt` |
| A conflict in a change below it | 4c | "`login.py` still has a conflict in your change 'Fix the login'. Your unfinished files leave this folder until the last command:" `jj new vmrrvmls` "Fix the file. Then run both:" `jj squash -u` `jj edit qpvuntsm` |
| Two newest operations, for more than a minute | 4c | "Two jj commands ran at the same time. To join them:" `jj status` |
| The folder is stale | 4c | "Another folder changed this work, so this one is out of date. When you update it, edits that jj hasn't recorded leave this folder. jj keeps them as a second version of your change. To update it:" `jj workspace update-stale` |
| One version of a change sits on top of another | 4c | "This change has two versions, and one sits on top of the other. Nothing is lost: jj kept both. To join them:" `jj squash -u --from "change_id(qpvuntsm) & (change_id(qpvuntsm)+)::" --into "roots(change_id(qpvuntsm) & ::(change_id(qpvuntsm)-))"` |
| Two versions of your current change, side by side | 4c | "This change has two versions. Nothing is lost: jj kept both. This folder shows one, and your newest edits may be in the other. To join them:" `jj converge --no-interactive -r "change_id(qpvuntsm)"` "If that ends with an error, run this:" `jj squash -u --from "change_id(qpvuntsm) ~ ::@" --into "change_id(qpvuntsm) & ::@"` "Then look through the change. A line that one side had taken out can be back." |
| The same, with two descriptions | 4c | The same, and in front of the two commands: `jj describe -r "change_id(qpvuntsm)" -m "Fix the login"` It has the description from your side |
| Three or more | 4c | "This change has 3 versions. Nothing is lost: jj kept all of them. …", and the same commands |
| Two versions of a change below it | 4c | "Your change 'Fix the login' has two versions. Nothing is lost: jj kept both. To join them:", and the same commands with its ID. The lowest one comes first, the next one after a refresh |
| The other version is on `main` | 4c | "`main` has your change 'Fix the login' too, in another version. Nothing is lost. To go on with yours as a change of its own:" `jj metaedit --update-change-id -r "change_id(vmrrvmls) & mutable()"` |
| That, and you have two versions yourself | 4c | "`main` has your change 'Fix the login' too, and you have two other versions of it. Nothing is lost. To join yours:" and the same commands, with `change_id(vmrrvmls) & mutable()` in place of `change_id(vmrrvmls)`. The row above comes after a refresh |
| A merge whose parents conflict in a file, in its diff | 8 | "Both parents changed these lines. The left side shows both." |
| No remote, in "since trunk" | 6 | "This repository has no remote, so there's no main branch to compare with." |

**Which of these texts comes first?** Three questions, in this order: is a version on `main`? Does one version sit on top of another? If neither, they're side by side.

**Where one version sits on top of another, no text names `jj converge`.** It drops what both have in common, and reports success. That state comes from everyday commands: a change was pushed, changed on two computers, and one of them then runs `jj git fetch` and `jj rebase -b @ -o topic@origin`.

- **How Kiro Crew finds it:** `change_id(<ID>) & (change_id(<ID>)+)::` lists the upper ones. Where the versions are side by side, it lists nothing.
- **What was tried:** [20 runs](checks/README.md) on each version of jj, with two or three versions, also with somebody else's change in between. After `jj converge`, the file that the change had added was gone in all 20, and no change had it any more that can still be edited. After the squash, nothing was missing in any of them.
- **With a third version beside those two,** the text for versions side by side follows after a refresh.

**Why two commands for two versions side by side?** Each one alone falls short. In [96 runs](checks/README.md) of eight cases, `jj converge` joined the versions in 84 with 0.48.0, but only in 36 with 0.47.1, which [can't choose between two times](https://github.com/jj-vcs/jj/blob/7a99cd56a23b4eb4a1254e843ca49e687505a12d/CHANGELOG.md?plain=1#L121-L123) of the same author. Where it stops, it changes nothing. The squash joined them in all 96, but in 36 it left conflict marks in a file that only one side had edited. `jj converge`, and the squash if it stops, was right in all 96, with both versions of jj. Later runs found one thing that the squash gets wrong:

- **A line that one side had taken out again can be back,** with no marks. It was in every such run where `jj converge` had stopped: with two descriptions, and when each side had moved to another newer `main`. `jj converge` itself never brought one back. So the text says to look.
- **With two descriptions, `jj converge` always stops.** The `jj describe` in front gives both versions the same one. After that `jj converge` was right in all 24 runs on each version of jj, unless each side had moved to another `main`.

- **No number in them,** such as `qpvuntsm/1`, because the next save changes those.
- **`::@`, and not `@`,** also for your current change. After a `jj commit` in between, `--into @` would put the finished change into the new one. For a change below yours it did that in 16 of 16 runs.
- **`-u` keeps the description from your side.** The help page says so. Running both commands does no harm: after `jj converge` has joined them, the second one stops with "Nothing changed".
- **Is the other version on `main`?** `change_id(<ID>) & immutable()` finds it. None of the commands can join those two, because `main` can't be rewritten. With the new ID, both stay. After a rebase onto `main`, the command has nothing left to do and says so. If you have two versions yourself, joining them comes first. Otherwise the last command gives each of them an ID of its own, and they stay two changes for good. In that order, one was left and nothing was missing in all 8 runs on each version of jj.

**Which change gets the repair of a conflict?** For each file the lowest one that has the conflict, because jj then takes it out of the ones above too. It's the first line that names the file in `jj log --no-graph --reversed -r 'conflicts() & (trunk()..@)' -T 'change_id.short(8) ++ " " ++ json(self.conflicted_files().map(|f| f.path())) ++ "\n"'`. `roots(conflicts() & (trunk()..@))` isn't enough: with two files from two changes it named the wrong one in 8 of 8 runs.

- **Why three commands, and not `jj squash -u --into vmrrvmls login.py` alone?** The change above can have a conflict in another line of the same file. The second round of that one command then puts it into the lowest change as a whole. It was gone with its description in all 12 runs on each version of jj, and both commands had said that all is well. With the three commands, both changes, both descriptions and the unfinished file were there in all 12. jj itself names the first two when it reports a conflict.
- **One round for each change.** The next one comes after a refresh. If you had already repaired the file further up, that change can show a conflict too, because its repair now meets the new one. It's the last round.
- **`-u` again,** because your settings can give each new change a text (`templates.new_description`). Then plain `jj squash` opens an editor.
- **If your change is empty and has no description,** as right after `jj commit`, jj drops it when you leave it, and `jj edit` doesn't find it any more. Then the last command makes a new one where it was: `jj new pzzssuon`, with the change below it.
- **If you're on a merge, and both its sides have the conflict,** there are two lowest ones. The text begins with "`login.py` has a conflict on both sides of your merge. Start with 'Fix the login'." The other side comes after a refresh. If your merge is empty and has no description, the last command makes it again, from both parents of your merge: `jj new vmrrvmls pzzssuon`. In a test, no conflict was left after both rounds, and an unfinished file was still there.
- **If one side made the file a folder or a link,** jj puts no marks into it. It has a line for each side, with the side's commit ID. The two commands take one side each, and were right in all 16 runs on each version of jj. If the conflict is further down, they come after `jj new`, in place of "Fix the file".

**When a separate copy is asked for or removed:**

| Reason | First in PR | What the person reads |
|---|---|---|
| There's no `.git`, and copies are still made with git | 3 | "No copy was made, because Kiro Crew makes copies with git, and this repository has no `.git`." It names no command. `jj git colocation enable` would give the repository a `.git`, but if a second workspace has one already, git [stops working there](pr-plan.md#pr-3-recognise-a-jj-repository-everywhere) |
| git makes the copy: always before 13c, and then only where [jj doesn't answer](#writing) | 3 | "This copy is made with git, so jj doesn't work in it." |
| jj doesn't answer, without `.git` | 13c | "No copy was made, because jj can't run here. You can add the follow-up to this session instead." |
| Nothing to start from | 13c | "Nothing is finished here yet, so there's nothing to copy. Run this first:" `jj commit -m "what you did"` |
| Your local `main` has two versions, and there's no remote | 13c | "Your `main` bookmark has two versions: `abcd` First, `efgh` Second. To keep one:" `jj bookmark set main -r abcd` |
| jj doesn't know your name and email | 13c | "jj doesn't know your name yet, so no copy was made. Run both, with your own:" `jj config set --user user.name "Your Name"` `jj config set --user user.email "you@example.com"` |
| Your own folder is stale | 13c | "No copy was made, because this folder is out of date. When you update it, edits that jj hasn't recorded leave this folder. jj keeps them as a second version of your change. To update it:" `jj workspace update-stale` |
| Something is at that place | 13c | "No copy was made, because there's something at `path` already. Move it away, then try again." |
| Nothing is there, but git still has an entry for it | 13c | "No copy was made, because git still has an entry for `path`, and that folder is gone. To remove the entry:" `git worktree remove <path>` |
| git left a lock file | 13c, 21b | "git left the file `.git/packed-refs.lock` behind. If no git command is running, delete it and try again." |
| Which start | 13c | "This copy starts from your last finished change, because there's no main branch on a remote." |
| The start has a conflict | 13c | "This copy starts with a conflict in `login.py`. Fix that file first." |
| A half-made copy with something else in it | 13b | "The folder `path` stays, because `notes.txt` in it isn't from Kiro Crew. Move what's yours somewhere else, and Kiro Crew clears the rest." |
| Kiro Crew's list of copies can't be read | 13b | "Kiro Crew can't read its list of separate copies, so the ones from before stay. To see them:" `jj workspace list` |
| The folder of a copy is gone | 13c | "The folder `path` is gone. What was made in it is still in your repository:" and the list of changes. PR 13c brings that list, and 14a the commands of the row below |
| What was made in it | 14a | "2 changes were made in this copy: `vmrrvmls` Fix the login, `pzzssuon` Add a test. They stay in your repository when this folder goes. To put them on top of your finished work:" `jj rebase -s vmrrvmls -o default@-` "Then, to give them a branch name:" `jj bookmark create fix-login -r pzzssuon` |

- **The first command of that card** is there only if the copy has a start of its own and the work still sits on it. Work that started from `trunk()` stays there. If the command moved it, a push would also publish your own finished changes. The oldest change comes first in the list, because the command names that one. If several lines of work sit on the start, it has a `-s` for each. `default` is an example: the card has the name of your own workspace.
- **Between the two commands** there's a third one if [the start would still be below the work](#making-a-workspace) after the first: "`wqnwkozp` is only the start of this copy. It's still below the work, and a push would publish it. To take it out:" `jj abandon wqnwkozp`
- **After it, the work isn't in your folder yet.** The help page says how you get it: `jj new <the last change>`. Your unfinished files leave the folder then, and stay in the change that you were in. `jj edit` with the ID of that change brings them back.

**When a folder stays** (PR 14b), by the step of [the removal](#removing-a-workspace):

| Step | What the person reads |
|---|---|
| 1, another folder is there | "This folder stays, because it isn't the one that Kiro Crew made. Look into it before you delete it." |
| 1 and 9, it has another name | "This folder stays, because jj calls it `other-3f2a1c` now. Kiro Crew made it as `task-0b5d9a`. Look into it before you delete it." |
| 1, jj has no name for it | "This folder stays, because jj doesn't use it any more. Move what you need, then delete the folder." |
| 2 | "This folder stays for now, because the chat 'Fix the login' still works in it." |
| 3 | "This folder stays for now, because another program has a file in it open. Close that program, and Kiro Crew tries again." |
| 4, out of date | "This folder stays for now. Its changes were moved, so it's out of date. When you update it, edits that jj hasn't recorded leave this folder. jj keeps them as a second version of the change. To update it:" `jj -R <its path> workspace update-stale` |
| 4 or 10, an error, and 5 when the start can't be put back | "This folder stays, because jj reported an error in it. To see its state:" `jj -R <its path> status` |
| 5 | "This folder stays, because jj hasn't recorded `large.bin` and `notes.log`. Move `large.bin` out of it or delete it, and move what else you need. Then run this, which deletes the rest:" `jj workspace remove <name>` |
| 6 | "This folder stays, because jj hasn't recorded `notes.log` and `node_modules/`. Move what you need out of it. Then run this, which deletes the rest:" `jj workspace remove <name>` |
| 7 | "This folder stays, because only a part of the repository is checked out in it now. Look through it. Then run this, which deletes it:" `jj workspace remove <name>` |
| 8, not seen yet | "This folder stays until you've seen what was made in it:" and the list |
| 8, can't tell | "This folder stays, because jj's list of operations was cut, so Kiro Crew can't tell what was made in it. Look through it. Then run this, which deletes it:" `jj workspace remove <name>` |
| 10, once jj has forgotten the name | "This folder is only half removed. Kiro Crew goes on with it the next time." |
| A day later, a file came too late | "The removed copy at `path` stays, because `notes.log` changed after the checks. jj doesn't use it any more. Move what you need, then delete the folder." |
| A day later, the disk says no | "The removed copy at `path` couldn't be deleted: `Permission denied`. Kiro Crew tries again the next time." |
| Its repository was moved | "This folder stays, because its repository isn't at `path` any more. If you moved it, move it back, and Kiro Crew goes on. Otherwise take what you need, then delete the folder." |

- **`<name>` is the name that jj has for the folder when the text is shown.** Someone may have [renamed it](#removing-a-workspace).
- **The text for step 5 names ignored files too.** So Kiro Crew walks the folder for it, as in step 6. `jj workspace remove` stops while a file over jj's limit is in there. Once that one is gone, it deletes the ignored ones without a word.
- **The path in step 4 matters.** In your own folder, `jj workspace update-stale` says that nothing is stale.
- **An out of date copy is normal after the card's first command,** if you changed your own work since the copy was made: jj then moves the changes in the copy too.

**When an update stops,** there are three more texts: one for a change that conflicts, one for a staged version of a file that only git has, and one for an update that fails half way. They're [in the plan](pr-plan.md#pr-21-kirocrew-update).

**For every text:**

- None of the rows with git's view counts as jj support.
- "No files changed" appears only after a look, with its time. "Clean" never appears.
- **For everyone:** a new reason is announced by screen readers without moving the focus. Every mark has a name, as in "jj change qpvuntsm, bookmark fix-login, has a conflict". No mark is only a colour. Each command has "Ask the agent" beside it, because someone on a phone has no terminal.
- **For every command, from PR 3 on:** Tab reaches its copy button, and the button's name contains the command, because two buttons called "Copy command" sound the same. What it copies is the command with its quotes. In a window of 320 px nothing scrolls sideways.

## Oldest supported jj

**0.47.1.** It came out on 4 November 2026. CI runs it and one newer release, both pinned with a checksum. A job on a schedule tries jj's newest release, and opens an issue when something breaks. So a new jj can't turn someone else's pull request red. The step that runs that release gets no token and no secret. A second job opens the issue.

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

**How much changes each month?** The last six releases have 29 entries under "Breaking changes", and nine new settings. Someone has to read the issue when that job opens one. Who that is [has to be decided](pr-plan.md#pr-2-test-with-two-jj-versions) before PR 4a goes up.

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
- **Every kind of checkout** is tested: the six above, one inside a git repository that keeps its files, one inside a git repository that doesn't, and a plain git one as a control.
- **States:** empty, conflict here and below, two changes with a conflict in the same file, a file that one side made a folder or a link, two versions of one change side by side and one on top of the other, each also with one on `main`, two descriptions, merge, first commit, stale, git moved last, a git commit that jj hasn't seen, two newest operations, no remote, another name for `trunk()`, a file that's too large, an ignored file, one that only your global ignore file names, a limited checkout, a submodule, old settings that the person's own jj has moved, a repository copied with `cp -r`, a `.git` that jj doesn't use, a filter, git's sparse checkout, files that git was told to skip. And for the [rule](#did-git-move-last) too: a linked git worktree, a submodule, a repository where git keeps no log, one with git's newer way to store branches (reftable), and three damaged `.jj` folders.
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

- **More than small repositories in the strict sandbox,** where Kiro Crew runs its own jj. On 26 December a look, a commit and a second workspace worked there, on one Linux computer, with both versions of jj, with and without a `.git`. The workspace was made, used and removed with plain jj commands. The slowest start took 0.66 seconds.
  - *Not tried there:* a large repository, a jj in your home folder, the setting that keeps a look from copying new files, and the longer way in which this design [makes](#making-a-workspace) and [removes](#removing-a-workspace) a copy.
  - *If a look fails,* the page [shows less](#if-a-look-fails). *If a write fails,* everything that writes needs another way to run jj: stage 3, and PR 19b, 20 and 21b.
  - *Agents' own jj commands* worked in the default sandbox on Linux.
- **macOS and Windows.** On Windows a folder that's in use can't be renamed, so a copy would stay there.
- **Network disks and a full disk.** Clocks can differ, and [who moved last](#did-git-move-last) compares times.
- **Very large repositories.** The largest one here had 34,522 files and 29,931 commits.
- **Every value of every setting.** Each of jj's settings [has a decision](#settings). The ones that change what is recorded were run, with one or two values each.
- **How often two jj commands collide.** On 25 December, one repository with 18 workspaces had about 240 operations, and jj joined two newest operations twice. That's one day in one repository.
- **The pages with a screen reader,** and whether people understand the texts.
