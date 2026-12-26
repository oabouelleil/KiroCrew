# jj repositories

[jj](https://jj-vcs.dev) keeps its repository in `.jj` at the top of a checkout. Where git works too, `.git` is beside it; a jj repository can also have none. `src/kiro_crew/jj_repository.py` reads jj's and git's own files. It starts neither program, and it follows no link and no pointer to a network share, because a clone can bring a `.jj` along.

## Is this folder in a repository, and where is its top?

Five lookups ask this. Each keeps its own search for `.git` and its own answer for every folder without a jj repository.

`.jj/repo` is what counts: a file in a second workspace, a folder with a `store` in the main one. An empty or damaged `.jj` is ignored. A folder that holds both `.jj` and `.git` keeps git's answer. When the nearest repository is a jj one without a `.git`, git is not asked, because it would answer for a repository further up:

| Lookup | Its answer there |
|---|---|
| `dashboard/git_repo_touches.py::find_git_root`: the project's branch label, the Git tab's list | no repository |
| `crewmate_worktree.py::repo_root`: a Bot's, its workers' and an isolated run's worktree | no repository |
| `dashboard/handlers/worktree.py::_git_toplevel`: `POST /api/worktree/create` | 400 `not_a_git_repository` |
| `git_coord.py::_is_git_repo`: a task run | no, so the task runs in place |
| `project_scan.py`: the project list | an entry with the signal `jj`, tier `auto` |

`_probe_git_dir` of the Git tab's routes answers "not a git repository" there too. A `GIT_DIR` in the environment names git's repository whatever the folder is, so then git is asked as before.

## Who moved the checkout last?

Where `.jj` and `.git` share a folder, the person may work with either. `jj_moved_last` decides from files alone, and the first row that fits wins. Anything else is git, an unreadable file included.

| What the files say | Who |
|---|---|
| A git merge, rebase, cherry-pick, revert, bisect or `git am` is unfinished: this checkout's own git folder has a `MERGE_HEAD`, `CHERRY_PICK_HEAD`, `REVERT_HEAD`, `BISECT_LOG`, `rebase-merge` or `rebase-apply`. `jj new` would delete what is left to do | git |
| jj does not use this `.git` (`git_target` names another one; a `.git` file is followed on both sides), and git has no commit yet | jj |
| jj does not use this `.git`, and git's last move is newer than jj's newest operation, or jj has recorded nothing since `.jj` was made, copied or cloned (the time of `op_heads/type`) | git |
| jj does not use this `.git`, otherwise | jj |
| `HEAD` is on a branch | git |
| There is no log (`jj git colocation enable` leaves it off), and `HEAD` is not newer than jj's newest operation | jj |
| Nobody switched (`checkout:`) since the last line jj wrote (`export from jj`) | jj |

A `sequencer` alone is no unfinished command: `git reset --hard` during a cherry-pick of several commits leaves it behind, and jj does not delete it.

git's last move is the newest of the log's last line, the file `HEAD` and the file of its branch. `packed-refs` counts only without a log, because `git gc` writes it too.

A plain `git commit` on no branch leaves the last row at jj, which takes the commit in on its next command. `git switch --detach` right after jj still looks like jj, because git then writes no line.

## Separate copies are made with git

A git worktree has no `.jj`, so jj does not work in one, and a repository without a `.git` gets none. `git_beside_jj` says where the `.git` is, and which command gives the folder one:

| Where | Command |
|---|---|
| `here`, only while `jj_moved_last` | |
| `main_folder`: this is a second workspace, and only the main folder has one | `jj git colocation enable` |
| `none`, in the main folder | `jj git colocation enable` |
| `none`, in a second workspace: the main folder must be first, or the workspace's `.git` breaks when it follows | `jj -R <main folder> git colocation enable` |
| `none`, with git's data in another repository (`jj git init --git-repo`), where jj refuses the command | |

- `GET /api/project/git` returns it as `jj: {git, command?}`, and the follow-up card says it in its footer.
- An isolated run (`spawn_run`, `isolate: "worktree"`) that gets no worktree fails with the reason and the command. One that gets a worktree is told that jj does not work in it.

Tests: `test/test_jj_repository.py`.
