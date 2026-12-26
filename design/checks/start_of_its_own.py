"""A sub-agent works in its copy. Meanwhile someone rewrites changes in the main folder. What happens in the copy?

    python3 start_of_its_own.py <jj program> <new empty folder>

Two starts are compared:
  shared: the copy starts from @-, as version 2.2 of the design had it.
  own:    if jj may still rewrite @-, the copy gets a change of its own to start from. It sits on the nearest
          change that jj doesn't rewrite, and it has the files of @-.
"""

import sys

from base import Lab, first_line

lab = Lab(sys.argv[1], sys.argv[2])
jj, read, git = lab.jj, lab.read, lab.git
print(lab.version())


def the_id(where, revset, field="change_id"):
    return read(where, "log", "--no-graph", "-r", revset, "-T", f'{field} ++ "\\n"').split()


def repository(name, colocated, remote=True):
    """main on the remote, then two finished changes that nobody pushed, then an edit in progress."""
    seed, bare, repo = lab.top / f"{name}-seed", lab.top / f"{name}.git", lab.top / name
    kind = "--colocate" if colocated else "--no-colocate"
    if remote:
        git(lab.top, "init", "-q", str(seed))
        (seed / "a.txt").write_text("a\n")
        git(seed, "add", ".")
        git(seed, "commit", "-q", "-m", "base")
        git(lab.top, "clone", "-q", "--bare", str(seed), str(bare))
        git(seed, "remote", "add", "origin", str(bare))
        jj(lab.top, "git", "clone", kind, str(bare), str(repo))
    else:
        jj(lab.top, "git", "init", kind, str(repo))
        (repo / "a.txt").write_text("a\n")
        jj(repo, "commit", "-m", "base")
    for file, text in (("one.txt", "one\n"), ("two.txt", "two\n")):
        (repo / file).write_text(text)
        jj(repo, "commit", "-m", f"add {file}")
    (repo / "two.txt").write_text("two, in progress\n")
    jj(repo, "status")
    return repo, seed


def copy_from(repo, start):
    """Returns the folder of the copy, and the change that nobody but the copy has, if there is one."""
    folder = repo.parent / f"{repo.name}-copy"
    jj(repo, "status")
    if start == "shared" or the_id(repo, "@- & immutable()"):
        jj(repo, "workspace", "add", "--name", "copy", "-r", "@-", str(folder))
        return folder, None
    finished = the_id(repo, "@-", "commit_id")[0]
    jj(repo, "workspace", "add", "--name", "copy", "-r", f"heads(::{finished} & immutable())", str(folder))
    jj(folder, "restore", "--from", finished)
    jj(folder, "new")
    return folder, the_id(folder, "@-")[0]


def someone_pushes(repo, seed):
    (seed / "theirs.txt").write_text("theirs\n")
    git(seed, "add", ".")
    git(seed, "commit", "-q", "-m", "theirs")
    git(seed, "push", "-q", "origin", "HEAD:main")
    jj(repo, "git", "fetch")


def squash(repo, seed):
    jj(repo, "squash")


def squash_deeper(repo, seed):
    jj(repo, "squash", "-u", "--into", "@--")


def reword(repo, seed):
    jj(repo, "describe", "-r", "@-", "-m", "add two.txt, with a better text")


def commit(repo, seed):
    jj(repo, "commit", "-m", "next")


def rebase(repo, seed):
    someone_pushes(repo, seed)
    jj(repo, "rebase", "-b", "@", "-o", "main@origin")


def edit_older(repo, seed):
    jj(repo, "edit", "@--")
    (repo / "one.txt").write_text("one, again\n")
    jj(repo, "status")


def absorb(repo, seed):
    jj(repo, "absorb")


def abandon(repo, seed):
    jj(repo, "abandon", "@-")


def fetch(repo, seed):
    someone_pushes(repo, seed)


COMMANDS = ((commit, "jj commit"), (fetch, "jj git fetch"), (reword, "jj describe -r @-"), (squash, "jj squash"), (squash_deeper, "jj squash --into @--"),
            (absorb, "jj absorb"), (rebase, "jj rebase -b @ -o main@origin"), (edit_older, "jj edit @--, then an edit"), (abandon, "jj abandon @-"))


def on_disk(folder):
    return {p.name: p.read_text() for p in sorted(folder.glob("*.txt"))}


for colocated in (True, False):
    for start in ("shared", "own"):
        print(f"\n## {'with' if colocated else 'without'} .git, start: {start}")
        for n, (command, label) in enumerate(COMMANDS):
            repo, seed = repository(f"{'c' if colocated else 'j'}-{start}-{n}", colocated)
            copy, own = copy_from(repo, start)
            (copy / "done.txt").write_text("done\n")
            jj(copy, "commit", "-m", "finished in the copy")
            (copy / "seen.txt").write_text("seen\n")
            jj(copy, "status")
            (copy / "late.txt").write_text("late\n")
            before = on_disk(copy)
            command(repo, seed)
            untouched = on_disk(copy) == before
            status = jj(copy, "status", ok=False)
            if not status.returncode:
                answer = f"jj works, files {'as before' if on_disk(copy) == before else 'CHANGED: ' + str(on_disk(copy))}"
            else:
                answer = first_line(status)[:44]
                jj(copy, "workspace", "update-stale", ok=False)
                now = on_disk(copy)
                answer += f"; after update-stale gone from disk: {sorted(set(before) - set(now)) or 'nothing'}"
                versions = [line.split() for line in read(copy, "log", "--no-graph", "-r", "copy@ | (divergent() ~ copy@)", "-T", 'change_id.short() ++ " " ++ commit_id.short() ++ " " ++ if(self.contained_in("copy@"), "here", "other") ++ "\\n"').splitlines()]
                mine = next(v for v in versions if v[2] == "here")
                others = [v[1] for v in versions if v[2] == "other" and v[0] == mine[0]]
                for other in others:
                    jj(copy, "squash", "-u", "--from", other, "--into", "@")
                again = on_disk(copy)
                same = {k: v for k, v in again.items() if k in ("done.txt", "seen.txt", "late.txt")} == {k: v for k, v in before.items() if k in ("done.txt", "seen.txt", "late.txt")}
                answer += f"; {len(others)} second version, after joining it all three files are back: {same}, conflict: {bool(the_id(copy, 'copy@ & conflicts()'))}"
            print(f"   {label:32} {answer}{'' if untouched else ' (the command changed files in the copy by itself)'}")

print("\n## The start of its own, one step further")
for colocated in (True, False):
    kind = "with .git" if colocated else "without .git"
    repo, seed = repository(f"{'c' if colocated else 'j'}-own-more", colocated)
    count = len(the_id(repo, "all()"))
    copy, own = copy_from(repo, "own")
    print(f"\n{kind}: files as in @-: {on_disk(copy) == {'a.txt': 'a' + chr(10), 'one.txt': 'one' + chr(10), 'two.txt': 'two' + chr(10)}}, its parent is main@origin: {the_id(repo, own + '-') == the_id(repo, 'main@origin')}, "
          f"more changes in the repository: {len(the_id(repo, 'all()')) - count}")
    (copy / "done.txt").write_text("done\n")
    jj(copy, "commit", "-m", "finished in the copy")
    done = the_id(copy, "@-")[0]
    push = jj(copy, "git", "push", "--dry-run", "--change", done, ok=False)
    print("   jj git push of the finished change:", " ".join(push.stderr.split())[:150])
    base = the_id(repo, "@-")[0]
    jj(repo, "squash")
    jj(repo, "rebase", "-s", done, "-o", base)
    print("   after the person's jj squash, jj rebase -s <the finished change> -o <the person's change>:",
          "conflict" if the_id(repo, f"{done} & conflicts()") else "no conflict,", "its files:", read(repo, "file", "list", "-r", done).split(), "two.txt:", read(repo, "file", "show", "-r", done, "two.txt").strip())
    print("   the copy after that:", first_line(jj(copy, "status", ok=False)))
    left = the_id(repo, f"{own} & visible_heads()")
    jj(repo, "abandon", own)
    print("   the start is alone then:", bool(left), "and jj abandon removes it:", not the_id(repo, f"present({own})"))

    repo, seed = repository(f"{'c' if colocated else 'j'}-own-nothing", colocated)
    count = len(the_id(repo, "all()"))
    copy, own = copy_from(repo, "own")
    jj(repo, "workspace", "remove", "copy")
    jj(repo, "abandon", own)
    print(f"   nothing was made in it, removed, and the start abandoned: {len(the_id(repo, 'all()')) - count} more changes than before, folder there: {copy.exists()}")

    repo, seed = repository(f"{'c' if colocated else 'j'}-own-local", colocated, remote=False)
    copy, own = copy_from(repo, "own")
    print(f"   without a remote: files as in @-: {sorted(on_disk(copy))}, the start's parent is the empty first commit: {the_id(repo, own + '- & root()') != []}")
    jj(repo, "squash")
    print("   and after jj squash in the main folder:", first_line(jj(copy, "status")) or "jj works")

    repo, seed = repository(f"{'c' if colocated else 'j'}-own-pushed", colocated)
    jj(repo, "bookmark", "set", "main", "-r", "@-")
    jj(repo, "git", "push", "--bookmark", "main")
    copy, own = copy_from(repo, "own")
    print("   when @- is pushed to main already, a start of its own is made:", own is not None)

    repo, seed = repository(f"{'c' if colocated else 'j'}-own-conflict", colocated)
    (seed / "one.txt").write_text("another one\n")
    someone_pushes(repo, seed)
    jj(repo, "rebase", "-b", "@", "-o", "main@origin")
    copy, own = copy_from(repo, "own")
    print("   a conflict below @-: the start has it too:", bool(the_id(repo, f"{own} & conflicts()")), "and @- has it:", bool(the_id(repo, "@- & conflicts()")))
