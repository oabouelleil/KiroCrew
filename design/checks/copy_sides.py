"""A sub-agent's copy, four ways. What can the agent do to the person's change, and what can the person do to the copy?

    python3 copy_sides.py <jj program> <new empty folder>

  shared         the copy starts from @-, as version 2.2 of the design had it
  shared, lock   the same, and jj in the copy treats @- as immutable
  own            the copy starts from a change of its own with the files of @-
  own, lock      the same, and jj in the copy treats that start as immutable
"""

import sys

from base import Lab, first_line

lab = Lab(sys.argv[1], sys.argv[2])
top, jj, git, read = lab.top, lab.jj, lab.git, lab.read
KINDS = ("shared", "shared, lock", "own", "own, lock")
print(lab.version())


def ids(where, revset, field="change_id"):
    return read(where, "log", "--no-graph", "-r", revset, "-T", f'{field} ++ "\\n"').split()


def on_disk(folder):
    return {p.name: p.read_text() for p in sorted(folder.glob("*.txt"))}


def repository(name, colocated):
    seed, bare, repo = top / f"{name}-seed", top / f"{name}.git", top / name
    git(top, "init", "-q", str(seed))
    (seed / "a.txt").write_text("a\n")
    git(seed, "add", ".")
    git(seed, "commit", "-q", "-m", "base")
    git(top, "clone", "-q", "--bare", str(seed), str(bare))
    git(seed, "remote", "add", "origin", str(bare))
    jj(top, "git", "clone", "--colocate" if colocated else "--no-colocate", str(bare), str(repo))
    for file in ("one.txt", "two.txt"):
        (repo / file).write_text(f"{file[:3]}\n")
        jj(repo, "commit", "-m", f"the person's {file}")
    (repo / "two.txt").write_text("two, in progress\n")
    jj(repo, "status")
    return repo, seed


def copy_of(repo, kind):
    folder = repo.with_name(repo.name + "-copy")
    start = ids(repo, "@-")[0]
    if kind.startswith("own"):
        before = read(repo, "op", "log", "-n1", "--no-graph", "-T", "id")
        jj(repo, "new", "--no-edit", "-m", "The start of a copy", f"heads(::{start} & immutable())")
        own = ids(repo, f"all() ~ at_operation({before}, all()) ~ @")[0]
        jj(repo, "restore", "--from", start, "--into", own)
        start = own
    jj(repo, "workspace", "add", "--name", "copy", "-r", start, str(folder))
    if kind.endswith("lock"):
        jj(folder, "config", "set", "--workspace", 'revset-aliases."immutable_heads()"', f"(builtin_immutable_heads()) | change_id({start})")
    return folder, start


def fetch(repo, seed):
    (seed / "theirs.txt").write_text("theirs\n")
    git(seed, "add", ".")
    git(seed, "commit", "-q", "-m", "theirs")
    git(seed, "push", "-q", "origin", "HEAD:main")
    jj(repo, "git", "fetch")


def absorb(copy, seed):
    (copy / "two.txt").write_text("two, by the agent\n")
    return jj(copy, "absorb", ok=False)


def edit(copy, seed):
    done = jj(copy, "edit", "@-", ok=False)
    (copy / "two.txt").write_text("two, by the agent\n")
    jj(copy, "status", ok=False)
    return done


def rebase(copy, seed):
    fetch(copy, seed)
    return jj(copy, "rebase", "-b", "@", "-d", "trunk()", ok=False)


AGENT = {"jj squash -u": lambda c, s: jj(c, "squash", "-u", ok=False), "jj absorb": absorb, "jj describe @- -m": lambda c, s: jj(c, "describe", "@-", "-m", "x", ok=False),
         "jj abandon @-": lambda c, s: jj(c, "abandon", "@-", ok=False), "jj edit @-, an edit": edit, "jj rebase -b @ -d trunk()": rebase,
         "jj commit -m, jj squash -u": lambda c, s: (jj(c, "commit", "-m", "the agent's"), (c / "fix.txt").write_text("fix\n"), jj(c, "squash", "-u", ok=False))[2]}

number = 0
for colocated in (True, False):
    for kind in KINDS:
        print(f"\n## {'with' if colocated else 'without'} .git, {kind}: the agent works in the copy")
        for label, command in AGENT.items():
            number += 1
            repo, seed = repository(f"a{number}", colocated)
            copy, start = copy_of(repo, kind)
            (copy / "agent.txt").write_text("the agent's\n")
            (repo / "newest.txt").write_text("not recorded yet\n")
            mine, disk = ids(repo, "main@origin..default@-", "commit_id") if "rebase" not in label else ids(repo, "main..default@-", "commit_id"), on_disk(repo)
            done = command(copy, seed)
            now = ids(repo, "main..default@-", "commit_id")
            status = jj(repo, "status", ok=False)
            their = "STALE" if "stale" in status.stderr else "files as before" if on_disk(repo) == disk else "FILES CHANGED"
            agents = "agent.txt" in read(copy, "file", "list", "-r", "copy@")
            print(f"   {label:28} exit {done.returncode}{': ' + first_line(done)[:52] if done.returncode else '':54} the person's changes: {'as before' if now == mine else 'CHANGED'}, their folder: {their}; the start: {'as before' if ids(repo, f'present({start})') and 'agent.txt' not in read(repo, 'file', 'list', '-r', start) and ids(repo, f'{start} & description(exact:x)') == [] and 'by the agent' not in read(repo, 'file', 'show', '-r', start, 'two.txt') else 'changed or gone'}")

print("\n## The person runs jj squash in the main folder. What recording the copy after each turn adds")
for colocated in (True, False):
    for kind in KINDS:
        for when in ("between two turns, nothing recorded since the edit", "between two turns, the copy was recorded after the turn", "in the middle of the next turn, the copy was recorded after the last one"):
            number += 1
            repo, seed = repository(f"p{number}", colocated)
            copy, start = copy_of(repo, kind)
            (copy / "agent.txt").write_text("the agent's\n")
            if "was recorded" in when:
                jj(copy, "status")
            if "middle" in when:
                (copy / "agent.txt").write_text("the agent's, newer\n")
                (copy / "next.txt").write_text("next\n")
            before = on_disk(copy)
            squash = jj(repo, "squash", ok=False)
            status = jj(copy, "status", ok=False)
            text = "goes on" if not status.returncode else "STALE"
            if status.returncode:
                jj(copy, "workspace", "update-stale", ok=False)
                after = on_disk(copy)
                gone = [name for name in before if after.get(name) != before[name] and name in ("agent.txt", "next.txt")]
                text += f"; after update-stale not on disk as they were: {', '.join(gone) or 'nothing'}; versions of the copy's change: {len(ids(copy, 'divergent()', 'commit_id')) or 1}"
            print(f"   {'with   ' if colocated else 'without'} .git, {kind:13} {when:72} jj squash exit {squash.returncode}; the copy: {text}")

print("\n## The lock, looked at closer")
for colocated in (True, False):
    number += 1
    repo, seed = repository(f"l{number}", colocated)
    settings = lambda: sorted(str(p.relative_to(top / "xdg")) for p in (top / "xdg").rglob("*") if p.is_file())
    before = settings()
    copy, start = copy_of(repo, "own, lock")
    made = [p for p in settings() if p not in before]
    jj(repo, "workspace", "remove", "copy")
    left = [p for p in settings() if p not in before]
    hide = lambda paths: ["/".join(part if len(part) < 16 else "<id>" for part in p.split("/")) for p in paths]
    print(f"   {'with' if colocated else 'without'} .git: files it makes in the person's settings folder: {hide(made)}; still there after jj workspace remove: {hide(left)}")

print("\n## Handing the work over, with a start of its own")
for colocated in (True, False):
    for story in ("finished on top of the start", "folded into the start", "both"):
        for person in ("did nothing", "ran jj squash"):
            number += 1
            repo, seed = repository(f"h{number}", colocated)
            copy, start = copy_of(repo, "own")
            original = ids(repo, start, "commit_id")[0]
            (copy / "agent.txt").write_text("the agent's\n")
            if story != "finished on top of the start":
                jj(copy, "squash", "-u")
            if story != "folded into the start":
                (copy / "more.txt").write_text("more\n")
                jj(copy, "commit", "-m", "the agent's change")
            if person == "ran jj squash":
                jj(repo, "squash")
            changed = ids(repo, start, "commit_id")[0] != original
            if changed:
                jj(repo, "restore", "--from", original, "--into", start, "--restore-descendants")
            again = read(repo, "diff", "--from", original, "--to", start, "--summary").strip()
            made = ids(repo, f"({start}..copy@) ~ empty()")
            jj(copy, "status", ok=False)
            for change in ids(repo, f"roots({start}..copy@ ~ empty())"):
                jj(repo, "rebase", "-s", change, "-o", "default@-")
            tips = ids(repo, f"heads(({' | '.join(made)}))")
            files = [sorted(set(read(repo, "diff", "-r", change, "--name-only").split())) for change in made]
            print(f"   {'with   ' if colocated else 'without'} .git, {story:29} the person {person:14} start changed: {str(changed):5} put back: {again or 'yes':4} handed over: {files}, conflict: {bool(ids(repo, '(' + ' | '.join(made) + ') & conflicts()'))}, "
                  f"files of the last one: {read(repo, 'file', 'list', '-r', tips[0]).split() if tips else '-'}")
