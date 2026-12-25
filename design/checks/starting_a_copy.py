"""Where a separate copy starts, with and without a remote. Throwaway repositories only.

    python3 starting_a_copy.py <jj program>

Everything happens in a temporary folder with its own home, jj settings and git settings. The remote is a folder, no network.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

JJ = str(Path(sys.argv[1]).resolve())
READ = ("--ignore-working-copy", "--at-operation=@")
START = 'coalesce(trunk() ~ root(), present(main), @- ~ root())'


def main(top):
    for name in ("home", "xdg"):
        (top / name).mkdir()
    (top / "jj.toml").write_text('[user]\nname = "Lab"\nemail = "lab@example.invalid"\n')
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "HOME": str(top / "home"), "XDG_CONFIG_HOME": str(top / "xdg"),
           "JJ_CONFIG": str(top / "jj.toml"), "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
           "GIT_AUTHOR_NAME": "Lab", "GIT_AUTHOR_EMAIL": "lab@example.invalid",
           "GIT_COMMITTER_NAME": "Lab", "GIT_COMMITTER_EMAIL": "lab@example.invalid"}

    def run(argv, cwd, ok=True):
        done = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=60)
        if ok and done.returncode:
            raise SystemExit(f"{argv} in {cwd} failed: {done.stderr}")
        return done

    def jj(cwd, *words, ok=True):
        return run([JJ, "--no-pager", "--color=never", *words], cwd, ok)

    def write(repo, name):
        (repo / name).write_text(name)

    def git_commit(repo, name):
        write(repo, name)
        run(["git", "add", "."], repo)
        run(["git", "commit", "-q", "-m", name], repo)

    copies = 0

    def copy(repo, start):
        nonlocal copies
        copies += 1
        folder = top / f"copy-{copies}"
        done = jj(repo, "workspace", "add", "--name", f"copy-{copies}", "-r", start, str(folder), ok=False)
        files = sorted(p.name for p in folder.iterdir() if not p.name.startswith(".")) if folder.exists() else []
        return f"exit {done.returncode}, {', '.join(files) or 'no files'}"

    def show(label, repo):
        ahead, behind = (jj(repo, *READ, "log", "--count", "-r", r).stdout.strip() for r in ("trunk()..@", "@..trunk()"))
        found = jj(repo, *READ, "log", "--no-graph", "-r", START, "-T", 'description.first_line() ++ " "').stdout.strip()
        print(f"\n## {label}")
        print(f"   {ahead} ahead of trunk() and {behind} behind")
        print(f"   a copy from trunk(): {copy(repo, 'trunk()')}")
        print(f"   the first of trunk(), the local main and your parent change: {found or 'none of them'}")
        print(f"   a copy from there: {copy(repo, START)}" if found else "   nothing to start from")

    print(jj(top, "--version").stdout.strip())
    print(f"start: {START}")

    new = top / "new"
    jj(top, "git", "init", str(new))
    show("jj git init, nothing committed yet", new)
    write(new, "one.txt")
    jj(new, "commit", "-m", "one")
    write(new, "two.txt")
    jj(new, "commit", "-m", "two")
    write(new, "now.txt")
    jj(new, "status")
    show("the same after two commits, no bookmark", new)
    jj(new, "bookmark", "create", "main", "-r", "@--")
    show("the same with a main bookmark on the first one", new)

    old = top / "old"
    run(["git", "init", "-q", "-b", "main", str(old)], top)
    git_commit(old, "one.txt")
    git_commit(old, "two.txt")
    jj(old, "git", "init", "--colocate")
    show("a git repository on main, jj added later, no remote", old)

    for branch in ("main", "develop"):
        seed = top / f"seed-{branch}"
        run(["git", "init", "-q", "-b", branch, str(seed)], top)
        git_commit(seed, "one.txt")
        clone = top / f"clone-{branch}"
        jj(top, "git", "clone", str(seed), str(clone))
        write(clone, "mine.txt")
        jj(clone, "commit", "-m", "mine")
        show(f"a clone whose main branch is {branch}, one commit ahead", clone)


with tempfile.TemporaryDirectory(prefix="jj-start-") as folder:
    main(Path(folder).resolve())
