"""One change has two versions. Which command joins them: jj converge --no-interactive, jj squash -u --from <the other> --into @, or both in turn?

    python3 two_versions.py <jj program> <new empty folder>

Each case ends with the folder that holds the working copy, after jj workspace update-stale where it was stale. Each way gets the same case.
Every case runs twice: once as fast as possible, and once with a second between the commands, as when people work. jj notes whole seconds.
"""

import sys
import time
from concurrent.futures import ThreadPoolExecutor

from base import Lab

lab = Lab(sys.argv[1], sys.argv[2])
top, git, read = lab.top, lab.git, lab.read
print(lab.version())
seed = top / "seed"
git(top, "init", "-q", str(seed))
(seed / "a.txt").write_text("a\n")
git(seed, "add", ".")
git(seed, "commit", "-q", "-m", "base")


def jj(where, *words, ok=True):
    if where.name.startswith("slow"):
        time.sleep(1.1)
    return lab.jj(where, *words, ok=ok)


def lines(where, revset, field):
    return read(where, "log", "--no-graph", "-r", revset, "-T", f'{field} ++ "\\n"').splitlines()


def agents_files(copy):
    return {name: (copy / name).read_text() for name in ("new.txt", "late.txt", "more.txt") if (copy / name).exists()}


def not_as_before(before, copy):
    now = agents_files(copy)
    return sorted(name for name in before if now.get(name) != before[name]) or "none"


def world(name, colocated):
    repo, copy = top / name, top / f"{name}-copy"
    jj(top, "git", "clone", "--colocate" if colocated else "--no-colocate", str(seed), str(repo))
    (repo / "shared.txt").write_text("one\n")
    jj(repo, "commit", "-m", "the person's change")
    jj(repo, "workspace", "add", "--name", "copy", "-r", "@-", str(copy))
    return repo, copy


def squash(repo, text="one, by the person\n"):
    (repo / "shared.txt").write_text(text)
    jj(repo, "squash", "-u")


def new_file(repo, copy):
    (copy / "new.txt").write_text("new\n")
    (repo / "other.txt").write_text("other\n")
    jj(repo, "squash", "-u")


def recorded_before(repo, copy):
    (copy / "new.txt").write_text("first\n")
    jj(copy, "status")
    (copy / "new.txt").write_text("second\n")
    (copy / "late.txt").write_text("late\n")
    (repo / "other.txt").write_text("other\n")
    jj(repo, "squash", "-u")


def same_line(repo, copy):
    (copy / "shared.txt").write_text("one, by the agent\n")
    squash(repo)


def deleted(repo, copy):
    (copy / "shared.txt").unlink()
    (copy / "new.txt").write_text("new\n")
    (repo / "other.txt").write_text("other\n")
    jj(repo, "squash", "-u")


def another_text(repo, copy):
    """The person gives the copy's change a text, from the main folder, while the copy has edits that aren't recorded."""
    (copy / "new.txt").write_text("first\n")
    jj(copy, "describe", "-m", "the agent's text")
    (copy / "new.txt").write_text("second\n")
    jj(repo, "describe", "-r", "copy@", "-m", "the person's text")
    (repo / "other.txt").write_text("other\n")
    jj(repo, "squash", "-u")


def both_texts(repo, copy):
    """Two versions with different texts and the same files, made by two commands at the same moment."""
    (copy / "new.txt").write_text("first\n")
    jj(copy, "describe", "-m", "the agent's text")
    before = read(copy, "op", "log", "-n1", "--no-graph", "-T", "id")
    jj(copy, "describe", "-m", "a better text")
    jj(repo, f"--at-operation={before}", "describe", "-r", "copy@", "-m", "the person's text")
    jj(copy, "status", ok=False)


def another_parent(repo, copy):
    """The person rebases the copy's change onto main at the moment when the agent records more."""
    (copy / "new.txt").write_text("first\n")
    jj(copy, "describe", "-m", "the agent's text")
    before = read(copy, "op", "log", "-n1", "--no-graph", "-T", "id")
    (copy / "new.txt").write_text("second\n")
    jj(copy, "status")
    jj(repo, f"--at-operation={before}", "rebase", "-r", "copy@", "-o", "main")
    jj(copy, "status", ok=False)


def three(repo, copy):
    (copy / "new.txt").write_text("first\n")
    (repo / "other.txt").write_text("other\n")
    jj(repo, "squash", "-u")
    jj(copy, "workspace", "update-stale", ok=False)
    (copy / "more.txt").write_text("more\n")
    (repo / "other.txt").write_text("other, again\n")
    jj(repo, "squash", "-u")


CASES = {"a new file, not recorded": new_file, "recorded once, then newer edits": recorded_before, "both changed the same line": same_line, "the copy deleted a file": deleted,
         "the person gave it another text": another_text, "two texts, the same files": both_texts, "one version moved to another parent": another_parent, "it happened twice, three versions": three}
WAYS = ("nothing", "converge", "squash", "converge, and the squash if it stops")


def one(colocated, pause, number, label, case, way):
    repo, copy = world(f"{'slow' if pause else 'fast'}-{'c' if colocated else 'j'}{number}-{WAYS.index(way)}", colocated)
    case(repo, copy)
    before = agents_files(copy)
    stale = "stale" in jj(copy, "status", ok=False).stderr
    if stale:
        jj(copy, "workspace", "update-stale", ok=False)
    others = lines(copy, "divergent() ~ copy@", "commit_id")
    done = None
    if way.startswith("converge"):
        done = jj(copy, "converge", "--no-interactive", ok=False)
    if way == "squash" or way.endswith("stops") and done.returncode:
        for other in others:
            done = jj(copy, "squash", "-u", "--from", other, "--into", "@", ok=False)
    if way == "nothing":
        return f"   {label}: stale: {stale}, versions: {len(others) + 1 if others else 1}, the agent's files that aren't on disk as before: {not_as_before(before, copy)}"
    shared = (copy / "shared.txt").read_text() if (copy / "shared.txt").exists() else "gone"
    both = "both texts, with marks" if "<<<<" in shared and "agent" in shared and "person" in shared else shared.strip()
    why = next((l for l in done.stderr.splitlines() if l.startswith("Could not")), "") if done and done.returncode else ""
    return (f"      {way:37} exit {done.returncode if done else '-'}: versions left {len(lines(copy, 'divergent()', 'commit_id')) or 1}, the agent's files that aren't on disk as before: {not_as_before(before, copy)}, "
            f"shared.txt: {both}, text of the change: {' '.join(lines(copy, 'copy@', 'description.first_line()')) or '(none)'}{'; it says: ' + why if why else ''}")


jobs = [(colocated, pause, number, label, case, way) for pause in (False, True) for colocated in (True, False) for number, (label, case) in enumerate(CASES.items()) for way in WAYS]
with ThreadPoolExecutor(12) as pool:
    for job, text in zip(jobs, pool.map(lambda job: one(*job), jobs)):
        if job[2] == 0 and job[5] == WAYS[0]:
            print(f"\n## {'with' if job[0] else 'without'} .git, {'a second between the commands' if job[1] else 'as fast as possible'}")
        print(text)
