"""Undo: what the mark names, whether a trial can tell beforehand, and taking back only the files of one turn.

    python3 undo.py <jj program> <new empty folder>
"""

import re
import sys

from base import Lab, first_line

lab = Lab(sys.argv[1], sys.argv[2])
top, jj, git, read = lab.top, lab.jj, lab.git, lab.read
print(lab.version())
seed = top / "seed"
git(top, "init", "-q", str(seed))
(seed / "a.txt").write_text("a\n")
git(seed, "add", ".")
git(seed, "commit", "-q", "-m", "base")
short = lambda text: re.sub(r"[0-9a-f]{12,}", "<id>", text)


def clone(name, colocated=True):
    repo = top / name
    jj(top, "git", "clone", "--colocate" if colocated else "--no-colocate", str(seed), str(repo))
    return repo


def operations(repo, n=60):
    out = read(repo, "op", "log", "--no-graph", "-n", str(n), "-T",
               'id.short() ++ "|" ++ description.first_line() ++ "|" ++ if(attributes.contains("kirocrew.run"), "mark", "-") ++ "|" ++ if(snapshot, "snapshot", "-") ++ "\\n"')
    return [line.split("|") for line in out.splitlines()]


def disk(repo):
    return {p.name: p.read_text() for p in sorted(repo.glob("*.txt"))}


def ids(repo, revset, field="change_id"):
    return read(repo, "log", "--no-graph", "-r", revset, "-T", f'{field} ++ "\\n"').split()


print("\n## 1. Going back by the mark, when the person had an edit that jj hadn't recorded")
for colocated in (True, False):
    for what in ("a separate copy", "an update"):
        for leave_out in (False, True):
            repo = clone(f"mark-{colocated}-{what.split()[-1]}-{leave_out}", colocated)
            (repo / "mine.txt").write_text("recorded\n")
            jj(repo, "describe", "-m", "my change")
            (repo / "newest.txt").write_text("not recorded\n")
            count = len(operations(repo))
            if what == "an update":
                jj(repo, "new", "main@origin", "--config=kirocrew.run=9")
            else:
                jj(repo, "workspace", "add", "--name", "agent", "-r", "trunk()", str(top / f"{repo.name}-copy"), "--config=kirocrew.run=9")
            made = operations(repo, len(operations(repo)) - count)
            if not leave_out:
                print(f"   {'with' if colocated else 'without'} .git, {what}: {[(short(o[1]), o[2], o[3]) for o in made[::-1]]}")
            for op in made:
                if op[2] == "mark" and not (leave_out and op[3] == "snapshot"):
                    jj(repo, "op", "revert", op[0], ok=False)
            print(f"      reverted every marked one{', but not snapshots' if leave_out else ''}: newest.txt on disk: {(repo / 'newest.txt').exists()}, on disk: {sorted(disk(repo))}, workspaces: {[l.split(':')[0] for l in read(repo, 'workspace', 'list').splitlines()]}")

print("\n## 2. A trial before the undo. It says no for: two versions, a conflict, nothing to change, or an error")


def scene(name, command, later):
    repo = clone(name)
    (repo / "a.txt").write_text("one\n")
    jj(repo, "commit", "-m", "first")
    (repo / "b.txt").write_text("two\n")
    jj(repo, "describe", "-m", "second")
    if command == "the agent's edits (a snapshot)":
        (repo / "b.txt").write_text("by the agent\n")
        jj(repo, "status")
    elif command == "jj squash":
        jj(repo, "squash", "-u")
    elif command == "jj git fetch":
        (seed / f"{name}.txt").write_text("theirs\n")
        git(seed, "add", ".")
        git(seed, "commit", "-q", "-m", "theirs")
        jj(repo, "git", "fetch")
    elif command == "jj workspace add":
        jj(repo, "workspace", "add", "--name", "other", "-r", "trunk()", str(top / f"{name}-other"))
    else:
        jj(repo, *{"jj describe": ("describe", "-m", "a wrong text"), "jj commit": ("commit", "-m", "too early"), "jj new": ("new",), "jj bookmark create": ("bookmark", "create", "topic", "-r", "@-"),
                   "jj abandon @-": ("abandon", "@-")}[command])
    op = operations(repo, 1)[0][0]
    if later in ("edit", "squash"):
        (repo / "c.txt").write_text("later work\n")
        jj(repo, "status")
    if later == "same file":
        (repo / "b.txt").write_text("later work\n")
        jj(repo, "status")
    if later == "squash":
        jj(repo, "squash", "-u")
    if later == "not recorded":
        (repo / "c.txt").write_text("later work\n")
    return repo, op


def trial(repo, op):
    done = jj(repo, "--no-integrate-operation", "op", "revert", op, ok=False)
    found = re.findall(r"no-integrate-operation was requested: ([0-9a-f]+)", done.stderr)
    if done.returncode or not found:
        return "no: " + (first_line(done) if done.returncode else "nothing would change")
    shown = jj(repo, "--ignore-working-copy", "op", "show", "--no-graph", found[-1], ok=False)
    text = shown.stdout + shown.stderr
    body = [line for line in text.splitlines()[3:] if line.strip()]
    for word in ("divergent", "conflict"):
        if word in text:
            return f"no: {word}"
    return "yes" if any(line.startswith(("Changed", "○", "+", "-", " ")) for line in body) else "no: nothing would change"


for command in ("jj describe", "jj commit", "jj new", "jj squash", "jj abandon @-", "jj bookmark create", "jj git fetch", "jj workspace add", "the agent's edits (a snapshot)"):
    for later in ("nothing", "not recorded", "edit", "same file", "squash"):
        if command == "jj abandon @-" and later == "squash":
            continue  # the change below is main now, and jj doesn't squash into that
        name = re.sub(r"\W+", "-", f"t-{command}-{later}")
        repo, op = scene(name, command, later)
        before, newest = disk(repo), operations(repo, 1)[0][0]
        says = trial(repo, op)
        quiet = disk(repo) == before and operations(repo, 1)[0][0] == newest
        done = jj(repo, "op", "revert", op, ok=False)
        after = disk(repo)
        lost = [n for n in before if n == "c.txt" and n not in after]
        result = "error" if done.returncode else "two versions" if ids(repo, "divergent()") else "conflict" if ids(repo, "conflicts() & mutable()") else "one version"
        print(f"   {command:31} then {later:13} the trial: {says[:60]:62} for real: {result}, files that changed on disk: {sorted(n for n in set(before) | set(after) if before.get(n) != after.get(n)) or 'none'}{', LATER WORK GONE' if lost else ''}{'' if quiet else ' (THE TRIAL CHANGED SOMETHING)'}")

print("\n## 3. Rows that jj refuses to undo")
repo = clone("refuses")
(repo / "b.txt").write_text("b\n")
jj(repo, "status")
at = operations(repo, 1)[0][0]
jj(repo, "describe", "-m", "one")
jj(repo, f"--at-operation={at}", "describe", "-m", "two")
jj(repo, "status", ok=False)
for op in (operations(repo, 1)[0], operations(repo)[-1]):
    done = jj(repo, "op", "revert", op[0], ok=False)
    print(f"   {short(op[1]) or '(the first one)'}: exit {done.returncode}: {first_line(done)}")

print("\n## 4. Taking back what one turn did to files. The look at the start of the turn gives an ID, and jj restore uses it")
for colocated in (True, False):
    for commits in (False, True):
        repo = clone(f"turn-{colocated}-{commits}", colocated)
        (repo / "mine.txt").write_text("mine\n")
        (repo / "both.txt").write_text("before the turn\n")
        jj(repo, "describe", "-m", "my change")
        (repo / "open.txt").write_text("not recorded when the turn started\n")
        newest = operations(repo, 1)[0][0]
        start = jj(repo, "--no-integrate-operation", "op", "log", "-n1", "--no-graph", "-T", "id").stdout.strip()
        (repo / "both.txt").write_text("by the agent\n")
        (repo / "agent.txt").write_text("the agent's\n")
        if commits:
            jj(repo, "commit", "-m", "the agent's commit")
            (repo / "agent-2.txt").write_text("the agent's\n")
        (repo / "mine.txt").write_text("mine, while the agent worked\n")
        end = jj(repo, "--no-integrate-operation", "op", "log", "-n1", "--no-graph", "-T", "id").stdout.strip()
        turn = jj(repo, "--ignore-working-copy", f"--at-operation={end}", "diff", "--summary", "--from", f"at_operation({start}, @)", "--to", "@", ok=False)
        (repo / "after.txt").write_text("the person's, after the turn\n")
        back = jj(repo, "restore", "--from", f"at_operation({start}, @)", "--into", "@", "both.txt", "agent.txt", *(["agent-2.txt"] if commits else []), ok=False)
        files = disk(repo)
        print(f"   {'with   ' if colocated else 'without'} .git, the agent {'ran jj commit in the middle' if commits else 'only edited':27}: the turn changed {turn.stdout.split() or turn.stderr[:100]}; jj restore exit {back.returncode} {first_line(back)[:80] if back.returncode else ''}: "
              f"both.txt is {files['both.txt'].strip()!r}, the agent's files gone: {'agent.txt' not in files and 'agent-2.txt' not in files}, mine, open and after there: {files.get('mine.txt', '').strip() == 'mine, while the agent worked' and 'open.txt' in files and 'after.txt' in files}, versions: {len(ids(repo, 'divergent()', 'commit_id')) or 1}")
