"""Does a look give the git tree ID of the files on disk? Where does the left side of a diff come from in a merge? Throwaway repositories only.

    python3 trees_and_merges.py <jj program>

Everything happens in a temporary folder with its own home, jj settings and git settings.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

JJ = str(Path(sys.argv[1]).resolve())
READ, LOOK = ("--ignore-working-copy", "--at-operation=@"), ("--no-integrate-operation",)
NEW_FILES_TOO = "--config=snapshot.auto-track='all()'"


def main(top):
    for name in ("home", "xdg"):
        (top / name).mkdir()
    (top / "jj.toml").write_text('[user]\nname = "Lab"\nemail = "lab@example.invalid"\n')
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "HOME": str(top / "home"), "XDG_CONFIG_HOME": str(top / "xdg"),
           "JJ_CONFIG": str(top / "jj.toml"), "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}

    def run(argv, cwd, ok=True):
        done = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=120)
        if ok and done.returncode:
            raise SystemExit(f"{argv} in {cwd} failed: {done.stderr}")
        return done

    def jj(cwd, *words, ok=True):
        return run([JJ, "--no-pager", "--color=never", *words], cwd, ok)

    def git(cwd, *words):
        return run(["git", *words], cwd).stdout.strip()

    print(jj(top, "--version").stdout.strip())

    print("\n## The git tree ID of the files on disk, after an edit and a new file that jj hasn't recorded")
    for kind in ("--colocate", "--no-colocate"):
        repo = top / f"tree{kind}"
        jj(top, "git", "init", kind, str(repo))
        (repo / "a.txt").write_text("a\n")
        jj(repo, "commit", "-m", "one")
        (repo / "a.txt").write_text("edited\n")
        (repo / "new.txt").write_text("new\n")
        control = top / f"control{kind}"
        git(top, "init", "-q", str(control))
        for name in ("a.txt", "new.txt"):
            (control / name).write_bytes((repo / name).read_bytes())
        git(control, "add", "-A")
        right = git(control, "write-tree")
        store = repo / ".jj" / "repo" / "store"
        git_dir = (store / (store / "git_target").read_text().strip()).resolve()
        said = []
        for how, settings in ((READ, ()), (LOOK, (NEW_FILES_TOO,))):
            commit = jj(repo, *how, "log", "--no-graph", "-r", "@", "-T", "commit_id", *settings).stdout
            said.append(git(top, f"--git-dir={git_dir}", "rev-parse", f"{commit}^{{tree}}") == right)
        print(f"   {'with .git' if kind == '--colocate' else 'without .git':14} a read has it: {said[0]!s:5} | a look has it: {said[1]}")

    print("\n## A merge: the left side of a file's diff, from a read of jj diff with all lines")
    repo = top / "merge"
    jj(top, "git", "init", "--no-colocate", str(repo))
    lines = [f"line {n}" for n in range(1, 41)]

    def write(rows):
        (repo / "f.txt").write_text("\n".join(rows) + "\n")

    def left_side():
        done = jj(repo, *READ, "diff", "--git", "--context", "1000000", "-r", "@", "f.txt")
        if not done.stdout:
            return "jj diff prints nothing, so it is the recorded file", jj(repo, *READ, "file", "show", "-r", "@", "f.txt").stdout.splitlines()
        body = done.stdout.split("\n@@", 1)[1].splitlines()[1:]
        return "from jj diff", [row[1:] for row in body if row[:1] in (" ", "-")]

    write(lines)
    jj(repo, "commit", "-m", "base")
    jj(repo, "bookmark", "create", "base", "-r", "@-")
    for name, rows in (("left", ["left 1", *lines[1:]]), ("right", [*lines[:39], "right 40"]), ("clash", ["other 1", *lines[1:]])):
        jj(repo, "new", "base")
        write(rows)
        jj(repo, "commit", "-m", name)
        jj(repo, "bookmark", "create", name, "-r", "@-")
    jj(repo, "new", "left", "right")
    both = ["left 1", *lines[1:39], "right 40"]
    how, side = left_side()
    print(f"   nothing is edited yet          both parents, merged: {side == both} ({how})")
    write([*both[:19], "mine 20", *both[20:]])
    jj(repo, "status")
    write([*both[:19], "mine 20, edited again", *both[20:]])
    how, side = left_side()
    print(f"   one edit recorded, one not     both parents, merged: {side == both} ({how})")
    print(f"   jj file show -r @-             {jj(repo, 'file', 'show', '-r', '@-', 'f.txt', ok=False).stderr.splitlines()[0]}")
    jj(repo, "new", "left", "clash")
    how, side = left_side()
    print(f"   the parents conflict in it     has conflict markers: {any(row.startswith('<<<<<<<') for row in side)} ({how})")
    write(["solved 1", *lines[1:]])
    jj(repo, "status")
    how, side = left_side()
    print(f"   that conflict is solved        has conflict markers: {any(row.startswith('<<<<<<<') for row in side)} ({how})")


with tempfile.TemporaryDirectory(prefix="jj-tree-") as folder:
    main(Path(folder).resolve())
