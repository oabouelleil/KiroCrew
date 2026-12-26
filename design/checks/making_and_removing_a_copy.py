#!/usr/bin/env python3
"""Making a separate copy and removing it, as one procedure. Does it hold, also when it stops at any moment?

    python3 making_and_removing_a_copy.py <jj program> <new empty folder>
    python3 making_and_removing_a_copy.py <jj program> <new empty folder> <stop_at program>

The first form runs the ordinary cases. The second one runs the stops: it kills the running command right before each of its
changes to the disk, and also ends Kiro Crew itself between two steps. Then Kiro Crew starts again, and everything has to be
as if nothing had happened. That form takes a few minutes, and needs Linux on x86-64:

    cc -O2 -o stop_at stop_at.c

Everything goes into the new folder, with jj and git settings of its own. Delete it afterwards.
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

JJ, LAB = str(Path(sys.argv[1]).resolve()), Path(sys.argv[2]).resolve()
STOP_AT = str(Path(sys.argv[3]).resolve()) if len(sys.argv) > 3 else None
LAB.mkdir(parents=True)
(LAB / "jj.toml").write_text('user.name = "Test"\nuser.email = "test@example.com"\n')
(LAB / "gitconfig").write_text("[user]\nname = Test\nemail = test@example.com\n[init]\ndefaultBranch = main\n")
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "HOME": str(LAB), "JJ_CONFIG": str(LAB / "jj.toml"), "XDG_CONFIG_HOME": str(LAB / "xdg"),
       "GIT_CONFIG_GLOBAL": str(LAB / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1"}
LEAVE_NEW_FILES = "--config=snapshot.auto-track='none()'"


class Stopped(Exception):
    """Kiro Crew ends here, and so does the command that it was running."""


def run(folder, *command):
    p = subprocess.run([str(c) for c in command], cwd=folder, env=ENV, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def jj(folder, *args):
    return run(folder, JJ, "--no-pager", "--color=never", *args)


def ok(result):
    assert result[0] == 0, result
    return result[1]


def read(folder, *args):
    return ok(jj(folder, "--ignore-working-copy", "--at-operation=@", *args))


def ids(folder, revset, field="change_id"):
    return read(folder, "log", "--no-graph", "-r", revset, "-T", f'{field} ++ "\\n"').split()


def newest_operation(folder):
    return read(folder, "op", "log", "--no-graph", "-n", "1", "-T", "id")


def quoted(name):
    return json.dumps(name)


def plain(name):
    """jj puts a name in quotes unless it's a plain one."""
    return json.loads(name) if name.startswith('"') else name


def identity(folder):
    """None if nothing is there. A new folder at the same place has another number."""
    try:
        s = os.lstat(folder)
    except FileNotFoundError:
        return None
    return [s.st_dev, s.st_ino]


def on_disk(folder):
    """Every file and link in the folder, with its size, time and number. Not jj's and git's own."""
    rows = {}
    for top, dirs, files in os.walk(folder):
        here = Path(top)
        if here == folder:
            dirs[:] = [d for d in dirs if d not in (".jj", ".git")]
            files = [f for f in files if f != ".git"]
        for f in files + [d for d in dirs if (here / d).is_symlink()]:
            s = os.lstat(here / f)
            rows[str((here / f).relative_to(folder))] = [s.st_size, s.st_mtime_ns, s.st_ino]
    return rows


def started(pid):
    """When that process began, or None if there's no such process."""
    try:
        state, *rest = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    except OSError:
        return None
    return None if state == "Z" else rest[18]


class KiroCrew:
    """The steps of the design. All that it knows after a new start is in its file of records."""

    def __init__(self, main, stop=(None, 0), records="records.json"):
        self.main, self.stop, self.file = main, stop, main.parent / records
        self.records = json.loads(self.file.read_text()) if self.file.exists() else {}
        self.with_git, self.said = (main / ".git").exists(), []

    def save(self):
        new = self.file.with_suffix(".new")
        new.write_text(json.dumps(self.records))
        new.replace(self.file)

    def point(self, label):
        """Between two steps. In a test, Kiro Crew can end here."""
        if self.stop == (label, 0):
            raise Stopped(label)

    def do(self, label, name, folder, *args, program=None):
        """One command that writes. Its process is in the record while it runs, because it can outlive Kiro Crew."""
        command = list(program or [JJ, "--no-pager", "--color=never"]) + [str(a) for a in args]
        in_a_test = self.stop[0] == label and self.stop[1]
        if in_a_test and in_a_test != "pause":
            command = [STOP_AT, str(self.stop[1]), "-", *command]
        p = subprocess.Popen(command, cwd=folder, env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if in_a_test == "pause":
            p.send_signal(signal.SIGSTOP)
        self.records[name]["runs"] = [p.pid, started(p.pid)]
        self.save()
        if in_a_test == "pause":
            raise Stopped(p)
        out, err = p.communicate()
        if in_a_test and p.returncode == 137:
            raise Stopped(label)
        del self.records[name]["runs"]
        self.save()
        return p.returncode, out, err

    # --- making ---------------------------------------------------------------------------------------------------------

    def make(self, title, start):
        """The name of the new workspace. Or None, and the reason is in self.said."""
        self.clean_up()
        folder, name = self.main.parent / f"{self.main.name}-wt-{title}", f"{title}-{os.urandom(3).hex()}"
        if identity(folder) or self.gits_entry(folder):
            self.said.append("not made: something is at that place already")
            return None
        record = self.records[name] = {"state": "making", "title": title, "folder": str(folder), "told": []}
        self.save()
        self.point("record written")
        folder.mkdir()
        self.point("folder made")
        record["identity"] = identity(folder)
        self.save()
        self.point("identity written")
        # A limited checkout of the person's counts for the copy too.
        record["sparse"] = ok(jj(self.main, "--ignore-working-copy", "sparse", "list")).splitlines()

        # The only command in the main folder. It writes no files yet, so jj's lock on git's data is short.
        code, _, err = self.do("jj workspace add", name, self.main, LEAVE_NEW_FILES, "workspace", "add", "--name", name, "-r", f"heads(::({start}) & immutable())",
                               "--sparse-patterns", "empty", "--colocate" if self.with_git else "--no-colocate", folder)
        if code:
            return self.not_made(name, err.splitlines()[0])
        self.point("workspace added")
        if ids(self.main, f"({start}) & mutable()"):
            # The person may still rewrite that change, and jj would do the same to a copy that sits on it. So the copy gets a start of its own.
            record["own start"] = ids(folder, "@")[0]
            self.save()
            self.point("own start noted")
            ok(self.do("jj restore", name, folder, "restore", "--from", start))
            self.point("own start filled")
            # "private:" and "wip:" are the words from jj's own help for git.private-commits. Whoever has set that can't push such a change by mistake.
            ok(self.do("jj commit", name, folder, "commit", "-m", f'private: start of the separate copy "{title}"'))
        else:
            ok(self.do("jj new <start>", name, folder, "new", start))
        self.point("current change made")
        some = ["set", "--clear", *(word for path in record["sparse"] for word in ("--add", path))]
        ok(self.do("jj sparse reset", name, folder, "sparse", *(["reset"] if record["sparse"] == ["."] else some)))
        self.point("files written")

        code, out, _ = jj(folder, "status")
        if code or not out.startswith("The working copy has no changes.") or self.own_name(folder) != name or set(on_disk(folder)) != self.recorded(name, folder):
            return self.not_made(name, "jj said yes, but the copy isn't right")
        record.update(state="made", start=ids(folder, "@-", "commit_id")[0], before=newest_operation(folder), seen=newest_operation(folder))
        self.save()
        return name

    def recorded(self, name, folder):
        """The files that belong in this folder. A git submodule is on jj's list too, and on the disk it's an empty folder."""
        def inside(path):
            return any(top == "." or path == top or path.startswith(top + "/") for top in self.records[name]["sparse"])
        return {f for f in read(folder, "file", "list").splitlines() if inside(f) and ((folder / f).is_symlink() or not (folder / f).is_dir())}

    def not_made(self, name, why):
        self.said.append("not made: " + why)
        self.undo_making(name)

    def undo_making(self, name):
        """Takes back what this one try made. Nobody was let in yet."""
        record = self.records[name]
        folder = Path(record["folder"])
        if name in self.names():
            code, _, err = self.do("undo", name, self.main, LEAVE_NEW_FILES, "workspace", "forget", name)
            if code:
                return self.say(err)
        if not self.drop_own_start(name):
            return False
        if "identity" in record and identity(folder) == record["identity"]:
            shutil.rmtree(folder)
        elif "identity" not in record and folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
        entry = self.gits_entry(folder)
        if entry and not identity(folder):
            for words in (("unlock",), ("remove", "-f", "-f")):
                code, _, err = run(self.main, "git", "worktree", *words, folder)
            if self.gits_entry(folder) and (entry / "commondir").exists() and not (entry / "commondir").read_text():
                shutil.rmtree(entry)  # git stopped while it wrote this entry. Until it's gone, "git branch" fails in the whole repository.
            elif self.gits_entry(folder):
                return self.say(err)
        del self.records[name]
        self.save()
        return True

    def turn_ended(self, name):
        """After each turn in a copy: record its files, and note jj's newest operation."""
        folder = Path(self.records[name]["folder"])
        jj(folder, "status")
        self.records[name]["seen"] = newest_operation(folder)
        self.save()

    # --- removing -------------------------------------------------------------------------------------------------------

    def tell(self, name, changes):
        """The person, or the agent that asked, gets these IDs. That's noted, so that nobody is asked twice."""
        self.records[name]["told"] += changes
        self.save()

    def remove(self, name, meanwhile=None, late=None):
        """One line that says what happened."""
        self.clean_up()
        record = self.records[name]
        folder = Path(record["folder"])
        if record["state"] == "removed":
            return "removed"
        if record["state"] != "made":
            return "kept at step 1: the last try isn't cleared yet"
        if not identity(folder):
            return self.folder_is_gone(name)
        if identity(folder) != record["identity"]:
            return "kept at step 1: another folder is there now"
        if self.own_name(folder) != name:
            return f"kept at step 1: jj has another name for this folder: {self.own_name(folder) or 'none'}"
        # Step 2, whether a chat or another program of Kiro Crew's uses it, isn't in this script.
        away = folder.with_name(f"{folder.name}.removed-{name[-6:]}")
        record.update(state="removing", away=str(away))
        self.save()
        self.point("removal noted")
        folder.rename(away)
        self.point("folder renamed")
        if meanwhile:
            meanwhile(away)
        why = self.checks(name, away, late)
        if why:
            return f"kept at {why}" if self.put_back(name) else f"kept at {why}, under its new name: something else is at the old place"
        self.point("checks passed")
        return "removed" if self.finish_removing(name) else "not finished: " + self.said[-1]

    def checks(self, name, folder, late):
        """Steps 4 to 9, in the renamed folder. Whatever isn't a clear yes is a no."""
        record = self.records[name]
        code, out, err = self.do("jj status", name, folder, "status")
        if code or out.startswith("No working copy"):
            return "step 4: " + (err or out).splitlines()[0]
        if any(line.startswith("? ") for line in out.splitlines()) or "Refused to snapshot" in err:
            return "step 5: jj lists a file that it didn't record"
        rows = on_disk(folder)
        left = sorted(set(rows) - self.recorded(name, folder))
        if left:
            return f"step 6: not recorded: {left[0]}" + (f" and {len(left) - 1} more" if len(left) > 1 else "")
        if ok(jj(folder, "sparse", "list")).splitlines() != record["sparse"]:
            return "step 7: someone limited its checkout"
        work = self.made_in(name, folder)
        if work is None:
            return "step 8: jj's list of operations can't tell"
        unknown = [w for w in work if w not in record["told"]]
        if unknown:
            return f"step 8: nobody was told about {' and '.join(w[:4] for w in unknown)}"
        record["rows"] = rows
        self.save()
        if late:
            late(folder)
        if self.own_name(folder) != name:
            return "step 9: jj has another name for this folder now"
        return ""

    def made_in(self, name, where):
        """The changes made in it that are still there, and that no remote and no tag has. None if jj's list can't tell."""
        record = self.records[name]
        rows = [r.split("\t") for r in read(where, "op", "log", "--no-graph", "-T", 'id ++ "\\t" ++ parents.map(|p| p.id()).join(" ") ++ "\\t" ++ workspace_name ++ "\\n"').splitlines()]
        known = [r[0] for r in rows]
        if record["before"] not in known or record["seen"] not in known or any(not who for _, _, who in rows[:known.index(record["before"])]):
            return None
        own = [(this, parents.split()) for this, parents, who in rows[:known.index(record["before"])] if who in (f"{name}@", f"{quoted(name)}@")]
        elsewhere = "::(remote_bookmarks() | remote_tags() | tags())"
        others = " | ".join(f"::{quoted(n)}@" for n in self.names() if n != name) or "none()"
        made = set()
        for i in range(0, len(own), 100):
            new = " | ".join(f"(at_operation({this}, all()) ~ ({' | '.join(f'at_operation({p}, all())' for p in parents)}))" for this, parents in own[i:i + 100])
            made |= set(ids(where, f"({new}) ~ {elsewhere}"))
        place = f"({record['start']}..{quoted(name)}@ ~ ({others}) ~ at_operation({record['before']}, all()))"
        found = " | ".join([place, *(f"change_id({c})" for c in sorted(made))])
        return sorted(set(ids(where, f'({found}) ~ (empty() & description(exact:"")) ~ {elsewhere}')))

    def put_back(self, name):
        record = self.records[name]
        if identity(record["folder"]):
            return False
        Path(record["away"]).rename(record["folder"])
        self.is_made(record)
        return True

    def is_made(self, record):
        record["state"] = "made"
        for key in ("away", "rows"):
            record.pop(key, None)
        self.save()

    def finish_removing(self, name):
        """Step 10: the name, git's entry and the start of its own go. The folder waits for a day under its new name."""
        record = self.records[name]
        if name in self.names():
            if ids(self.main, f'{quoted(name)}@ ~ empty() & description(exact:"")'):
                code, _, err = self.do("jj describe", name, record["away"], "describe", "-m", f'wip: left in the separate copy "{record["title"]}"')
                if code:
                    return self.say(err)
            code, _, err = self.do("jj workspace forget", name, record["away"], "workspace", "forget", name)
            if code:
                return self.say(err)
        self.point("name forgotten")
        if not self.drop_gits_entry(name):
            return False
        self.point("git's entry dropped")
        if not self.drop_own_start(name):
            return False
        self.point("own start dropped")
        record["state"] = "removed"
        self.save()
        return True

    def drop_gits_entry(self, name):
        folder = self.records[name]["folder"]
        if self.gits_entry(folder) and not identity(folder):
            code, _, err = self.do("git worktree remove", name, self.main, "worktree", "remove", folder, program=["git"])
            if code:
                return self.say(err)
        return True

    def drop_own_start(self, name):
        """Only while nothing sits on it and nobody wrote into it."""
        record = self.records[name]
        own = record.get("own start")
        there = ids(self.main, f"change_id({own})", "commit_id") if own else []
        if there and not ids(self.main, f"children(change_id({own}))") and (record["state"] == "making" or there == [record["start"]]):
            code, _, err = self.do("jj abandon", name, self.main, "--ignore-working-copy", "abandon", own)
            if code:
                return self.say(err)
        return True

    def folder_is_gone(self, name):
        """Someone deleted it by hand. What jj recorded there is still in jj."""
        record = self.records[name]
        work = self.made_in(name, self.main) if name in self.names() else []
        if name in self.names():
            ok(self.do("forget", name, self.main, LEAVE_NEW_FILES, "workspace", "forget", name))
        if not self.drop_gits_entry(name) or not self.drop_own_start(name):
            return "not finished: " + self.said[-1]
        del self.records[name]
        self.save()
        return "the folder was gone, the rest is cleared" + (f", work is in {' and '.join(w[:4] for w in work)}" if work else "")

    def delete_after_a_day(self):
        """Every folder that waits. It stays if a file in it is new, or isn't as it was at the checks."""
        answers = []
        for name, record in list(self.records.items()):
            if record["state"] != "removed":
                continue
            away = Path(record["away"])
            changed = [f for f, row in on_disk(away).items() if record["rows"].get(f) != row] if identity(away) else []
            if identity(away) and (identity(away) != record["identity"] or changed):
                answers.append(f"kept: {changed[0] if changed else 'another folder is there now'}")
                continue
            if not self.drop_gits_entry(name) or not self.drop_own_start(name):
                continue
            if identity(away):
                shutil.rmtree(away)
            answers.append("deleted")
            del self.records[name]
            self.save()
        return answers

    # --- after a stop ---------------------------------------------------------------------------------------------------

    def clean_up(self):
        """At every start, and before a copy is made or removed."""
        for name, record in list(self.records.items()):
            if record["state"] in ("made", "removed"):
                continue
            # A start that couldn't be read means that the command was over before it was noted.
            if "runs" in record and record["runs"][1] and started(record["runs"][0]) == record["runs"][1]:
                self.said.append("the command from before is still running")
                continue
            record.pop("runs", None)
            if record["state"] == "making":
                self.undo_making(name)
            elif name not in self.names() and "rows" in record:
                self.finish_removing(name)
            elif identity(record["away"]) == record["identity"]:
                self.put_back(name)
            else:
                self.is_made(record)

    def say(self, err):
        self.said.append(" ".join(err.split()).replace(str(LAB), "<lab>"))
        return False

    def names(self):
        return [plain(n) for n in read(self.main, "workspace", "list", "-T", 'name ++ "\\n"').splitlines()]

    def own_name(self, folder):
        code, out, _ = jj(folder, "--ignore-working-copy", "--at-operation=@", "workspace", "list", "-T", 'if(target.current_working_copy(), name ++ "\\n")')
        return plain(out.strip()) if code == 0 else None

    def gits_entry(self, folder):
        """git's own entry for that folder. Found in its files, because git lists none while one entry is half written."""
        for entry in (self.main / ".git" / "worktrees").glob("*"):
            if (entry / "gitdir").exists() and (entry / "gitdir").read_text().strip() == f"{folder}/.git":
                return entry
        return None


def repository(main, with_git):
    """main on a remote, one finished change that nobody pushed, an edit that jj has recorded, and a new file that it hasn't."""
    base, remote = main.parent, main.parent / "remote.git"
    base.mkdir(exist_ok=True)
    ok(run(base, "git", "init", "-q", "--bare", remote))
    main.mkdir()
    ok(jj(main, "git", "init", "--colocate" if with_git else "--no-colocate"))
    (main / ".gitignore").write_text("ignored.txt\n")
    for i in range(12):
        (main / f"d{i % 4}").mkdir(exist_ok=True)
        (main / f"d{i % 4}/{i}.txt").write_text(f"line {i}\n" * 50)
    ok(jj(main, "commit", "-m", "base"))
    ok(jj(main, "bookmark", "create", "main", "-r", "@-"))
    ok(jj(main, "git", "remote", "add", "origin", remote))
    ok(jj(main, "git", "push", "--remote", "origin", "--bookmark", "main"))
    (main / "finished.txt").write_text("finished\n")
    ok(jj(main, "commit", "-m", "the person's finished change"))
    (main / "mine.txt").write_text("mine\n")
    ok(jj(main, "describe", "-m", "the person's own change"))
    (main / "new.txt").write_text("not recorded yet\n")
    return main


def persons_side(main):
    """What a copy mustn't change: the person's files, their current change, and with a .git their index, branches and HEAD."""
    files = {str(p.relative_to(main)): p.read_text() for p in sorted(main.rglob("*")) if p.is_file() and p.relative_to(main).parts[0] not in (".jj", ".git")}
    git = [ok(run(main, "git", *a)) for a in (("status", "--porcelain"), ("ls-files", "-s"), ("for-each-ref", "refs/heads", "refs/remotes", "refs/tags"))] + [(main / ".git/HEAD").read_text()] if (main / ".git").exists() else []
    return files, git, ids(main, "default@", "commit_id")


# --- the ordinary cases -------------------------------------------------------------------------------------------------


def ordinary_cases(with_git):
    lines, wrong, number = [f"\n## {'With' if with_git else 'Without'} .git"], [], 0

    def case(title, answer, wanted):
        """`wanted` is how the answer has to begin."""
        right = str(answer).startswith(wanted)
        lines.append(f"  {title:<66} {answer}{'' if right else '   <-- NOT AS WANTED: ' + wanted}")
        if not right:
            wrong.append(title)

    def fresh(start="default@-", title="task"):
        nonlocal number
        number += 1
        main = repository(LAB / f"{'g' if with_git else 'j'}{number}" / "repo", with_git)
        crew = KiroCrew(main)
        name = crew.make(title, start) if start else None
        assert name or not start, crew.said
        return main, crew, name, Path(crew.records[name]["folder"]) if name else None

    def finish_work(folder, tool="jj"):
        (folder / "work.txt").write_text("work\n")
        if tool == "git":
            ok(run(folder, "git", "add", "work.txt"))
        ok(run(folder, "git", "commit", "-q", "-m", "finished") if tool == "git" else jj(folder, "commit", "-m", "finished"))

    def left(main, crew, changes=None):
        found = ["a name"] if len(crew.names()) > 1 else []
        found += ["git's entry"] if with_git and len(ok(run(main, "git", "worktree", "list")).splitlines()) > 1 else []
        found += ["changes"] if changes is not None and set(ids(main, "all()")) != changes else []
        return "left: " + (", ".join(found) or "nothing")

    lines.append(" Making")
    for start, label in (("default@-", "from the person's finished change"), ("trunk()", "from trunk()")):
        main, crew, _, _ = fresh(start=None)
        before, changes, newest = persons_side(main), set(ids(main, "all()")), newest_operation(main)
        folder = Path(crew.records[crew.make("task", start)]["folder"])
        since = read(main, "op", "log", "--no-graph", "-T", 'id ++ " " ++ workspace_name ++ "\\n"').split(newest)[0]
        who = [line.split()[1] for line in since.splitlines()]
        same = {f: (folder / f).read_text() for f in on_disk(folder)} == {f: read(main, "file", "show", "-r", start, f) for f in read(main, "file", "list", "-r", start).splitlines()}
        case(f"{label}: its files are those of the start", same, "True")
        if with_git:
            case("   git status in it", ok(run(folder, "git", "status", "--porcelain")) or "clean", "clean")
        case("   the person's files, current change, index and branches", "as before" if persons_side(main) == before else "changed", "as before")
        case("   new changes in the person's list", len(set(ids(main, "all()")) - changes), "2" if start == "default@-" else "1")
        case("   new operations, by the main folder and by the copy", f"{who.count('default@')} and {len(who) - who.count('default@')}", "2 and 2" if start == "default@-" else "2 and 1")
        (main / "new.txt").unlink()
        done = jj(main, "undo")
        case("   then the person runs jj undo", f"exit {done[0]}: {(done[2] or done[1])[:36]}...", "exit 1: Error: Refusing to undo operation")
    main, crew, name, folder = fresh()
    ok(jj(main, "squash", "-u"))
    case("the person runs jj squash. Then jj status in the copy", jj(folder, "status")[1].splitlines()[0], "The working copy has no changes.")
    main, crew, name, folder = fresh()
    (folder / "ignored.txt").write_text("notes\n")
    other = KiroCrew(main, records="records-of-another.json")
    other.make("task", "default@-")
    case("a second Kiro Crew tries the same title", other.said[-1], "not made: something is at that place already")
    case("   the first copy and its ignored file", "as before" if (folder / "ignored.txt").exists() and jj(folder, "status")[0] == 0 else "harmed", "as before")
    main, crew, _, _ = fresh(start=None)
    ok(jj(main, "workspace", "add", "--name", "helper", main.parent / "helper"))
    ok(jj(main.parent / "helper", "restore", "--into", "default@", "--from", "root()", "mine.txt"))
    crew.make("task", "default@-")
    case("the main folder is stale", crew.said[-1][:42], "not made: Error: The working copy is stale")
    case("   what that try left", "nothing" if not crew.records and not (main.parent / "repo-wt-task").exists() else "something", "nothing")
    main, crew, _, _ = fresh(start=None)
    crew.stop = ("jj sparse reset", "pause")
    try:
        crew.make("task", "default@-")
    except Stopped as stopped:
        old = stopped.args[0]
    again = KiroCrew(main)
    again.make("task", "default@-")
    case("Kiro Crew ended, and its jj is still running", "; ".join(again.said), "the command from before is still running; not made")
    old.send_signal(signal.SIGCONT)
    old.communicate()
    case("   the same title, once that jj has finished", "made" if again.make("task", "default@-") else again.said[-1], "made")
    main, crew, _, _ = fresh(start=None)
    crew.stop = ("identity written", 0)
    try:
        crew.make("task", "default@-")
    except Stopped:
        pass
    for record in crew.records.values():
        record["runs"] = [old.pid, None]
    crew.save()
    again = KiroCrew(main)
    case("Kiro Crew ended, and its command was over before its start was noted", "made" if again.make("task", "default@-") else "; ".join(again.said), "made")

    lines.append(" Removing")
    for start, label in (("default@-", "nothing was done in it"), ("trunk()", "the same, and it started from trunk()")):
        main, crew, _, _ = fresh(start=None)
        before, changes = persons_side(main), set(ids(main, "all()"))
        name = crew.make("task", start)
        case(label, f"{crew.remove(name)}, {left(main, crew, changes)}, a day later: {crew.delete_after_a_day()[0]}", "removed, left: nothing, a day later: deleted")
        case("   the person's files, current change, index and branches", "as before" if persons_side(main) == before else "changed", "as before")
        case("   the same title again", "works" if crew.make("task", start) else crew.said[-1], "works")
    for tool in ("jj", "git") if with_git else ("jj",):
        main, crew, name, folder = fresh()
        finish_work(folder, tool)
        case(f"work finished with {tool} commit", crew.remove(name), "kept at step 8: nobody was told")
        work = crew.made_in(name, main)
        crew.tell(name, work)
        case("   the person has its ID now", f"{crew.remove(name)}, {left(main, crew)}, a day later: {crew.delete_after_a_day()[0]}", "removed, left: nothing, a day later: deleted")
        case("   the work", "found again by that ID" if any(jj(main, "--ignore-working-copy", "file", "show", "-r", w, "work.txt")[1] == "work\n" for w in work) else "gone", "found again")
    main, crew, name, folder = fresh()
    finish_work(folder)
    crew.turn_ended(name)
    work = ids(folder, "@-")[0]
    private = """--config=git.private-commits="description('wip:*') | description('private:*')\""""
    answer = jj(folder, private, "git", "push", "--dry-run", "-c", work)[2]
    case("someone pushes the work, with the setting that jj's help shows", "refused" if "since it is private" in answer else answer.splitlines()[-1], "refused")
    crew.tell(name, [work])
    crew.remove(name)
    own = crew.records[name]["own start"]
    ok(jj(main, "rebase", "-s", work, "-o", "default@-"))
    case("the person takes the work over: their finished change, the work", " and ".join(f for f in ("finished.txt", "work.txt") if f in read(main, "file", "list", "-r", work)), "finished.txt and work.txt")
    case("   a day later", f"{crew.delete_after_a_day()[0]}, the copy's start is {'there' if ids(main, f'present({own})') else 'gone'}", "deleted, the copy's start is gone")
    main, crew, name, folder = fresh()
    (folder / "work.txt").write_text("not recorded\n")
    case("a new file", crew.remove(name), "kept at step 8: nobody was told")
    crew.tell(name, crew.made_in(name, main))
    case("   the person has its ID now", crew.remove(name), "removed")
    case("   what their list says about it", ids(main, 'files("work.txt")', "description.first_line().replace(' ', '_')")[0].replace("_", " "), 'wip: left in the separate copy "task"')
    main, crew, name, folder = fresh()
    (folder / "finished.txt").write_text("finished, and better\n")
    ok(jj(folder, "squash", "-u"))
    case("work folded into the start with jj squash", crew.remove(name), "kept at step 8: nobody was told")
    for title in ("task", "my task"):
        main, crew, name, folder = fresh(title=title)
        finish_work(folder)
        ok(jj(folder, "new", crew.records[name]["start"]))
        case("work finished, then jj new <the start>" if title == "task" else '   the same in "my task", a name that jj prints in quotes', crew.remove(name), "kept at step 8: nobody was told")
    if with_git:
        main, crew, name, folder = fresh()
        ok(run(folder, "git", "switch", "-q", "-c", "feature"))
        finish_work(folder, "git")
        ok(jj(main, "status"))
        case("git commit on a branch, and jj ran in the main folder first", crew.remove(name), "kept at step 8: nobody was told")
    main, crew, name, folder = fresh()
    earlier = newest_operation(main)
    ok(jj(main, "describe", "-m", "in progress"))
    ok(jj(folder, "--ignore-working-copy", f"--at-operation={earlier}", "describe", "-m", "work"))
    ok(jj(folder, "log"))
    case("work, and jj had to join two commands that ran at once", crew.remove(name), "kept at step 8: nobody was told")

    def someone_pushes(main):
        other = main.parent / "other"
        ok(run(main.parent, "git", "clone", "-q", main.parent / "remote.git", other))
        ok(run(other, "git", "commit", "-q", "--allow-empty", "-m", "someone else's"))
        ok(run(other, "git", "push", "-q", "origin", "HEAD:main"))

    main, crew, name, folder = fresh("trunk()")
    finish_work(folder)
    someone_pushes(main)
    ok(jj(folder, "git", "fetch"))
    ok(jj(folder, "rebase", "-b", "@", "-o", "main@origin"))
    case("work finished, then rebased onto the newer main", crew.remove(name), "kept at step 8: nobody was told")
    for label, commands in (("nothing, while the person finished two lines of work", (("commit", "-m", "next"), ("new", "main", "-m", "something else"), ("new", "-m", "and goes on"))),
                            ("nothing, while the person reworded their finished change", (("describe", "-r", "@-", "-m", "a better text"),)),
                            ("nothing, while the person ran jj squash", (("squash", "-u"),))):
        main, crew, name, folder = fresh()
        for words in commands:
            ok(jj(main, *words))
        case(label, crew.remove(name), "removed")
    for where in ("in it", "in the main folder"):
        main, crew, name, folder = fresh()
        someone_pushes(main)
        ok(run(main, "git", "fetch", "-q") if with_git and where != "in it" else jj(folder if where == "in it" else main, "git", "fetch"))
        case(f"nothing but a fetch {where}", crew.remove(name), "removed")
    if with_git:
        main, crew, name, folder = fresh()
        ok(run(main, "git", "switch", "-q", "-c", "mine"))
        ok(run(main, "git", "commit", "-q", "--allow-empty", "-m", "the person's own"))
        case("nothing, and git commit on a branch in the main folder", crew.remove(name), "kept at step 8: nobody was told")

    main, crew, name, folder = fresh()
    (folder / "ignored.txt").write_text("notes\n")
    case("an ignored file", crew.remove(name), "kept at step 6: not recorded: ignored.txt")
    case("   the folder afterwards", "at its place, and jj works in it" if (folder / "ignored.txt").exists() and jj(folder, "status")[0] == 0 else "not right", "at its place")
    main, crew, name, folder = fresh()
    (folder / "large.bin").write_bytes(b"x" * (1024 * 1024 + 1))
    case("a file over 1 MiB", crew.remove(name), "kept at step 5")
    main, crew, name, folder = fresh()
    ok(jj(folder, "config", "set", "--workspace", "snapshot.auto-track", "none()"))
    (folder / "new.txt").write_text("new\n")
    case("a new file, while automatic tracking is off", crew.remove(name), "kept at step 5")
    main, crew, name, folder = fresh()
    ok(jj(main, "restore", "--from", "root()", "--into", f"{quoted(name)}@", "d0/0.txt"))
    case("another workspace changed its change", crew.remove(name)[:58], "kept at step 4: Error: The working copy is stale")
    main, crew, name, folder = fresh()
    ok(jj(folder, "sparse", "set", "--clear", "--add", "d0"))
    case("someone limited its checkout", crew.remove(name), "kept at step 7")
    main, crew, _, _ = fresh(start=None)
    ok(jj(main, "sparse", "set", "--clear", "--add", "d0", "--add", "mine.txt"))
    folder = Path(crew.records[name := crew.make("task", "default@-")]["folder"])
    case("the person's own checkout is limited: the copy has", ", ".join(sorted(on_disk(folder))), "d0/0.txt, d0/4.txt, d0/8.txt")
    (folder / "d1").mkdir()
    (folder / "d1/1.txt").write_text("written where jj doesn't look\n")
    case("   a file outside of that", crew.remove(name), "kept at step 6: not recorded: d1/1.txt")
    shutil.rmtree(folder / "d1")
    case("   without that file", crew.remove(name), "removed")
    if with_git:
        main, crew, _, _ = fresh(start=None)
        ok(run(main, "git", "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", main.parent / "remote.git", "sub"))
        ok(run(main, "git", "commit", "-q", "-m", "with a submodule"))
        ok(jj(main, "status"))
        folder = Path(crew.records[name := crew.make("task", "default@-")]["folder"])
        case("a git submodule in the project: in the copy it's", "an empty folder" if not any((folder / "sub").iterdir()) else "filled", "an empty folder")
        ok(run(folder, "git", "-c", "protocol.file.allow=always", "submodule", "--quiet", "update", "--init"))
        case("   someone filled it", crew.remove(name), "kept at step 6: not recorded: sub/")
        shutil.rmtree(folder / "sub")
        (folder / "sub").mkdir()
        case("   someone emptied it again", crew.remove(name), "removed")
    main, crew, name, folder = fresh()
    (folder / "clone").mkdir()
    ok(run(folder / "clone", "git", "init", "-q"))
    case("someone made a git repository in it", crew.remove(name), "kept at step 6: not recorded: clone/.git/HEAD")

    lines.append(" Something arrives while Kiro Crew removes it")
    main, crew, name, folder = fresh()
    answer = crew.remove(name, late=lambda away: (away / "d0/0.txt").write_text("a late edit\n"))
    has_it = any(read(main, "file", "show", "-r", i, "d0/0.txt") == "a late edit\n" for i in ids(main, 'files("d0/0.txt") ~ ::main'))
    case("an edit after the checks", f"{answer}, jj has it: {has_it}, a day later: {crew.delete_after_a_day()[0]}", "removed, jj has it: True, a day later: kept: d0/0.txt")
    main, crew, name, folder = fresh()
    case("an ignored file after the checks", f"{crew.remove(name, late=lambda away: (away / 'ignored.txt').write_text('late'))}, a day later: {crew.delete_after_a_day()[0]}", "removed, a day later: kept: ignored.txt")
    main, crew, name, folder = fresh()
    answer = crew.remove(name)
    (Path(crew.records[name]["away"]) / "d1/ignored.txt").write_text("a program was still working in it\n")
    case("an ignored file, an hour later", f"{answer}, a day later: {crew.delete_after_a_day()[0]}", "removed, a day later: kept: d1/ignored.txt")
    main, crew, name, folder = fresh()
    problem = []

    def by_path(_):
        try:
            (folder / "late.txt").write_text("late\n")
        except OSError as e:
            problem.append(e.strerror)

    case("a program writes to the old place", f"{crew.remove(name, late=by_path)}, and it reads: {problem}", "removed, and it reads: ['No such file or directory']")

    def makes_it_again(_):
        folder.mkdir()
        (folder / "theirs.txt").write_text("theirs\n")

    main, crew, name, folder = fresh()
    answer = crew.remove(name, late=makes_it_again)
    kept = (folder / "theirs.txt").exists()
    shutil.rmtree(folder)
    case("a program makes the old folder again", f"{answer}, its file is there: {kept}, a day later: {crew.delete_after_a_day()[0]}, {left(main, crew)}", "removed, its file is there: True, a day later: deleted, left: nothing")
    main, crew, name, folder = fresh()
    (folder / "ignored.txt").write_text("notes\n")
    case("the same, and the copy has to stay", crew.remove(name, meanwhile=makes_it_again), "kept at step 6: not recorded: ignored.txt, under its new name")
    away = Path(crew.records[name]["away"])
    shutil.rmtree(folder)
    crew.clean_up()
    case("   once the old place is free", "the copy is back" if (folder / "ignored.txt").exists() and not away.exists() and crew.records[name]["state"] == "made" else "not back", "the copy is back")

    lines.append(" Names and lists that someone else changed")
    main, crew, name, folder = fresh()
    second = crew.make("other", "default@-")
    folder2 = Path(crew.records[second]["folder"])
    (folder2 / "ignored.txt").write_text("nowhere else\n")
    for where, new in ((folder, "between"), (folder2, name), (folder, second)):
        ok(jj(where, "workspace", "rename", new))
    case("two copies swapped their names", crew.remove(name)[:58] + "...", "kept at step 1: jj has another name for this folder: other")
    case("   the other one's ignored file", "there" if (folder2 / "ignored.txt").exists() else "gone", "there")
    main, crew, name, folder = fresh()
    ok(jj(main, "workspace", "forget", name))
    case("the person ran jj workspace forget", crew.remove(name), "kept at step 1: jj has another name for this folder: none")
    main, crew, name, folder = fresh()
    finish_work(folder)
    shutil.rmtree(folder)
    case("the person deleted the folder", f"{crew.remove(name)}, {left(main, crew)}", "the folder was gone, the rest is cleared, work is in ")
    case("   the same title again", "works" if crew.make("task", "default@-") else crew.said[-1], "works")
    for where in ("in it", "in the main folder", "in the middle"):
        main, crew, name, folder = fresh()
        finish_work(folder)
        ok(jj(folder, "new", crew.records[name]["start"]))
        crew.turn_ended(name)
        if where != "in it":
            ok(jj(main, "describe", "-m", "in progress"))
        ok(jj(folder if where == "in it" else main, "op", "abandon", f"{crew.records[name]['before']}..@-" if where == "in the middle" else "..@-"))
        crew.remove(name)
        jj(folder, "workspace", "update-stale")
        case(f"work finished, then jj op abandon {where}", crew.remove(name), "kept at step 8: jj's list of operations can't tell")
    return lines, wrong


# --- every stop ---------------------------------------------------------------------------------------------------------

MAKERS = ("jj workspace add", "jj restore", "jj commit", "jj sparse reset")
REMOVERS = ("jj status", "jj describe", "jj workspace forget", "git worktree remove", "jj abandon")
ORDER = ("record written", "folder made", "identity written", "jj workspace add", "workspace added", "own start noted", "jj restore", "own start filled", "jj commit", "jj new <start>",
         "current change made", "jj sparse reset", "files written", "removal noted", "folder renamed", "jj status", "checks passed", "jj describe", "jj workspace forget", "name forgotten", "git worktree remove",
         "git's entry dropped", "jj abandon", "own start dropped")


def lock_files(main):
    """Locks of git's own that a killed command left. jj's end with the process."""
    return sorted(str(p.relative_to(main)) for store in (main / ".git", main / ".jj/repo/store/git") for p in store.rglob("*.lock") if "keep" not in p.parts)


def one_stop(with_git, label, n):
    main = LAB / f"{'g' if with_git else 'j'}-{ORDER.index(label)}-{n}" / "repo"
    shutil.copytree(LAB / f"template-{with_git}", main.parent, symlinks=True)
    before, changes, trouble, wrong = persons_side(main), set(ids(main, "all()")), [], []
    start, removing = "trunk()" if label == "jj new <start>" else "default@-", ORDER.index(label) > ORDER.index("files written")
    crew = KiroCrew(main, (label, n))
    try:
        name = crew.make("task", start)
        if removing and label not in ("jj abandon", "own start dropped"):
            folder = Path(crew.records[name]["folder"])
            (folder / "work.txt").write_text("work\n")
            ok(jj(folder, "commit", "-m", "finished"))
            (folder / "newest.txt").write_text("not recorded\n")
            crew.tell(name, crew.made_in(name, main) + ids(main, f"{quoted(name)}@"))
        if removing:
            crew.remove(name)
        return None  # the command was over before its change number n
    except Stopped:
        pass

    crew = KiroCrew(main)  # Kiro Crew starts again

    def ask_the_person():
        """A lock of git's is in the way. The text names the file, and the person deletes it."""
        found = lock_files(main)
        trouble.append(f"a person deletes {', '.join(found)}" if found else f"NO WAY OUT: {crew.said[-1:]}")
        for lock in found:
            (main / lock).unlink()

    crew.clean_up()
    if any(r["state"] in ("making", "removing") for r in crew.records.values()):
        ask_the_person()
        crew.clean_up()
    told = []
    if removing:
        name = next(iter(crew.records))
        for _ in range(4):
            told = crew.records[name]["told"]
            if crew.records[name]["state"] == "removed":
                break
            answer = crew.remove(name)
            if answer == "removed":
                break
            if "is stale" in answer:
                trouble.append("a person runs jj workspace update-stale")
                ok(jj(Path(crew.records[name]["folder"]), "workspace", "update-stale"))
            elif "nobody was told" in answer:
                trouble.append("a person is told once more")
                crew.tell(name, crew.made_in(name, main))
            elif lock_files(main):
                ask_the_person()
            else:
                time.sleep(1.1)  # jj's own lock on one commit ID. The next try makes another ID.
                trouble.append("a second try works")
        crew.delete_after_a_day()
    name = crew.make("task", start)
    if not name and lock_files(main):
        ask_the_person()
        name = crew.make("task", start)
    if not name:
        wrong.append(f"no new copy: {crew.said[-1][:90]}")
    else:
        for file, text in (("work.txt", "work\n"), ("newest.txt", "not recorded\n")) if told else ():
            if not any(jj(main, "--ignore-working-copy", "file", "show", "-r", i, file)[1] == text for i in ids(main, "all()", "commit_id")):
                wrong.append(f"{file} is gone")
        mine = set(ids(main, f"{quoted(name)}@ | {quoted(name)}@-")) | {i for w in told for i in ids(main, f"change_id({w}) | parents(change_id({w}))")}
        if set(ids(main, "all()")) - changes - mine:
            wrong.append("a change too many")
        if set(crew.names()) != {"default", name} or with_git and len(ok(run(main, "git", "worktree", "list")).splitlines()) != 2:
            wrong.append("a name or an entry of git's too many")
        if sorted(p.name for p in main.parent.iterdir() if p.is_dir()) != ["remote.git", "repo", "repo-wt-task"]:
            wrong.append("a folder too many")
        if jj(crew.records[name]["folder"], "status")[0]:
            wrong.append("the new copy doesn't work")
    if persons_side(main) != before:
        wrong.append("the person's side changed")
    shutil.rmtree(main.parent, ignore_errors=True)
    return label, n, "right" if not wrong else "WRONG: " + "; ".join(wrong), "; ".join(trouble)


def changes_to_the_disk(with_git, label):
    """How many this command makes. Counted in a run that nothing stops."""
    main, log = LAB / f"count-{with_git}-{ORDER.index(label)}" / "repo", LAB / f"log-{with_git}-{ORDER.index(label)}"
    shutil.copytree(LAB / f"template-{with_git}", main.parent, symlinks=True)

    class Counting(KiroCrew):
        def do(self, this, name, folder, *args, program=None):
            program = list(program or [JJ, "--no-pager", "--color=never"])
            return super().do(this, name, folder, *args, program=[STOP_AT, "0", str(log), *program] if this == label else program)

    crew = Counting(main)
    name = crew.make("task", "trunk()" if label == "jj new <start>" else "default@-")
    folder = Path(crew.records[name]["folder"])
    if label in REMOVERS[:4]:
        (folder / "work.txt").write_text("work\n")
        ok(jj(folder, "commit", "-m", "finished"))
        (folder / "newest.txt").write_text("not recorded\n")
        crew.tell(name, crew.made_in(name, main) + ids(main, f"{quoted(name)}@"))
    crew.remove(name)
    return len(log.read_text().splitlines())


def every_stop():
    all_right = True
    with ThreadPoolExecutor(12) as pool:
        for with_git in (True, False):
            repository(LAB / f"template-{with_git}" / "repo", with_git)
            commands = [c for c in (*MAKERS, "jj new <start>", *REMOVERS) if with_git or not c.startswith("git")]
            counts = dict(zip(commands, pool.map(lambda c: changes_to_the_disk(with_git, c), commands)))
            jobs = [(with_git, label, n) for label in ORDER for n in (range(1, counts[label] + 1) if label in counts else [0] if label not in (*MAKERS, *REMOVERS) else [])]
            rows = [r for r in pool.map(lambda job: one_stop(*job), jobs) if r]
            print(f"\n## {'With' if with_git else 'Without'} .git: {len(rows)} stops")
            for label in ORDER:
                mine = [r for r in rows if r[0] == label]
                for (verdict, trouble), count in Counter(r[2:] for r in mine).most_common():
                    where = [r[1] for r in mine if r[2:] == (verdict, trouble)]
                    at = "after it" if where == [0] else f"before change {where[0]}" if count == 1 else f"before change {where[0]} to {where[-1]}"
                    print(f"  {label:<20} {at:<26} {count:>4} x {verdict}{': ' + trouble if trouble else ''}")
            right = sum(r[2] == "right" for r in rows)
            print(f"  => right: {right} of {len(rows)}. Without any help: {sum(r[2] == 'right' and not r[3] for r in rows)}")
            all_right &= right == len(rows)
    return all_right


if __name__ == "__main__":
    print(ok(run(LAB, JJ, "--version")).strip().split("-")[0])
    if STOP_AT:
        sys.exit(not every_stop())
    with ThreadPoolExecutor(2) as both:
        results = list(both.map(ordinary_cases, (True, False)))
    for text, _ in results:
        print("\n".join(text))
    not_right = [title for _, titles in results for title in titles]
    print(f"\n{'Every answer is as wanted.' if not not_right else f'NOT AS WANTED: {not_right}'}")
    sys.exit(bool(not_right))
