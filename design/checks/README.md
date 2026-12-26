# Checks behind the design

[Back to the technical design](../technical-design.md)

Small scripts that show what jj does in the cases the design depends on. They use throwaway repositories, need only Python, git and jj, and start no part of Kiro Crew. They ran on 25 and 26 December 2026 on Linux, with git 2.47.3.

**Reading a repository**

| Script | What it answers | Results |
|---|---|---|
| [`looking_without_recording.py`](looking_without_recording.py) | Can jj show your newest edits [without recording them](../technical-design.md#when-kiro-crew-reads)? What stays behind? What happens after a `git commit`? | [0.47.1](looking-0.47.1.txt) · [0.48.0](looking-0.48.0.txt) |
| [`how_long_a_look_takes.py`](how_long_a_look_takes.py) | How long does a look take with thousands of files? What if it's stopped and tried again? | [0.47.1](time-0.47.1.txt) · [0.48.0](time-0.48.0.txt) |
| [`big_clone.py`](big_clone.py) | The same in a clone with 34,522 files. How long does making and removing a copy take there, and do looks still work meanwhile? | [0.47.1](big-clone-0.47.1.txt) · [0.48.0](big-clone-0.48.0.txt) |
| [`at_the_limit.py`](at_the_limit.py) | How many files do 100 looks leave, and what takes them away? | [0.47.1](limit-0.47.1.txt) · [0.48.0](limit-0.48.0.txt) |
| [`who_moved_last.py`](who_moved_last.py) | In a folder with both `.jj` and `.git`, [which tool moved last](../technical-design.md#did-git-move-last)? The design's rule and the one before it, in 106 states | [0.47.1](last-0.47.1.txt) · [0.48.0](last-0.48.0.txt) |
| [`trees_and_merges.py`](trees_and_merges.py) | Does a look give the [build stamp](../technical-design.md#what-each-screen-reads) of the files on disk? What is a file compared with in a merge? | [0.47.1](trees-0.47.1.txt) · [0.48.0](trees-0.48.0.txt) |
| [`repositories.py`](repositories.py) | When does the name of jj's newest operation change? Which bookmark is near after a fetch? What does `jj workspace remove` delete? | [0.47.1](results-0.47.1.txt) · [0.48.0](results-0.48.0.txt) |

**Separate copies, and undo**

| Script | What it answers | Results |
|---|---|---|
| [`starting_a_copy.py`](starting_a_copy.py) | [Where does a copy start](../technical-design.md#making-a-workspace), with and without a remote? What if there is no commit yet, or a conflict? | [0.47.1](start-0.47.1.txt) · [0.48.0](start-0.48.0.txt) |
| [`start_of_its_own.py`](start_of_its_own.py) | You type a jj command in your folder. What happens in a copy that starts from your change, and in one with a start of its own? | [0.47.1](own-start-0.47.1.txt) · [0.48.0](own-start-0.48.0.txt) |
| [`copy_sides.py`](copy_sides.py) | The agent types a jj command in its copy. What happens to your changes? Can you take its work over? | [0.47.1](sides-0.47.1.txt) · [0.48.0](sides-0.48.0.txt) |
| [`making_and_removing_a_copy.py`](making_and_removing_a_copy.py) | Do the steps of [making](../technical-design.md#making-a-workspace) and [removing](../technical-design.md#removing-a-workspace) a workspace keep all work, in ordinary cases? | [0.47.1](copies-0.47.1.txt) · [0.48.0](copies-0.48.0.txt) |
| The same, with [`stop_at.c`](stop_at.c) | And when Kiro Crew and its command [stop](../technical-design.md#after-a-stop), at any moment? | [0.47.1](stops-0.47.1.txt) · [0.48.0](stops-0.48.0.txt) |
| [`two_versions.py`](two_versions.py) | One change has two versions. [Which command joins them](../technical-design.md#what-can-go-wrong) and keeps the newest files? | [0.47.1](two-versions-0.47.1.txt) · [0.48.0](two-versions-0.48.0.txt) |
| [`undo.py`](undo.py) | Can a trial tell [what an undo will do](../technical-design.md#undo)? Can the files of one turn be taken back alone? | [0.47.1](undo-0.47.1.txt) · [0.48.0](undo-0.48.0.txt) |

`base.py` is shared by several of them.

## Where the two versions of jj differ

- **`jj converge` stops more often on 0.47.1.** It can't choose between two times of the same author, and changes nothing then. Each case ran twice: as fast as possible, where most commands fall into the same second, and with a second between them. That's why the design names a second command.
- **After another workspace rewrites the parent change,** 0.48.0 also moves git's `HEAD` with the next jj command. 0.47.1 doesn't.
- **A few of the stops** end in another way, for example with "a second try works". All of them came right on both.

One answer depends on the clock and not on the version: the older rule gets 82 or 83 of the 106 states right, depending on whether two commands fall into the same second.

## Running one

```bash
python3 looking_without_recording.py /path/to/jj
python3 undo.py /path/to/jj /tmp/jj-check
```

- **These need only a jj program:** `looking_without_recording.py`, `how_long_a_look_takes.py`, `starting_a_copy.py` and `trees_and_merges.py`. They make a folder of their own and remove it.
- **The others also want a folder that doesn't exist yet.** Everything goes in there. Delete it afterwards.
- **`big_clone.py` also wants a clone of Kiro Crew's repository** that has the commit `4e24a09f69f6`. It takes several minutes.
- **The stops need Linux on x86-64** and take a few minutes: `cc -O2 -o stop_at stop_at.c`, and then the path of `stop_at` as a third value for `making_and_removing_a_copy.py`.

Your own settings and repositories aren't touched.

## Reading the results

**Looks**

- "a read" shows only what jj has recorded. "a look" also sees the files on disk. "not tracked yet" are new files that jj doesn't have.
- "changed: jj's own refs in the git store (5 -> 6), files in jj's own store (9 -> 11)" is what a look leaves behind. History, branches and files stayed the same.
- "in git log --all: 24 -> 34" are ten looks after ten edits, one commit each. `git log` and an ordinary push don't have them.
- "newest operations: 1" after a look means that it joined two newest operations, as any jj command does. That's why Kiro Crew counts them first.
- In the big clone, "with new files stored" is a look that copies new files too. The design uses the other one, "without".

**Who moved last**

- "by 1" to "by 7" is the question of [the rule](../technical-design.md#did-git-move-last) that answered.
- "(wrong)" marks a wrong answer. All six of the new rule say "git", where Kiro Crew writes nothing.
- "stale" under "a look" means that jj refused, because git had changed the files. An ordinary jj command then works.
- "other parent" there means that jj looked without a complaint, but the parent it names isn't git's `HEAD`. That's right: another workspace had only reworded it.

**Copies**

- "a copy from trunk(): exit 0, no files" is what goes wrong without a remote. "that is the empty first commit" is the same for a sub-agent, when nothing is finished yet. The design makes no copy then.
- "shared" is a copy that starts from your change. "own" is one with a start of its own, which the design uses. "lock" is a jj setting that was tried and isn't used.
- "kept at step 5" means that this check said no, and the folder stayed. "kept at step 8: nobody was told about `xkyy`" is a copy with finished work in it, whose ID the person hasn't got yet.
- "right: a person deletes `.git/packed-refs.lock`" is a stop after which git's own lock file was left. No work was lost, and git's message names the file.
- "right: a second try works" is a stop after which the first new try was refused.

**Two versions, and undo**

- "the agent's files that aren't on disk as before": after the command, the disk has an older text of these files, or none.
- "the trial: no: divergent" means that the undo would leave two versions of a change. "for real" is what then happened without the trial's advice.

`repositories.py` is from the first version of this design. It asks "did git move last?" with an older rule, and it calls a copy from `@-` right for a sub-agent.

## Tested on both versions, but without a script here

- **Settings:** [which ones](../technical-design.md#settings) jj needs to give the right answer, what each of them changes, the link to your git settings, how they're passed in, and how long reading them takes. An alias of yours with the name of a built-in function.
- **Old settings:** [those from a jj before 0.38](../technical-design.md#settings), after the person's own jj has moved them.
- **A repository copied with `cp -r`,** with one settings folder for all checkouts and with one for each.
- **What a git user's [next commit](../technical-design.md#writing) takes along** after a look, after `git worktree add` and after `jj workspace add`.
- **Names that jj reads as an expression,** such as a bookmark called `a|b`.
- **[What git leaves out](../technical-design.md#where-git-leaves-something-out):** a filter, a sparse checkout and files that git was told to skip make files look changed or deleted.
- **git's submodules,** and a new copy of a checkout that `jj sparse` limits.
- **[git's list of files in a merge](../technical-design.md#if-a-look-fails),** beside jj's.
- **A conflict in the change below,** and what git's list shows then.
- **[The update](../technical-design.md#finding-and-starting-jj):** git fetches, jj takes the commit over, and tries first whether your own changes fit on it.

## What the scripts don't show

- **Step 2 of a removal:** whether a chat or another program still uses the folder.
- **jj inside Kiro Crew's sandbox.**
- **macOS and Windows,** a real remote server, network disks and a full disk.
- **Repositories with more than 34,522 files.**
