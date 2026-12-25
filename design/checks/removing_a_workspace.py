"""What do steps 3 to 9 of "Removing a workspace" keep, what can still be lost, and does jj clean up after itself?

    python3 removing_a_workspace.py <jj program> <new empty folder>

It builds small throwaway repositories in that folder, with their own jj settings, and prints one line per case.
"""

import os
import subprocess
import sys
from pathlib import Path

JJ, LAB = sys.argv[1], Path(sys.argv[2])
LAB.mkdir(parents=True)
(LAB / "jj.toml").write_text('user.name = "Test"\nuser.email = "test@example.com"\n')
(LAB / "gitconfig").write_text("[user]\nname = Test\nemail = test@example.com\n[init]\ndefaultBranch = main\n")
ENV = {"PATH": os.environ["PATH"], "HOME": str(LAB), "JJ_CONFIG": str(LAB / "jj.toml"), "XDG_CONFIG_HOME": str(LAB / "xdg"),
       "GIT_CONFIG_GLOBAL": str(LAB / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1"}


def run(folder, *command):
    p = subprocess.run(command, cwd=folder, env=ENV, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def jj(folder, *args):
    return run(folder, JJ, "--no-pager", "--color=never", *args)


def ok(result):
    assert result[0] == 0, result
    return result[1]


def read(folder, *args):
    return ok(jj(folder, "--ignore-working-copy", "--at-operation=@", *args))


def leftovers(folder):
    """Files on disk that jj has not recorded in the workspace's own change."""
    recorded = set(read(folder, "file", "list").splitlines())
    disk = set()
    for top, dirs, files in os.walk(folder):
        here = Path(top)
        if here == folder:
            dirs[:] = [d for d in dirs if d not in (".jj", ".git")]
            files = [f for f in files if f != ".git"]
        disk |= {str((here / f).relative_to(folder)) for f in files}
        disk |= {str((here / d).relative_to(folder)) for d in dirs if (here / d).is_symlink()}
    return sorted(disk - recorded)


def made_in(main, name, start):
    """Every change made in the workspace: between its start and its current change, and what its own operations left elsewhere."""
    operations = [line.split() for line in read(main, "op", "log", "--no-graph", "-T", 'id ++ " " ++ workspace_name ++ "\\n"').splitlines()]
    left = [f"(at_operation({o[0]}, all()) ~ at_operation({o[0]}-, all()))" for o in operations if o[1:] == [f"{name}@"]]
    seen = set(read(main, "log", "--no-graph", "-r", " | ".join([f"({start}..{name}@)", *left]), "-T", 'change_id ++ "\\n"').split())
    work = "" if not seen else read(main, "log", "--no-graph", "-r", f'({" | ".join(f"present({c})" for c in sorted(seen))}) ~ (empty() & description(exact:""))', "-T", 'change_id.short(4) ++ "\\n"')
    return sorted(work.split())


def remove(main, folder, name, start, told=True, late=None):
    """Steps 3 to 9 of the design. told: the person is given the ID of every change made in it. Returns what happened."""
    code, out, err = jj(folder, "status")
    if code:
        return "kept at step 3: " + err.splitlines()[0]
    if any(line.startswith("? ") for line in out.splitlines()) or "Refused to snapshot" in err:
        return "kept at step 4: jj lists a file it did not record"
    left = leftovers(folder)
    if left:
        return f"kept at step 5: not recorded: {left[0]}" + (f" and {len(left) - 1} more" if len(left) > 1 else "")
    if ok(jj(folder, "sparse", "list")).split() != ["."]:
        return "kept at step 6: a limited checkout"
    work = made_in(main, name, start)
    if work and not told:
        return f"kept at step 7: nobody was told about {' and '.join(work)}"
    if late:
        late()
    code, out, err = jj(main, "workspace", "remove", name)
    if code:
        return "kept at step 8: " + err.splitlines()[0].replace(str(LAB), "<lab>")
    gone = not folder.exists() and name not in ok(jj(main, "workspace", "list"))
    return f"removed, {'folder and name are gone' if gone else 'SOMETHING IS LEFT'}" + (f", work is in {' and '.join(work)}" if work else ", there was no work")


def repository(kind):
    main = LAB / kind
    main.mkdir()
    ok(jj(main, "git", "init", "--colocate" if kind == "colocated" else "--no-colocate"))
    (main / ".gitignore").write_text("ignored.txt\n")
    (main / "a.txt").write_text("a\n")
    ok(jj(main, "commit", "-m", "base"))
    return main


def workspace(main, name):
    folder = main.parent / f"{main.name}-{name}"
    start = ok(jj(main, "log", "--no-graph", "-r", 'description("base\\n")', "-T", "commit_id"))
    ok(jj(main, "workspace", "add", "--name", name, "-r", start, str(folder)))
    return folder, start


def finished(folder, tool="jj"):
    (folder / "work.txt").write_text(f"{folder.name}\n")
    if tool == "git":
        ok(run(folder, "git", "add", "work.txt"))
    ok(run(folder, "git", "commit", "-q", "-m", "finished") if tool == "git" else jj(folder, "commit", "-m", "finished"))


def case(title, answer):
    print(f"   {title:<62} {answer}")


print(ok(run(LAB, JJ, "--version")).strip())
for kind in ("colocated", "jj only"):
    main = repository(kind)
    print(f"\n{kind}: a new workspace has a .git file: {(workspace(main, 'probe')[0] / '.git').exists()}")

    w, start = workspace(main, "clean")
    case("nothing was done in it", remove(main, w, "clean", start))

    w, start = workspace(main, "edited")
    (w / "work.txt").write_text("work\n")
    case("asked from the main folder, before anything is recorded", "empty: " + ok(jj(main, "log", "--no-graph", "-r", "edited@", "-T", "empty")))
    answer = remove(main, w, "edited", start)
    found = ok(jj(main, "log", "--no-graph", "-r", 'files("work.txt")', "-T", "change_id.short(4)"))
    case("a new file", f"{answer}, found again afterwards: {bool(found) and answer.endswith(found)}")

    for tool in ("jj", "git") if kind == "colocated" else ("jj",):
        name = f"finished-{tool}"
        w, start = workspace(main, name)
        finished(w, tool)
        case(f"work finished with {tool} commit, and the person wasn't told", remove(main, w, name, start, told=False))
        case("   what the workspace's own change says", "empty: " + read(main, "log", "--no-graph", "-r", f"{name}@", "-T", "empty"))
        answer = remove(main, w, name, start)
        there = read(main, "file", "show", "-r", answer.rsplit(" ", 1)[1], "work.txt").strip() == w.name
        case("   the same, and the person gets its ID", f"{answer}, found again afterwards: {there}")

    w, start = workspace(main, "went-back")
    finished(w)
    ok(jj(w, "new", start))
    case("work finished, then jj new <the start>", remove(main, w, "went-back", start, told=False))
    case("   what the workspace's own change says", f"empty: {read(main, 'log', '--no-graph', '-r', 'went-back@', '-T', 'empty')}, on the start: {read(main, 'log', '--no-graph', '-r', 'went-back@-', '-T', 'commit_id') == start}")

    w, start = workspace(main, "waiting")
    (main / "mine.txt").write_text("mine\n")
    ok(jj(main, "commit", "-m", "the person's own"))
    case("the person finished something in the main folder meanwhile", remove(main, w, "waiting", start, told=False))

    w, start = workspace(main, "ignored")
    (w / "ignored.txt").write_text("notes\n")
    case("an ignored file", remove(main, w, "ignored", start))

    w, start = workspace(main, "large")
    (w / "large.bin").write_bytes(b"x" * (1024 * 1024 + 1))
    case("a file over 1 MiB", remove(main, w, "large", start))

    w, start = workspace(main, "untracked")
    ok(jj(w, "config", "set", "--workspace", "snapshot.auto-track", "none()"))
    (w / "new.txt").write_text("new\n")
    case("a new file, with automatic tracking off", remove(main, w, "untracked", start))

    w, start = workspace(main, "stale")
    (w / "mine.txt").write_text("mine\n")
    ok(jj(w, "status"))
    ok(jj(main, "describe", "-r", "stale@", "-m", "same content"))
    ok(jj(main, "restore", "--from", "root()", "--into", "stale@", "a.txt"))
    (w / "late.txt").write_text("late\n")
    case("another workspace changed its change", remove(main, w, "stale", start))

    w, start = workspace(main, "sparse")
    ok(jj(w, "sparse", "set", "--clear", "--add", "a.txt"))
    case("a limited checkout", remove(main, w, "sparse", start))

    w, start = workspace(main, "nested-git")
    (w / "clone").mkdir()
    ok(run(w / "clone", "git", "init", "-q"))
    (w / "clone" / "x.txt").write_text("x\n")
    case("someone cloned a git repository into it", remove(main, w, "nested-git", start))

    w, start = workspace(main, "nested-jj")
    (w / "clone").mkdir()
    ok(jj(w / "clone", "git", "init", "--no-colocate"))
    (w / "clone" / "x.txt").write_text("x\n")
    case("someone made a jj repository in it", remove(main, w, "nested-jj", start))

    w, start = workspace(main, "late-edit")
    answer = remove(main, w, "late-edit", start, late=lambda: (w / "late-edit.txt").write_text("late\n"))
    found = ok(jj(main, "log", "--no-graph", "-r", 'files("late-edit.txt")', "-T", "change_id.short(4)"))
    case("an edit between the last check and the removal", f"{answer}; jj recorded the edit in: {found or 'nothing'}")

    w, start = workspace(main, "late-ignored")
    answer = remove(main, w, "late-ignored", start, late=lambda: (w / "ignored.txt").write_text("late\n"))
    case("an ignored file between the last check and the removal", f"{answer}; that file is lost: {not (w / 'ignored.txt').exists()}")

    code, _, err = jj(main, "workspace", "add", "--name", "clean", "-r", start, str(main.parent / f"{main.name}-clean"))
    case("the same name and folder again", "works" if code == 0 else "fails: " + err.splitlines()[0].replace(str(LAB), "<lab>"))

    def again(name, folder):
        code, _, err = jj(main, "workspace", "add", "--name", name, "-r", start, str(folder))
        return "works" if code == 0 else "fails: " + " ".join(err.split()).split("fatal: ")[-1].replace(str(LAB), "<lab>")[:90]

    w, start = workspace(main, "by-hand")
    run(LAB, "rm", "-r", str(w))
    ok(jj(main, "workspace", "forget", "by-hand"))
    case("the folder deleted by hand first, then forgotten, then again", again("by-hand", w))
    if kind == "colocated":
        run(LAB, "rm", "-rf", str(w))
        jj(main, "workspace", "forget", "by-hand")
        case("   a new name with that folder", again("by-hand-2", w))
        run(LAB, "rm", "-rf", str(w))
        jj(main, "workspace", "forget", "by-hand-2")
        case("   that name with another folder", again("by-hand", main.parent / f"{main.name}-elsewhere"))
        run(main, "git", "worktree", "remove", str(w))
        case("   a new name with that folder, after git worktree remove <it>", again("by-hand-3", w))
