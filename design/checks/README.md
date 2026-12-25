# Checks behind the design

[Back to the technical design](../technical-design.md)

Three small scripts that show what jj does in the cases the design depends on. They use throwaway repositories, need only Python, git and jj, and start no part of Kiro Crew.

| Script | What it answers | Results |
|---|---|---|
| [`looking_without_recording.py`](looking_without_recording.py) | Can jj show your newest edits without recording them? What stays behind, and how long does it take? | [0.47.1](looking-0.47.1.txt) · [0.48.0](looking-0.48.0.txt) |
| [`repositories.py`](repositories.py) | Did git move last? When does the name of jj's newest operation change? Which bookmark is near after a fetch? Where should a separate copy start? What does `jj workspace remove` delete? | [0.47.1](results-0.47.1.txt) · [0.48.0](results-0.48.0.txt) |
| [`removing_a_workspace.py`](removing_a_workspace.py) | What do steps 3 to 9 of [Removing a workspace](../technical-design.md#removing-a-workspace) keep, and what can still be lost? | In the same two files |

All of them ran on 25 December 2026 on Linux, with git 2.47.3. The two jj versions gave the same answers, with one difference. After another workspace rewrites the parent change, 0.48.0 also moves git's `HEAD` with the next jj command, and 0.47.1 doesn't.

**To run one,** give it a jj program. The last two also want a folder that doesn't exist yet, and everything goes in there. Delete it afterwards. The first one makes its own folder and removes it.

```bash
python3 looking_without_recording.py /path/to/jj
python3 removing_a_workspace.py /path/to/jj /tmp/jj-check
```

Your own settings and repositories aren't touched.

**How to read the results**

- "a read" shows only what jj has recorded. "a look" also sees the files on disk.
- "changed: jj's own refs in the git store (5 -> 6), files in jj's own store (9 -> 11)" is what a look leaves behind. History, branches and files stayed the same.
- "newest operations: 1" after a look is its one side effect. When there were two newest operations, it joined them, as any jj command does. That's why Kiro Crew counts them first.
- "kept at step 5" means that the check said no, and the folder stayed.
- "work is in `uokp`" is the change that holds the file. It was found again after the folder was gone.
- "that file is lost: True" is the one gap: an ignored file that arrives between the last check and the removal.

**What they don't show:** steps 1 and 2 of the removal, a Kiro Crew that stops half way, jj inside the sandbox, macOS, Windows, a real remote server and repositories with more than 5,000 files.
