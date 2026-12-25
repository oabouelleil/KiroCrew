# Checks behind the design

[Back to the technical design](../technical-design.md)

Seven small scripts that show what jj does in the cases the design depends on. They use throwaway repositories, need only Python, git and jj, and start no part of Kiro Crew.

| Script | What it answers | Results |
|---|---|---|
| [`looking_without_recording.py`](looking_without_recording.py) | Can jj show your newest edits without recording them? What stays behind? What happens after a `git commit`? | [0.47.1](looking-0.47.1.txt) · [0.48.0](looking-0.48.0.txt) |
| [`who_moved_last.py`](who_moved_last.py) | In a folder with both `.jj` and `.git`, [which tool moved last](../technical-design.md#did-git-move-last)? It compares three rules in 39 ordinary states, and in 14 that were picked to fool them | [0.47.1](last-0.47.1.txt) · [0.48.0](last-0.48.0.txt) |
| [`starting_a_copy.py`](starting_a_copy.py) | [Where does a separate copy start](../technical-design.md#making-a-workspace), for new work and for a sub-agent, with and without a remote? What if there is no commit yet, or a conflict? | [0.47.1](start-0.47.1.txt) · [0.48.0](start-0.48.0.txt) |
| [`trees_and_merges.py`](trees_and_merges.py) | Does a look give the [build stamp](../technical-design.md#what-each-screen-reads) of the files on disk? What is a file compared with in a merge? | [0.47.1](trees-0.47.1.txt) · [0.48.0](trees-0.48.0.txt) |
| [`how_long_a_look_takes.py`](how_long_a_look_takes.py) | How long does a look take with thousands of files? What if it's stopped and tried again? | [0.47.1](time-0.47.1.txt) · [0.48.0](time-0.48.0.txt) |
| [`repositories.py`](repositories.py) | When does the name of jj's newest operation change? Which bookmark is near after a fetch? When does a copy break? What does `jj workspace remove` delete? | [0.47.1](results-0.47.1.txt) · [0.48.0](results-0.48.0.txt) |
| [`removing_a_workspace.py`](removing_a_workspace.py) | What do steps 3 to 9 of [Removing a workspace](../technical-design.md#removing-a-workspace) keep, and what can still be lost? What counts as made in the workspace? When can the folder be used again? | In the same two files |

All of them ran on 25 December 2026 on Linux, with git 2.47.3, and the last one again on 26 December. The two jj versions gave the same answers, with one difference. After another workspace rewrites the parent change, 0.48.0 also moves git's `HEAD` with the next jj command, and 0.47.1 doesn't.

**To run one,** give it a jj program. The last two also want a folder that doesn't exist yet, and everything goes in there. Delete it afterwards. The others make their own folder and remove it.

```bash
python3 looking_without_recording.py /path/to/jj
python3 removing_a_workspace.py /path/to/jj /tmp/jj-check
```

Your own settings and repositories aren't touched.

**How to read the results**

- "a read" shows only what jj has recorded. "a look" also sees the files on disk.
- "changed: jj's own refs in the git store (5 -> 6), files in jj's own store (9 -> 11)" is what a look leaves behind. History, branches and files stayed the same.
- "in git log --all: 21 -> 31" are ten looks after ten edits, one commit each. `git log` and an ordinary push don't have them.
- "newest operations: 1" after a look means that it joined two newest operations, as any jj command does. That's why Kiro Crew counts them first.
- "last | parent | file times | last line": which tool did move last, and what each of the three rules says. The design uses the third. "Answered from files alone" can differ by one between two runs, because it depends on the second in which a command ran.
- "stale" under "a look" means that jj refused, because git had changed the files. An ordinary jj command then works.
- "other parent" there means that jj looked without a complaint, but the parent it names isn't git's `HEAD`. That's right: another workspace had only reworded it.
- "a copy from trunk(): exit 0, no files" is what goes wrong without a remote. "that is the empty first commit" is the same for a sub-agent, when nothing is finished yet. The design makes no copy then.
- "kept at step 5" means that the check said no, and the folder stayed.
- "kept at step 7: nobody was told about `xkyy`" is a copy with finished work in it, whose ID the person hasn't got yet.
- "kept at step 7: jj's list of operations can't tell" means that someone cut the list. The operation that was the newest before the workspace was made is gone from it.
- "a missing but already registered worktree" is why a folder can't be used twice, also under a new name. After `git worktree remove` for that folder it works.
- "work is in `xkyy`" is the change that holds the file. It was found again after the folder was gone.
- "that file is lost: True" is the one gap: an ignored file that arrives between the last check and the removal.

`repositories.py` is from the first version of this design. It asks "did git move last?" with the older rule, called "parent" in the newer script.

**Tested on both versions, but without a script here**

- [Which settings](../technical-design.md#settings) jj needs to give the right answer, what each of them changes, the link to your git settings, and how long reading them takes.
- [Settings from a jj before 0.38](../technical-design.md#settings), after the person's own jj has moved them: a read, a look, `trunk()`, and removing such a workspace.
- [A repository copied with `cp -r`](../technical-design.md#settings), with one settings folder for all checkouts and with one for each.
- [What a git user's next commit takes along](../technical-design.md#writing) after a look, after `git worktree add` and after `jj workspace add`.
- [What 200 looks leave behind](../technical-design.md#when-kiro-crew-reads), and what `jj util gc` takes away.
- [git's list of files in a merge](../technical-design.md#if-a-look-fails), beside jj's.
- [Undo](../technical-design.md#undo): what `jj op revert`, `jj op restore` and `jj undo` take back.
- [The update](../technical-design.md#finding-and-starting-jj): git fetches, then `jj git import` and `jj new`.
- `jj workspace update-stale`, which [took a late edit off the disk](../technical-design.md#removing-a-workspace).
- [Step 7 of a removal](../technical-design.md#removing-a-workspace) in more cases: a workspace with 500 operations, nine other names, two more cases in which it names a change of yours, and a `git commit` that jj never saw.
- [The time of the file `HEAD`](../technical-design.md#did-git-move-last), asked last, in all 53 states of `who_moved_last.py`.

**What the scripts don't show:** steps 1 and 2 of the removal, a Kiro Crew that stops half way, jj inside the sandbox, macOS, Windows, a real remote server, network disks and repositories with more than about 25,000 files.
