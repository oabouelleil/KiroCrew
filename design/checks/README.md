# Checks behind the design

[Back to the technical design](../technical-design.md)

Two small scripts that show what jj does in the cases the design depends on. They use throwaway repositories, need only Python, git and jj, and start no part of Kiro Crew.

| Script | What it answers |
|---|---|
| [`repositories.py`](repositories.py) | Did git move last? When does the name of jj's newest operation change? Which bookmark is near after a fetch? Where should a separate copy start? What does `jj workspace remove` delete? |
| [`removing_a_workspace.py`](removing_a_workspace.py) | Do steps 3 to 9 of [Removing a workspace](../technical-design.md#removing-a-workspace) keep every folder that holds work? |

**Results:** [jj 0.47.1](results-0.47.1.txt) · [jj 0.48.0](results-0.48.0.txt), both from 25 December 2026 on Linux, with git 2.47.3. The versions differ in one place: after another workspace rewrites the parent change, 0.48.0 also moves git's `HEAD` with the next jj command, and 0.47.1 doesn't.

**To run one,** give it a jj program and a folder that doesn't exist yet:

```bash
python3 removing_a_workspace.py /path/to/jj /tmp/jj-check
```

Everything goes into that folder, jj's and git's settings included. Your own settings and repositories aren't touched. Delete the folder afterwards.

**How to read the results**

- "kept at step 5" means that the check said no, and the folder stayed.
- "work is in `uokp`" is the change that holds the file. It was found again after the folder was gone.
- "that file is lost: True" is the one gap: an ignored file that arrives between the last check and the removal.

**What they don't show:** steps 1 and 2 of the removal, a Kiro Crew that stops half way, jj inside the sandbox, macOS, Windows, a real remote server and large repositories.
