"""Can jj show the edits on disk without recording them? Throwaway repositories only.

    python3 looking_without_recording.py <jj program>

Everything happens in a temporary folder with its own home, jj settings and git settings. No network.
"""

import hashlib
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

JJ = str(Path(sys.argv[1]).resolve())
READ, LOOK = "--ignore-working-copy", "--no-integrate-operation"
FILES = ("log", "--no-graph", "-r", "@", "-T",
         'change_id.shortest(4) ++ ": " ++ self.diff().files().map(|f| f.status_char() ++ " " ++ f.path()).join(", ")')
OWN_REFS, OWN_FILES = "jj's own refs in the git store", "files in jj's own store"
COUNTED = (OWN_REFS, OWN_FILES)


def main(top):
    for name in ("home", "xdg"):
        (top / name).mkdir()
    (top / "jj.toml").write_text('[user]\nname = "Lab"\nemail = "lab@example.invalid"\n')
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "HOME": str(top / "home"), "XDG_CONFIG_HOME": str(top / "xdg"),
           "JJ_CONFIG": str(top / "jj.toml"), "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
           "GIT_AUTHOR_NAME": "Lab", "GIT_AUTHOR_EMAIL": "lab@example.invalid",
           "GIT_COMMITTER_NAME": "Lab", "GIT_COMMITTER_EMAIL": "lab@example.invalid"}

    def run(argv, cwd):
        return subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=120)

    def jj(cwd, *words):
        return run([JJ, "--no-pager", "--color=never", *words], cwd)

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()[:8] if path.is_file() else "-"

    def state(repo):
        """Everything a person or another tool could notice afterwards."""
        store = repo / ".jj/repo/store"
        gitdir = (store / (store / "git_target").read_text().strip()).resolve()
        refs = run(["git", f"--git-dir={gitdir}", "for-each-ref", "--format=%(refname) %(objectname)"], top).stdout.splitlines()
        return {
            "the list of operations": jj(repo, READ, "op", "log", "--no-graph", "-T", 'id ++ "\\n"').stdout,
            "jj's working copy state": [digest(repo / ".jj/working_copy" / name) for name in ("tree_state", "checkout")],
            "git's HEAD": (gitdir / "HEAD").read_text(),
            "git's index": digest(gitdir / "index"),
            "branches, tags and remote branches": [r for r in refs if not r.startswith("refs/jj/")],
            "files on disk": sorted((p.name, digest(p)) for p in repo.iterdir() if p.is_file()),
            OWN_REFS: sum(r.startswith("refs/jj/") for r in refs),
            OWN_FILES: sum(p.is_file() for p in (repo / ".jj/repo/op_store").rglob("*")),
        }

    def show(label, repo, *words):
        before = state(repo)
        done = jj(repo, *words)
        after = state(repo)
        changed = [f"{name} ({before[name]} -> {after[name]})" if name in COUNTED else name for name in before if before[name] != after[name]]
        print(f"   {label}\n      exit {done.returncode}, shows: {done.stdout.strip() or '(nothing)'}")
        for line in done.stderr.splitlines():
            if line.startswith(("Error", "Warning", "  ")) and "Run `jj" not in line and "This will" not in line and "Add the" not in line:
                print(f"      says: {line.strip()}")
        print(f"      changed: {', '.join(changed) or 'nothing'}")

    print(jj(top, "--version").stdout.strip())
    for kind, flag in (("with .git", "--colocate"), ("without .git", "--no-colocate")):
        print(f"\n## A repository {kind}")
        repo = top / flag.strip("-")
        jj(top, "git", "init", flag, str(repo))
        (repo / ".gitignore").write_text("*.log\n")
        (repo / "a.txt").write_text("one\n")
        jj(repo, "commit", "-m", "first")
        jj(repo, "describe", "-m", "my work")
        show("a look, nothing edited", repo, LOOK, *FILES)
        (repo / "a.txt").write_text("two\n")
        (repo / "new.txt").write_text("new\n")
        (repo / "debug.log").write_text("ignored\n")
        show("one file edited, one added, one ignored. A read", repo, READ, *FILES)
        show("a look", repo, LOOK, *FILES)
        (repo / "big.bin").write_text("x" * (1024 * 1024 + 1))
        show("a file over 1 MiB added. A look", repo, LOOK, *FILES)
        (repo / "big.bin").unlink()
        show("then an ordinary jj command", repo, *FILES)
        two = jj(repo, READ, "log", "--no-graph", "-r", "divergent()", "-T", '"yes"').stdout
        print(f"      two versions of one change: {two or 'no'}")

        other = top / f"{repo.name}-second"
        jj(repo, "workspace", "add", "--name", "second", "-r", "@-", str(other))
        jj(repo, "new", "@-")
        (repo / "a.txt").write_text("changed from the first workspace\n")
        jj(repo, "squash", "-u")
        done = jj(other, LOOK, *FILES)
        print(f"   a look in a workspace that is out of date\n      exit {done.returncode}, says: {done.stderr.split(' (')[0].splitlines()[0]}")

    print("\n## git moved last")
    repo = top / "colocate"
    run(["git", "commit", "-q", "--allow-empty", "-m", "typed in git"], repo)
    parent = ("log", "--no-graph", "-r", "@-", "-T", "description.first_line()")
    show("the parent of your change. A read", repo, READ, *parent)
    show("a look", repo, LOOK, *parent)

    print("\n## Two newest operations, as after two commands at the same moment")
    repo = top / "no-colocate"
    heads = repo / ".jj/repo/op_heads/heads"
    jj(repo, READ, "--at-operation=@-", "bookmark", "create", "-r", "@-", "from-an-older-operation")
    (repo / "a.txt").write_text("while there are two\n")
    print(f"   newest operations: {len(list(heads.iterdir()))}")
    for label, words in (("a read of the newest one", (READ, "--at-operation=@")), ("a look", (LOOK,)), ("then an ordinary jj command", ())):
        done = jj(repo, *words, *FILES)
        said = done.stderr.splitlines()[0] if done.stderr else "nothing"
        print(f"   {label}: exit {done.returncode}, shows {done.stdout.strip() or '(nothing)'}, says {said}")
        print(f"      newest operations: {len(list(heads.iterdir()))}")

    print("\n## What stays behind: five looks, over a second apart, with one edit that isn't recorded")
    repo = top / "no-colocate"
    (repo / "a.txt").write_text("again\n")
    counts, changes, commits = [[state(repo)[name] for name in COUNTED]], set(), set()
    for _ in range(5):
        time.sleep(1.1)
        change, commit = jj(repo, LOOK, "log", "--no-graph", "-r", "@", "-T", 'change_id ++ " " ++ commit_id').stdout.split()
        changes.add(change)
        commits.add(commit)
        counts.append([state(repo)[name] for name in COUNTED])
    for name, numbers in zip(COUNTED, zip(*counts)):
        print(f"   {name}: {', '.join(map(str, numbers))}")
    print(f"   change IDs: {len(changes)}, commit IDs: {len(commits)}")
    jj(repo, "util", "gc", "--expire=now")
    left = state(repo)
    print(f"   after jj util gc --expire=now: {', '.join(f'{left[name]} {name}' for name in COUNTED)}")

    print("\n## Time with 5,000 files and one edit, the middle of 7, outside a sandbox")
    many = top / "many"
    jj(top, "git", "init", "--no-colocate", str(many))
    for d in range(50):
        (many / f"d{d}").mkdir()
        for f in range(100):
            (many / f"d{d}" / f"{f}.txt").write_text(f"{d} {f}\n")
    jj(many, "commit", "-m", "many")
    (many / "d0" / "0.txt").write_text("edited\n")
    for name, word in (("a read", READ), ("a look", LOOK)):
        times = []
        for _ in range(7):
            start = time.perf_counter()
            jj(many, word, *FILES)
            times.append(time.perf_counter() - start)
        print(f"   {name}: {statistics.median(times) * 1000:.0f} ms")


with tempfile.TemporaryDirectory(prefix="jj-look-") as folder:
    main(Path(folder).resolve())
