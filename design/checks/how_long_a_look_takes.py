"""How long does a look take, and what does one that was stopped half way leave? Throwaway repositories only.

    python3 how_long_a_look_takes.py <jj program>

Everything happens in a temporary folder with its own home and jj settings. No network, no sandbox.
"""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

JJ = str(Path(sys.argv[1]).resolve())
READ = ("--ignore-working-copy", "--at-operation=@", "log", "--no-graph", "-r", "@", "-T", "self.diff().files().len()")
LOOK = ("--no-integrate-operation", "status", "--config=snapshot.auto-track='none()'")
COPIES_NEW_FILES = ("--no-integrate-operation", "status")
LIMIT = 1.5


def main(top):
    for name in ("home", "xdg"):
        (top / name).mkdir()
    (top / "jj.toml").write_text('[user]\nname = "Lab"\nemail = "lab@example.invalid"\n')
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "HOME": str(top / "home"), "XDG_CONFIG_HOME": str(top / "xdg"),
           "JJ_CONFIG": str(top / "jj.toml"), "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}

    def jj(cwd, *words, limit=120):
        return subprocess.run([JJ, "--no-pager", "--color=never", *words], cwd=cwd, env=env, capture_output=True, text=True, timeout=limit)

    def write(repo, folder, count, text):
        for d in range(count // 100):
            (repo / f"{folder}{d}").mkdir(exist_ok=True)
            for f in range(100):
                (repo / f"{folder}{d}" / f"{f}.txt").write_text(f"{text} {d} {f}\n")

    def timed(repo, words, count=5):
        times = []
        for _ in range(count):
            start = time.perf_counter()
            assert jj(repo, *words).returncode == 0
            times.append((time.perf_counter() - start) * 1000)
        return times

    def show(label, repo, words=LOOK):
        looks = timed(repo, words)
        print(f"   {label:66} the first {looks[0]:5.0f} ms, then {min(looks[1:]):4.0f} to {max(looks[1:]):4.0f} ms")

    print(jj(top, "--version").stdout.strip())
    repo = top / "many"
    jj(top, "git", "init", "--no-colocate", str(repo))
    write(repo, "d", 5000, "one")
    jj(repo, "commit", "-m", "many")
    reads = timed(repo, READ)
    print(f"\n## 5,000 files. A read takes {min(reads):.0f} to {max(reads):.0f} ms. A look, when on disk")
    show("nothing changed", repo)
    (repo / "d0" / "0.txt").write_text("edited\n")
    show("one file changed", repo)
    for path in repo.glob("d*/*.txt"):
        os.utime(path)
    show("every file has a new time and the same content", repo)
    write(repo, "d", 5000, "two")
    show("every file has new content", repo)
    jj(repo, "new")
    write(repo, "n", 10000, "new")
    show("10,000 new files that nobody ignored", repo)
    show("   the same, if a look copied new files too", repo, COPIES_NEW_FILES)

    print(f"\n## A look that is stopped after {LIMIT} seconds, and tried again. 15,000 files with new content")
    jj(repo, "commit", "-m", "more")
    write(repo, "d", 5000, "three")
    write(repo, "n", 10000, "newer")
    for attempt in range(1, 13):
        start = time.perf_counter()
        try:
            jj(repo, *LOOK, limit=LIMIT)
            print(f"   look {attempt}: done in {time.perf_counter() - start:.2f} s")
            break
        except subprocess.TimeoutExpired:
            print(f"   look {attempt}: stopped")
    print(f"   jj status after it: exit {jj(repo, 'status').returncode}")


with tempfile.TemporaryDirectory(prefix="jj-time-") as folder:
    main(Path(folder).resolve())
