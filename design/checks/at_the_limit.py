"""Does the advice at the limit help? Counts the names below .jj after many looks, after `jj util gc`, and after `jj debug reindex`.

    python3 at_the_limit.py <jj program> <new folder>
"""
import os
import subprocess
import sys
import time
from pathlib import Path

JJ, LAB = sys.argv[1], Path(sys.argv[2])
LAB.mkdir(parents=True)
(LAB / "home").mkdir()
(LAB / "jj.toml").write_text('user.name = "Test"\nuser.email = "test@example.com"\n')
ENV = {"PATH": os.environ["PATH"], "HOME": str(LAB / "home"), "XDG_CONFIG_HOME": str(LAB / "home/.config"), "JJ_CONFIG": str(LAB / "jj.toml"), "LC_ALL": "C.UTF-8"}


def jj(folder, *args):
    p = subprocess.run([JJ, "--no-pager", "--color=never", *args], cwd=folder, env=ENV, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert p.returncode == 0, (args, p.stderr)
    return p.stdout


def names(repo):
    return sum(1 for _ in (repo / ".jj").rglob("*"))


def age(repo, days):
    then = time.time() - days * 86400
    for p in repo.rglob("*"):
        os.utime(p, (then, then), follow_symlinks=False)


print(jj(LAB, "--version").strip().split("-")[0])
for with_git in (True, False):
    for auto in ("all()", "none()"):
        repo = LAB / f"{with_git}-{auto[:3]}"
        jj(LAB, "git", "init", "--colocate" if with_git else "--no-colocate", repo)
        (repo / "a.txt").write_text("0\n")
        jj(repo, "commit", "-m", "first")
        start = names(repo)
        for i in range(100):
            (repo / "a.txt").write_text(f"{i}\n")
            jj(repo, "--no-integrate-operation", f"--config=snapshot.auto-track='{auto}'", "status")
        looks = names(repo) - start
        jj(repo, "util", "gc")
        same_day = names(repo) - start
        age(repo, 20)
        jj(repo, "util", "gc")
        later = names(repo) - start
        history = jj(repo, "op", "log", "--no-graph", "-T", 'id.short() ++ "\\n"')
        jj(repo, "debug", "reindex")
        after = names(repo) - start
        whole = jj(repo, "op", "log", "--no-graph", "-T", 'id.short() ++ "\\n"') == history
        print(f"  {'with   ' if with_git else 'without'} .git, new files {auto:<7} 100 looks: {looks} names more; jj util gc the same day: {same_day}; 20 days later: {later}; and jj debug reindex: {after}; list of operations {'whole' if whole else 'CHANGED'}")
