"""How long things take in a big clone: a look with and without automatic tracking, the questions about filters and flags,
making a copy in two commands or in one while looks go on beside it, and removing it.

    python3 big_clone.py <jj program> <new folder> <a clone of Kiro Crew's repository>

It needs making_and_removing_a_copy.py beside it. Everything goes into the new folder. Delete it afterwards.
"""

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

SOURCE = sys.argv.pop(3)
import making_and_removing_a_copy as copies  # noqa: E402  (it reads the same two arguments)

JJ, LAB, NONE = copies.JJ, copies.LAB, copies.LEAVE_NEW_FILES
LOOK = ("--no-integrate-operation", "log", "--no-graph", "-r", "@", "-T", 'change_id ++ "\\n" ++ self.diff().summary()')


def timed(folder, *command, stdin=None):
    begin = time.monotonic()
    p = subprocess.run([str(c) for c in command], cwd=folder, env=copies.ENV, capture_output=True, input=stdin)
    return time.monotonic() - begin, p


def seconds(values):
    values = sorted(values)
    return f"{values[0]:.2f} to {values[-1]:.2f} s"


def look(folder, *options):
    return timed(folder, JJ, "--no-pager", "--color=never", *options, *LOOK)


def looks(repo, title):
    for label, options in (("with new files stored", ()), ("without", (NONE,))):
        first, *others = [look(repo, *options) for _ in range(4)]
        assert first[1].returncode == 0, first[1].stderr
        print(f"  {title:44} {label:22} first {first[0]:.2f} s, then {seconds([t for t, _ in others])}; it lists {len(first[1].stdout.splitlines()) - 1} files", flush=True)


class Beside:
    """Looks in the main folder, one after the other, while something else happens."""

    def __init__(self, repo):
        self.repo, self.end, self.took, self.failed = repo, False, [], []

    def __enter__(self):
        self.thread = threading.Thread(target=self.go)
        self.thread.start()
        return self

    def go(self):
        while not self.end:
            took, p = look(self.repo, NONE)
            self.took.append(took)
            if p.returncode:
                self.failed.append(p.stderr.decode().splitlines()[0])
            time.sleep(0.05)

    def __exit__(self, *_):
        self.end = True
        self.thread.join()

    def __str__(self):
        slow = [t for t in self.took if t > 1.5]
        return f"{len(self.took)} looks beside it: {seconds(self.took)}, {len(slow)} of them over 1.5 s, {len(self.failed)} failed {set(self.failed) or ''}"


def main():
    repo = LAB / "big"
    copies.ok(copies.run(LAB, "git", "clone", "-q", "--shared", "--no-checkout", SOURCE, repo))
    copies.ok(copies.run(repo, "git", "checkout", "-q", "-B", "main", "4e24a09f69f6"))
    copies.ok(copies.run(repo, "git", "update-ref", "refs/remotes/origin/main", "HEAD"))
    print(copies.run(LAB, JJ, "--version")[1].strip(), "-", len(copies.run(repo, "git", "ls-files")[1].splitlines()), "files,", copies.run(repo, "git", "rev-list", "--count", "HEAD")[1].strip(), "commits, load", os.getloadavg()[0], flush=True)
    copies.ok(copies.jj(repo, "git", "init", "--colocate"))
    copies.ok(copies.jj(repo, "new", "main"))

    print("\n## A look")
    looks(repo, "nothing changed")
    (repo / "README.md").write_text("edited\n")
    looks(repo, "one file edited")
    (repo / "new.txt").write_text("new\n")
    looks(repo, "and one new file")
    (repo / "many").mkdir()
    for i in range(10_000):
        (repo / "many" / f"{i}.txt").write_text(f"{i}\n" * 20)
    for label, options in (("without", (NONE,)), ("with new files stored", ())):
        first, *others = [look(repo, *options) for _ in range(3)]
        print(f"  {'and 10,000 new files in one folder':44} {label:22} first {first[0]:.2f} s, then {seconds([t for t, _ in others])}; it lists {len(first[1].stdout.splitlines()) - 1} files", flush=True)
    status = timed(repo, JJ, "--no-pager", "--color=never", NONE, "--no-integrate-operation", "status")
    print("  jj status without: %.2f s," % status[0], [l for l in status[1].stdout.decode().splitlines() if l.startswith(("?", "M", "A"))][:4])
    for f in (repo / "many").iterdir():
        f.unlink()
    (repo / "many").rmdir()
    copies.ok(copies.jj(repo, NONE, "status"))
    now = time.time()
    for path in copies.run(repo, "git", "ls-files")[1].splitlines():
        os.utime(repo / path, (now, now), follow_symlinks=False)
    looks(repo, "every file has a new time")
    copies.ok(copies.jj(repo, NONE, "status"))

    print("\n## Does git hide something here?")
    status = [timed(repo, "git", "--no-optional-locks", "status", "--porcelain=v2", "-z", "--untracked-files=all")[0] for _ in range(4)]
    print(f"  git status, which the page runs anyway:            {seconds(status)}")
    flags = [timed(repo, "git", "--no-optional-locks", "ls-files", "-v")[0] for _ in range(4)]
    print(f"  the two flags, git ls-files -v:                    {seconds(flags)}")
    tracked = [timed(repo, "git", "--no-optional-locks", "ls-files", "-z", "--", ":(glob)**/.gitattributes") for _ in range(4)]
    print(f"  which attributes files does git track:             {seconds([t for t, _ in tracked])}, {tracked[0][1].stdout.count(0)} files")
    every = [timed(repo, "git", "--no-optional-locks", "ls-files", "-z", "-c", "-o", "--exclude-standard", "--", ":(glob)**/.gitattributes") for _ in range(4)]
    print(f"  the same, new ones included:                       {seconds([t for t, _ in every])}, {every[0][1].stdout.count(0)} files")
    names = timed(repo, "git", "ls-files", "-z")[1].stdout
    attr = [timed(repo, "git", "--no-optional-locks", "check-attr", "-z", "--stdin", "filter", stdin=names)[0] for _ in range(4)]
    print(f"  git check-attr filter, for every tracked file:     {seconds(attr)}")

    print("\n## Making a copy, with looks beside it")
    crew = copies.KiroCrew(repo)
    steps = []
    do = crew.do

    def noted(label, name, folder, *args, program=None):
        begin = time.monotonic()
        answer = do(label, name, folder, *args, program=program)
        steps.append((label, time.monotonic() - begin))
        return answer

    crew.do = noted
    for title, start in (("task", "main"), ("own", "default@-")):
        if title == "own":
            copies.ok(copies.jj(repo, NONE, "commit", "-m", "finished"))
        steps.clear()
        begin = time.monotonic()
        with Beside(repo) as beside:
            name = crew.make(title, start)
        assert name, crew.said
        print(f"  from {start}: {time.monotonic() - begin:.1f} s in all;", ", ".join(f"{label} {t:.2f}" for label, t in steps))
        print(f"     {beside}", flush=True)
        steps.clear()
        begin = time.monotonic()
        with Beside(repo) as beside:
            answer = crew.remove(name)
        print(f"  {answer} in {time.monotonic() - begin:.1f} s;", ", ".join(f"{label} {t:.2f}" for label, t in steps))
        print(f"     {beside}", flush=True)
    begin = time.monotonic()
    crew.delete_after_a_day()
    print(f"  deleting the two folders a day later: {time.monotonic() - begin:.1f} s", [p.name for p in LAB.iterdir() if "wt-" in p.name])

    print("\n## The same in one command")
    begin = time.monotonic()
    with Beside(repo) as beside:
        copies.ok(copies.jj(repo, NONE, "workspace", "add", "--name", "one", "-r", "main", "--colocate", LAB / "one"))
    print(f"  {time.monotonic() - begin:.1f} s")
    print(f"     {beside}")
    print("load", os.getloadavg()[0])


main()
