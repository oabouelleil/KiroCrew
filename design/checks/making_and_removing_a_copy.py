#!/usr/bin/env python3
"""Making a separate copy, taking its work over and removing it, as one procedure. Does it hold, also when it stops at any moment?

    python3 making_and_removing_a_copy.py <jj program> <new empty folder>
    python3 making_and_removing_a_copy.py <jj program> <new empty folder> <stop_at program>

The first form runs the ordinary cases. The second one runs the stops: it kills the running command right before each of its
changes to the disk, and also ends Kiro Crew itself between two steps. Then Kiro Crew starts again, and everything has to be
as if nothing had happened. That form takes a few minutes, and needs Linux on x86-64:

    cc -O2 -o stop_at stop_at.c

Everything goes into the new folder, with jj and git settings of its own. Delete it afterwards.
"""

import fcntl
import functools
import itertools
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import threading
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
MARK, LEAVE_NEW_FILES = "--config=kirocrew.run=7", "--config=snapshot.auto-track='none()'"
JOINED = []
FINISHED = "one\ntwo\nthree\nfour\nfive\n"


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


def asked(folder, *args):
    """Two jj commands at the same moment can leave two newest operations. Any ordinary command joins them, so one runs before the question goes out again."""
    for _ in range(10):
        answer = jj(folder, "--ignore-working-copy", "--at-operation=@", *args)
        if "more than one operation" not in answer[2]:
            break
        JOINED.append(1)
        jj(folder, "--ignore-working-copy", "op", "log", "-n", "1")
    return answer


def read(folder, *args):
    return ok(asked(folder, *args))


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
    """The folder's own number, or None if nothing is there. Not the disk's: that one can be another after a restart."""
    try:
        return os.lstat(folder).st_ino
    except FileNotFoundError:
        return None


def on_disk(folder):
    """Every file and link in the folder, with its size, time and number. Not .jj, and not a .git that only names git's own folder."""
    rows = {}
    for top, dirs, files in os.walk(folder):
        here = Path(top)
        if here == folder:
            dirs[:] = [d for d in dirs if d != ".jj"]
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


def under_the_lock(step):
    """One at a time, also between two programs with the same records. They're read again first, because the other one may have written."""
    @functools.wraps(step)
    def locked(self, *args, **more):
        if self.locked:
            return step(self, *args, **more)
        with open(self.file.with_suffix(".lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.locked = True
            try:
                self.read_records()
                return step(self, *args, **more)
            finally:
                self.locked = False
    return locked


class KiroCrew:
    """The steps of the design. All that it knows after a new start is in its file of records."""

    def __init__(self, main, stop=(None, 0), records="records.json"):
        self.main, self.stop, self.file, self.records = main, stop, main.parent / records, {}
        self.with_git, self.said, self.locked = (main / ".git").exists(), [], False
        self.read_records()

    def read_records(self):
        self.records.clear()
        try:
            found = json.loads(self.file.read_text())
            assert all(record["state"] for record in found.values())
            self.records.update(found)
        except FileNotFoundError:
            pass
        except (ValueError, TypeError, KeyError, AttributeError, AssertionError):
            self.file.replace(self.file.with_name(f"{self.file.stem}.unreadable-{os.urandom(3).hex()}"))
            self.said.append("the records can't be read. The copies from before stay, and the old file is kept")

    def save(self):
        """Safely on the disk, before anything that builds on it."""
        new = self.file.with_suffix(".new")
        with open(new, "w") as f:
            f.write(json.dumps(self.records))
            f.flush()
            os.fsync(f.fileno())
        new.replace(self.file)
        folder = os.open(self.file.parent, os.O_RDONLY)
        os.fsync(folder)
        os.close(folder)

    def point(self, label):
        """Between two steps. In a test, Kiro Crew can end here."""
        if self.stop == (label, 0):
            raise Stopped(label)

    def do(self, label, name, folder, *args, program=None):
        """One command that writes. Its process is in the record while it runs, because it can outlive Kiro Crew.
        Every setting comes after the subcommand: jj drops one in front of it when another one follows there."""
        command = list(program or [JJ, "--no-pager", "--color=never"]) + [str(a) for a in args]
        if not program:
            command += [MARK] + ([LEAVE_NEW_FILES] if folder == self.main else [])
        in_a_test = self.stop[0] == label and self.stop[1]
        if in_a_test == "pause":
            command = [sys.executable, "-c", "import os, signal, sys; os.kill(os.getpid(), signal.SIGSTOP); os.execv(sys.argv[1], sys.argv[1:])", *command]
        elif in_a_test:
            command = [STOP_AT, str(self.stop[1]), "-", *command]
        p = subprocess.Popen(command, cwd=folder, env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if in_a_test == "pause":
            os.waitpid(p.pid, os.WUNTRACED)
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

    @under_the_lock
    def make(self, title, start):
        """The name of the new workspace. Or None, and the reason is in self.said.
        `start` is an expression, such as default@-, and stays one. The first command takes in what git did, so an ID from before can be too old."""
        self.clean_up()
        folder, name = self.main.parent / f"{self.main.name}-wt-{title}", f"{title}-{os.urandom(3).hex()}"
        if identity(folder):
            self.said.append("not made: something is at that place already")
            return None
        if self.gits_entry(folder):
            self.said.append(f"not made: git still has an entry for that place. To remove it: git worktree remove {folder.name}")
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
        code, _, err = self.do("jj workspace add", name, self.main, "workspace", "add", "--name", name, "-r", f"heads(::({start}) & immutable())",
                               "--sparse-patterns", "empty", "--colocate" if self.with_git else "--no-colocate", folder)
        if code:
            return self.not_made(name, (err.splitlines() or [f"exit {code}, without a word"])[0])
        self.point("workspace added")
        # Before any file is written: which ones belong in there? If the person's change is a merge, its start is two changes, and a trial says what jj makes of them.
        found = ids(folder, start, "commit_id")
        record["start"] = found[0] if len(found) == 1 else self.in_a_trial(folder, "new", "--no-edit", start)
        if ids(folder, f"({start}) & mutable()"):
            # The person may still rewrite that change, and jj would do the same to a copy that sits on it. So the copy gets a start of its own.
            record["own start"] = ids(folder, "@")[0]
        self.save()
        self.point("start noted")
        if "own start" in record:
            ok(self.do("jj restore", name, folder, "restore", "--from", record["start"]))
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

    def in_a_trial(self, folder, *args):
        """The change that this command would make. The trial adds nothing to the repository."""
        before = newest_operation(folder)
        said = jj(folder, "--no-integrate-operation", *args)[2]
        trial = re.findall(r"no-integrate-operation was requested: ([0-9a-f]+)", said)[-1]
        made = ok(jj(folder, "--ignore-working-copy", f"--at-operation={trial}", "log", "--no-graph", "-r", f"all() ~ at_operation({before}, all())", "-T", "commit_id"))
        return f"at_operation({trial}, {made})"

    def recorded(self, name, folder):
        """The files that belong in this folder. A git submodule is on jj's list too, and on the disk it's an empty folder."""
        def inside(path):
            return any(top == "." or path == top or path.startswith(top + "/") for top in self.records[name]["sparse"])
        return {f for f in read(folder, "file", "list").splitlines() if inside(f) and ((folder / f).is_symlink() or not (folder / f).is_dir())}

    def not_made(self, name, why):
        self.said.append("not made: " + why)
        self.undo_making(name)

    def somebody_elses(self, name, folder):
        """What in a half-made copy isn't from this one try. A disk can give the number of a deleted folder to the next one, and that can be the person's."""
        record = self.records[name]
        if self.own_name(folder) not in (None, "", name):
            return "another workspace"
        if (folder / ".jj/repo").is_dir():
            return "another repository"
        start = set(read(self.main, "file", "list", "-r", record["start"]).splitlines()) if "start" in record else set()
        return next((f for f in sorted(on_disk(folder)) if f not in start), None)

    def undo_making(self, name):
        """Takes back what this one try made. Nobody was let in yet, so the folder has only files of its start. If there's anything else, everything stays."""
        record = self.records[name]
        folder = Path(record["folder"])
        ours = "identity" in record and identity(folder) == record["identity"]
        other = self.somebody_elses(name, folder) if ours else None
        if other:
            return self.say(f"a half-made copy stays, because of what is in it: {other}")
        if name in self.names():
            code, _, err = self.do("undo", name, self.main, "workspace", "forget", name)
            if code:
                return self.say(err)
        if not self.drop_own_start(name):
            return False
        if ours:
            if not self.delete(folder):
                return False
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
        return self.done_with(name)

    def delete(self, folder):
        """If the disk says no, the folder stays, and everything else goes on."""
        try:
            shutil.rmtree(folder)
        except OSError as e:
            return self.say(f"{folder.name} couldn't be deleted: {e.strerror}")
        return True

    # --- while it's in use ----------------------------------------------------------------------------------------------

    @under_the_lock
    def turn_ended(self, name):
        """After each turn in a copy: record its files, put its start back, and note jj's newest operation."""
        folder = Path(self.records[name]["folder"])
        jj(folder, "status")
        self.put_the_start_back(name, folder)
        self.records[name]["seen"] = newest_operation(folder)
        self.save()

    def start_is_as_made(self, name):
        """By what it changes. Its ID and its files are others once an agent has moved it onto a newer main."""
        record = self.records[name]
        compare = "diff" if record["state"] == "making" else "interdiff"
        code, out, _ = asked(self.main, compare, "--summary", "--from", record["start"], "--to", f"change_id({record['own start']})")
        return code == 0 and not out

    def put_the_start_back(self, name, folder):
        """jj absorb, jj squash and jj edit can put an agent's work into the start of its copy, and nobody takes that one over. So the work goes
        into the change above it, which keeps all its files. What comes back is "", or why it didn't work."""
        record = self.records[name]
        own = f"change_id({record.get('own start')})"
        if "own start" not in record or not ids(folder, f"{own} & mutable()") or self.start_is_as_made(name):
            return ""
        if len(ids(folder, own)) > 1:
            # A stop in the last step below can leave two versions. They're joined in the one that the copy sits on.
            one = f"{own} & ::@" if len(ids(folder, f"{own} & ::@")) == 1 else f"latest({own})"
            code, _, err = self.do("jj squash, for two starts", name, folder, "squash", "-u", "--from", f"{own} ~ ({one})", "--into", one)
            if code:
                return err
        if ids(folder, f"@ & {own}"):
            ok(self.do("jj new", name, folder, "new"))
        elif ids(folder, f"{own} & visible_heads()"):
            ok(self.do("jj new", name, folder, "new", "--no-edit", "-m", f'wip: left in the separate copy "{record["title"]}"', own))
        there, source = ids(folder, f"parents({own})", "commit_id"), record["start"]
        if there != ids(folder, f"parents({source})", "commit_id"):
            # An agent has moved the start as well. What it would be there comes from a trial.
            source = self.in_a_trial(folder, "duplicate", source, *(word for parent in there for word in ("-o", parent)))
        code, _, err = self.do("jj restore, for the start", name, folder, "restore", "--from", source, "--into", own, "--restore-descendants")
        return err if code else ""

    def card(self, name):
        """What the person can run to take the work over: first the place, then a name. The oldest change goes with the first command."""
        record, work = self.records[name], self.made_in(name, self.main)
        if not work:
            return []
        work, commands = " | ".join(f"change_id({w})" for w in work), []
        if "own start" in record:
            finished = f"{quoted(self.own_name(self.main))}@-"
            first = ids(self.main, f"roots((::({work}) & mutable()) ~ ::change_id({record['own start']}) ~ ::{finished})")
            commands += [["rebase", *(word for change in first for word in ("-s", change)), "-o", finished]] if first else []
        return commands + [["bookmark", "create", "fix-login", "-r", ids(self.main, f"heads({work})")[0]]]

    # --- removing -------------------------------------------------------------------------------------------------------

    @under_the_lock
    def tell(self, name, changes):
        """The person, or the agent that asked, gets these IDs. That's noted, so that nobody is asked twice."""
        self.records[name]["told"] += changes
        self.save()

    @under_the_lock
    def remove(self, name, meanwhile=None, late=None):
        """One line that says what happened."""
        self.clean_up()
        if not (self.main / ".jj").is_dir():
            return "kept: the repository isn't at its place any more"
        if name not in self.records:
            return "kept: there's no record of it"
        record = self.records[name]
        folder = Path(record["folder"])
        if record["state"] in ("removed", "deleted"):
            return "removed"
        if record["state"] != "made" or "runs" in record:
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
        err = self.put_the_start_back(name, folder)
        if err:
            return "step 5: its start can't be put back: " + err.splitlines()[0]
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
        start = f"change_id({record['own start']})" if "own start" in record and self.start_is_as_made(name) else "none()"
        return sorted(set(ids(where, f'({found}) ~ {start} ~ (empty() & description(exact:"")) ~ {elsewhere}')))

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
        """Only in step 10, by the old place. Later a new copy can be there. If something else is there already, the entry stays, and git clears it by itself one day."""
        folder = self.records[name]["folder"]
        if self.gits_entry(folder) and not identity(folder):
            code, _, err = self.do("git worktree remove", name, self.main, "worktree", "remove", folder, program=["git"])
            if code:
                return self.say(err)
        return True

    def drop_own_start(self, name):
        """Only while nothing sits on it, no bookmark names it, and it's still as it was made."""
        own = self.records[name].get("own start")
        if own and ids(self.main, f"change_id({own}) & visible_heads() & mutable() ~ bookmarks()") and self.start_is_as_made(name):
            code, _, err = self.do("jj abandon", name, self.main, "--ignore-working-copy", "abandon", own)
            if code:
                return self.say(err)
        return True

    def done_with(self, name):
        """The record goes, unless the copy's start is still there because work sits on it. Somebody may take that over later."""
        own = self.records[name].get("own start")
        if own and ids(self.main, f"change_id({own}) & mutable()") and self.start_is_as_made(name):
            self.records[name]["state"] = "deleted"
        else:
            del self.records[name]
        self.save()
        return True

    def folder_is_gone(self, name):
        """Someone deleted it by hand. What jj recorded there is still in jj."""
        work = self.made_in(name, self.main) if name in self.names() else []
        if name in self.names():
            ok(self.do("forget", name, self.main, "workspace", "forget", name))
        if not self.drop_gits_entry(name) or not self.drop_own_start(name):
            return "not finished: " + self.said[-1]
        self.done_with(name)
        return "the folder was gone, the rest is cleared" + (f", work is in {' and '.join(w[:4] for w in work)}" if work else "")

    @under_the_lock
    def delete_after_a_day(self):
        """Every folder that waits, and nothing but that folder. It stays if a file in it is new, or isn't as it was at the checks."""
        answers = []
        for name, record in list(self.records.items()):
            if record["state"] != "removed":
                continue
            away = Path(record["away"])
            changed = [f for f, row in on_disk(away).items() if record["rows"].get(f) != row] if identity(away) else []
            if identity(away) and (identity(away) != record["identity"] or changed):
                answers.append(f"kept: {changed[0] if changed else 'another folder is there now'}")
            elif identity(away) and not self.delete(away):
                answers.append(self.said[-1])
            else:
                answers.append("deleted")
                self.drop_own_start(name)
                self.done_with(name)
        return answers

    # --- after a stop ---------------------------------------------------------------------------------------------------

    @under_the_lock
    def clean_up(self):
        """At every start, and before a copy is made or removed."""
        if self.records and not (self.main / ".jj").is_dir():
            self.said.append("the repository isn't at its place any more, so its copies stay")
            return
        for name, record in list(self.records.items()):
            # A start that couldn't be read means that the command was over before it was noted.
            if "runs" in record and record["runs"][1] and started(record["runs"][0]) == record["runs"][1]:
                self.said.append("the command from before is still running")
                continue
            record.pop("runs", None)
            if record["state"] == "making":
                self.undo_making(name)
            elif record["state"] == "deleted":
                self.drop_own_start(name)
                self.done_with(name)
            elif record["state"] == "removing":
                if name not in self.names() and "rows" in record:
                    self.finish_removing(name)
                elif identity(record["away"]) == record["identity"]:
                    self.put_back(name)
                else:
                    self.is_made(record)
            elif record["state"] not in ("made", "removed"):
                self.said.append(f"one record says {record['state']!r}, which this version doesn't know. That copy stays")

    def say(self, err):
        self.said.append(" ".join(err.split()).replace(str(LAB), "<lab>"))
        return False

    def names(self):
        return [plain(n) for n in read(self.main, "workspace", "list", "-T", 'name ++ "\\n"').splitlines()]

    def own_name(self, folder):
        """jj's name for exactly this folder. With -R it doesn't go on to look in the folders above."""
        code, out, _ = asked(folder, "-R", folder, "workspace", "list", "-T", 'if(target.current_working_copy(), name ++ "\\n")')
        return plain(out.strip()) if code == 0 else None

    def gits_entry(self, folder):
        """git's own entry for that folder. Found in its files, because git lists none while one entry is half written."""
        for entry in (self.main / ".git" / "worktrees").glob("*"):
            if (entry / "gitdir").exists() and (entry / "gitdir").read_text().strip() == f"{folder}/.git":
                return entry
        return None


def way_out(crew, name, answer):
    """The command in the text that says why the folder stays. It has the name that jj has for the folder now, and none where no command is safe."""
    folder = Path(crew.records[name]["folder"])
    if "is stale" in answer:
        return ["-R", folder, "workspace", "update-stale"]
    if answer.startswith(("kept at step 5", "kept at step 6", "kept at step 7")) or "can't tell" in answer:
        return ["workspace", "remove", crew.own_name(folder)] if crew.own_name(folder) else None
    return None


def bring_up_to_date(folder):
    """The commands of two texts, one after the other: the folder is out of date, then the change has two versions."""
    ok(jj(folder, "workspace", "update-stale"))
    two = ids(folder, "@ & divergent()")
    if two and jj(folder, "converge", "--no-interactive")[0]:
        ok(jj(folder, "squash", "-u", "--from", f"change_id({two[0]}) ~ @", "--into", "@"))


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
    (main / "finished.txt").write_text(FINISHED)
    ok(jj(main, "commit", "-m", "the person's finished change"))
    (main / "mine.txt").write_text("mine\n")
    ok(jj(main, "describe", "-m", "the person's own change"))
    (main / "new.txt").write_text("not recorded yet\n")
    return main


def files_of(folder):
    return {str(p.relative_to(folder)): p.read_text() for p in sorted(folder.rglob("*")) if p.is_file() and p.relative_to(folder).parts[0] not in (".jj", ".git")}


def persons_side(main, field="commit_id"):
    """What a copy mustn't change: the person's files, their current change, and with a .git their index, branches and HEAD."""
    git = [ok(run(main, "git", *a)) for a in (("status", "--porcelain"), ("ls-files", "-s"), ("for-each-ref", "refs/heads", "refs/remotes", "refs/tags"))] + [(main / ".git/HEAD").read_text()] if (main / ".git").exists() else []
    return files_of(main), git, ids(main, "default@", field)


# --- the ordinary cases -------------------------------------------------------------------------------------------------


def the_agents_fix(folder):
    (folder / "finished.txt").write_text((folder / "finished.txt").read_text().replace("two\n", "two, fixed by the agent\n"))


def someone_pushes(main, many=0):
    """One commit with a file, or many empty ones."""
    remote, other = main.parent / "remote.git", main.parent / "other"
    if many:
        commits = "".join(f"commit refs/heads/main\ncommitter Test <test@example.com> {1766000000 + i} +0000\ndata 1\nx\n{'' if i else 'from refs/heads/main^0'}\n" for i in range(many))
        subprocess.run(["git", "fast-import", "--quiet"], cwd=remote, env=ENV, input=commits, text=True, check=True)
        return
    ok(run(main.parent, "git", "clone", "-q", main.parent / "remote.git", other))
    (other / "theirs.txt").write_text("someone else's\n")
    ok(run(other, "git", "add", "."))
    ok(run(other, "git", "commit", "-q", "-m", "someone else's"))
    ok(run(other, "git", "push", "-q", "origin", "HEAD:main"))


# What an agent types in its copy. "fix" is an edit of a line in the person's unpushed work, "work" a new file.
TURNS = {"jj commit": ("fix", "commit -m fix"),
         "jj squash -u": ("fix", "squash -u"),
         "jj absorb": ("fix", "absorb"),
         "jj absorb, jj commit": ("fix", "absorb", "work", "commit -m work"),
         "jj edit @-, and an edit": ("edit @-", "fix", "status"),
         "jj squash -u, jj new 'trunk()'": ("fix", "squash -u", "new trunk()"),
         "jj commit, then a rebase onto a newer main": ("fix", "commit -m fix", "news", "git fetch", "rebase -b @ -o trunk()"),
         "jj absorb, jj commit, then that rebase": ("fix", "absorb", "work", "commit -m work", "news", "git fetch", "rebase -b @ -o trunk()"),
         "jj commit, jj describe on the start": ("fix", "commit -m fix", "describe @-- -m x"),
         "jj commit, jj abandon of the start": ("work", "commit -m work", "abandon @--")}


def ordinary_cases(with_git):
    parts, now, number = [], threading.local(), itertools.count(1)

    def part(title):
        """The parts share nothing, so they run side by side."""
        def in_the_list(cases):
            def running():
                now.lines, now.wrong = [f" {title}"], []
                cases()
                return now.lines, now.wrong
            parts.append(running)
        return in_the_list

    def case(title, answer, wanted):
        """`wanted` is how the answer has to begin."""
        right = str(answer).startswith(wanted)
        now.lines.append(f"  {title:<66} {answer}{'' if right else '   <-- NOT AS WANTED: ' + wanted}")
        if not right:
            now.wrong.append(title)

    def fresh(start="default@-", title="task"):
        main = repository(LAB / f"{'g' if with_git else 'j'}{next(number)}" / "repo", with_git)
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

    def subjects(where, revset, git_folder=None):
        found = run(where, "git", f"--git-dir={git_folder}", "log", "--format=%s", "fix-login")[1] if git_folder else read(where, "log", "--no-graph", "-r", revset, "-T", 'description.first_line() ++ "\\n"')
        return [line for line in found.splitlines() if line != "base"]

    def half_made(point="files written"):
        main, crew, _, _ = fresh(start=None)
        crew.stop = (point, 0)
        try:
            crew.make("task", "default@-")
        except Stopped:
            pass
        return main, crew, main.parent / "repo-wt-task"

    @part("Making")
    def making():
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
        main, crew, _, _ = fresh(start=None)
        ok(jj(main, "new", "main", "-m", "another line of work"))
        (main / "beside.txt").write_text("beside\n")
        ok(jj(main, "new", "@", 'subject(exact:"the person\'s own change")'))
        folder = Path(crew.records[name := crew.make("task", "default@-")]["folder"])
        case("the person's change is a merge. The copy has the files of both sides", "yes" if {"beside.txt", "finished.txt", "mine.txt"} <= set(files_of(folder)) and not on_disk(folder).keys() ^ set(read(folder, "file", "list").splitlines()) else "no", "yes")
        finish_work(folder)
        crew.turn_ended(name)
        ok(jj(main, *crew.card(name)[0]))
        case("   taken over with the card's command, the work sits on both", "yes" if set(ids(main, "parents(subject(exact:'finished'))")) == set(ids(main, "default@-")) and len(ids(main, "default@-")) == 2 else "no", "yes")
        main, crew, _, _ = fresh(start=None)
        ok(jj(main, "config", "set", "--repo", "snapshot.auto-track", "all()"))
        crew.make("task", "default@-")
        case("the person's own setting records every new file. Has jj new.txt now?", "yes" if "new.txt" in read(main, "file", "list") else "no", "no")
        if with_git:
            main, crew, _, _ = fresh(start=None)
            ok(jj(main, "status"))
            ok(run(main, "git", "commit", "-q", "-m", "typed in git a moment ago", "mine.txt"))
            folder = Path(crew.records[crew.make("task", "default@-")]["folder"])
            case("git commit in the main folder, which jj hasn't seen. The copy has it", "yes" if ids(folder, "default@- & subject(exact:'typed in git a moment ago')") and set(files_of(folder)) >= {"finished.txt", "mine.txt"} else "no", "yes")
        main, crew, name, folder = fresh()
        (folder / "ignored.txt").write_text("notes\n")
        other = KiroCrew(main, records="records-of-another.json")
        other.make("task", "default@-")
        case("a second Kiro Crew tries the same title", other.said[-1], "not made: something is at that place already")
        case("   the first copy and its ignored file", "as before" if (folder / "ignored.txt").exists() and jj(folder, "status")[0] == 0 else "harmed", "as before")
        if with_git:
            main, crew, _, _ = fresh(start=None)
            folder = main.parent / "repo-wt-task"
            ok(run(main, "git", "worktree", "add", "-q", "--detach", folder))
            shutil.rmtree(folder)
            crew.make("task", "default@-")
            case("only git's entry is left there, from an old worktree", crew.said[-1], "not made: git still has an entry for that place")
            ok(run(main, "git", "worktree", "remove", folder))
            case("   once the person has run the command of the text", "made" if crew.make("task", "default@-") else crew.said[-1], "made")
        main, crew, _, _ = fresh(start=None)
        ok(jj(main, "workspace", "add", "--name", "helper", main.parent / "helper"))
        ok(jj(main.parent / "helper", "restore", "--into", "default@", "--from", "root()", "mine.txt"))
        crew.make("task", "default@-")
        case("the main folder is out of date", crew.said[-1][:42], "not made: Error: The working copy is stale")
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

        main, crew, _ = half_made("identity written")
        for record in crew.records.values():
            record["runs"] = [old.pid, None]
        crew.save()
        again = KiroCrew(main)
        case("Kiro Crew ended, and its command was over before its start was noted", "made" if again.make("task", "default@-") else "; ".join(again.said), "made")

    @part("Someone clears a half-made copy by hand and puts something of their own there, and the disk gives it the same number")
    def same_number():

        def their_file(main, folder):
            folder.mkdir()
            (folder / "notes.txt").write_text("nobody recorded this\n")

        def their_clone(main, folder):
            ok(run(main.parent, "git", "clone", "-q", main.parent / "remote.git", folder))
            ok(run(folder, "git", "commit", "-q", "--allow-empty", "-m", "theirs"))

        def their_jj_clone(main, folder):
            ok(jj(main.parent, "git", "clone", "--no-colocate", main.parent / "remote.git", folder))
            ok(jj(folder, "commit", "-m", "theirs"))

        def their_workspace(main, folder):
            ok(jj(main, "workspace", "add", "--name", "theirs", "-r", "default@-", folder))

        for label, puts in (("a folder with one file", their_file), ("a git clone of the project", their_clone), ("a jj clone of it", their_jj_clone), ("a workspace", their_workspace)):
            main, crew, folder = half_made()
            ok(jj(main, "workspace", "forget", next(n for n in crew.names() if n != "default")))
            shutil.rmtree(folder)
            run(main, "git", "worktree", "prune")
            puts(main, folder)
            before = files_of(folder)
            next(iter(crew.records.values()))["identity"] = identity(folder)
            crew.save()
            again = KiroCrew(main)
            again.clean_up()
            case(f"   {label}", f"{'there' if identity(folder) and files_of(folder) == before else 'GONE'}: {'; '.join(again.said)}", "there: a half-made copy stays, because of what is in it")
        main, crew, folder = half_made()
        (folder / "notes.txt").write_text("nobody recorded this\n")
        KiroCrew(main).clean_up()
        kept = (folder / "notes.txt").exists()
        (folder / "notes.txt").unlink()
        case("   once their file is somewhere else", f"it was kept: {kept}. The same title: {'works' if KiroCrew(main).make('task', 'default@-') else 'not made'}", "it was kept: True. The same title: works")

    @part("The records")
    def the_records():
        main, crew, name, folder = fresh()
        (folder / "newest.txt").write_text("not recorded yet\n")
        older = json.loads(crew.file.read_text())
        for n, (label, text) in enumerate((("missing", None), ("empty", ""), ("half written", crew.file.read_text()[:40]), ("an unknown state", json.dumps({name: {**older[name], "state": "waiting"}})),
                                           ("an older one, from before the copy was ready", json.dumps({name: {**{k: v for k, v in older[name].items() if k not in ("before", "seen")}, "state": "making"}})))):
            crew.file.unlink() if text is None else crew.file.write_text(text)
            again = KiroCrew(main)
            again.clean_up()
            makes = again.make(f"other-{n}", "default@-")
            case(f"   {label}", f"the copy and its newest file {'stay' if (folder / 'newest.txt').exists() else 'ARE GONE'}, another copy: {'made' if makes else again.said[-1]}{'. It says: ' + again.said[0] if again.said else ''}", "the copy and its newest file stay, another copy: made")
            again.said.clear()
            (crew.file.unlink(missing_ok=True))
        crew.file.write_text(json.dumps(older))
        again = KiroCrew(main)
        case("   the right one again", again.remove(name), "kept at step 8: nobody was told")
        main, crew, _, _ = fresh(start=None)
        with ThreadPoolExecutor(3) as three:
            made = list(three.map(lambda i: KiroCrew(main).make(f"at-once-{i}", "default@-"), range(3)))
        case("three programs with the same records make a copy at once", f"{sum(m is not None for m in made)} made, {len(KiroCrew(main).records)} in the records", "3 made, 3 in the records")

    @part("Removing")
    def removing():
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
        (folder / "work.txt").write_text("not recorded\n")
        case("a new file", crew.remove(name), "kept at step 8: nobody was told")
        crew.tell(name, crew.made_in(name, main))
        case("   the person has its ID now", crew.remove(name), "removed")
        case("   what their list says about it", ids(main, 'files("work.txt")', "description.first_line().replace(' ', '_')")[0].replace("_", " "), 'wip: left in the separate copy "task"')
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
        main, crew, name, folder = fresh()
        someone_pushes(main, many=4000)
        ok(jj(folder, "git", "fetch"))
        case(f"nothing but a fetch of {len(ids(folder, 'default@-..main@origin')):,} commits in it", crew.remove(name), "removed")
        main, crew, _, _ = fresh(start=None)
        ok(jj(main, "new", "main", "-m", "a branch that nobody pushed"))
        (main / "branch.txt").write_text("the person's\n")
        ok(jj(main, "bookmark", "create", "feature-x", "-r", "@"))
        ok(jj(main, "new", 'subject(exact:"the person\'s own change")'))
        folder = Path(crew.records[name := crew.make("task", "default@-")]["folder"])
        ok(jj(folder, "new", "feature-x"))
        case("jj new feature-x in it, a branch of the person's from before", crew.remove(name), "removed")
        if with_git:
            main, crew, name, folder = fresh()
            ok(run(main, "git", "switch", "-q", "-c", "mine"))
            ok(run(main, "git", "commit", "-q", "--allow-empty", "-m", "the person's own"))
            case("nothing, and git commit on a branch in the main folder", crew.remove(name), "kept at step 8: nobody was told")
        main, crew, name, folder = fresh()
        ok(jj(main, "new", "main", "-m", "made since then, and left aside"))
        (main / "aside.txt").write_text("the person's\n")
        aside = ids(main, "@")[0]
        ok(jj(main, "new", "main"))
        ok(jj(folder, "new", aside))
        case("jj new in it, on a change that the person made since then and left aside", crew.remove(name), "kept at step 8: nobody was told")
        main, crew, _, _ = fresh(start=None)
        ok(jj(main, "new", "main", "-m", "a shared branch"))
        (main / "shared.txt").write_text("shared\n")
        ok(jj(main, "bookmark", "create", "shared", "-r", "@"))
        ok(jj(main, "git", "push", "--remote", "origin", "--bookmark", "shared"))
        ok(jj(main, "new", "-m", "the person's change on it"))
        (main / "on-it.txt").write_text("the person's\n")
        ok(jj(main, "new"))
        folder = Path(crew.records[name := crew.make("task", "default@-")]["folder"])
        other = main.parent / "other"
        ok(run(main.parent, "git", "clone", "-q", "-b", "shared", main.parent / "remote.git", other))
        ok(run(other, "git", "commit", "-q", "--amend", "-m", "the shared branch, rewritten"))
        ok(run(other, "git", "push", "-q", "-f", "origin", "shared"))
        ok(jj(folder, "git", "fetch"))
        case("a fetch in it, after upstream rewrote the branch below the person's change", crew.remove(name), "kept at step 8: nobody was told")

    @part("Removing, with files that jj doesn't record")
    def removing_with_files():
        main, crew, name, folder = fresh()
        (folder / "ignored.txt").write_text("notes\n")
        case("an ignored file", crew.remove(name), "kept at step 6: not recorded: ignored.txt")
        case("   the folder afterwards", "at its place, and jj works in it" if (folder / "ignored.txt").exists() and jj(folder, "status")[0] == 0 else "not right", "at its place")
        main, crew, name, folder = fresh()
        ok(jj(folder, "config", "set", "--workspace", "snapshot.auto-track", "none()"))
        (folder / "new.txt").write_text("new\n")
        case("a new file, while automatic tracking is off", crew.remove(name), "kept at step 5")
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
        if not with_git:
            main, crew, name, folder = fresh()
            ok(run(folder, "git", "init", "-q"))
            case("someone typed git init in the copy itself", crew.remove(name), "kept at step 6: not recorded: .git/HEAD")

    @part("The folder stays. The command of the text, and what comes after it")
    def the_folder_stays():

        def too_large(main, folder):
            (folder / "large.bin").write_bytes(b"x" * (1024 * 1024 + 1))

        def ignored(main, folder):
            (folder / "ignored.txt").write_text("notes\n")

        def limited(main, folder):
            ok(jj(folder, "sparse", "set", "--clear", "--add", "d0"))

        def list_cut(main, folder):
            ok(jj(folder, "op", "abandon", "..@-"))
            jj(main, "workspace", "update-stale")
            jj(folder, "workspace", "update-stale")

        def moved(main, folder):
            someone_pushes(main)
            ok(jj(main, "git", "fetch"))
            ok(jj(main, "rebase", "-s", "roots(trunk()..mutable())", "-o", "trunk()"))

        for label, happens, wanted in (("a file over 1 MiB", too_large, "kept at step 5"), ("an ignored file", ignored, "kept at step 6"), ("someone limited its checkout", limited, "kept at step 7"),
                                       ("its list of operations was cut", list_cut, "kept at step 8: jj's list of operations can't tell"), ("the person moved all their work onto a newer main", moved, "kept at step 4: Error: The working copy is stale")):
            main, crew, name, folder = fresh()
            happens(main, folder)
            answer = crew.remove(name)
            case(label, answer.split(" (")[0], wanted)
            if happens is too_large:
                (folder / "large.bin").rename(main.parent / "moved-out.bin")
            command = way_out(crew, name, answer)
            shown = f"jj {'-R <its path> ' if '-R' in command else ''}{' '.join(str(w) for w in command if w not in ('-R', folder))}".replace(name, "<name>")
            code = jj(main, *command)[0]
            after = crew.remove(name)
            case(f"   {shown}", f"exit {code}, then: {after}, {left(main, crew)}", f"exit 0, then: {'removed' if happens is moved else 'the folder was gone, the rest is cleared'}, left: nothing")
        main, crew, name, folder = fresh()
        ok(jj(main, "restore", "--from", "root()", "--into", f"{quoted(name)}@", "d0/0.txt"))
        ok(jj(main, *way_out(crew, name, crew.remove(name))))
        case("someone wrote into its change from the main folder. After update-stale", crew.remove(name), "kept at step 8: nobody was told")
        main, crew, name, folder = fresh()
        ignored(main, folder)
        answer = crew.remove(name)
        ok(jj(folder, "workspace", "rename", "renamed"))
        old_name = jj(main, "workspace", "remove", name)
        case("the workspace was renamed since. The command with the old name", f"exit {old_name[0]}, the folder is {'there' if identity(folder) else 'gone'}", "exit 0, the folder is there")
        case("   with the name that jj has now", f"exit {jj(main, *way_out(crew, name, answer))[0]}, the folder is {'there' if identity(folder) else 'gone'}", "exit 0, the folder is gone")
        main, crew, name, folder = fresh()
        ok(jj(main, "workspace", "forget", name))
        case("the person ran jj workspace forget", crew.remove(name), "kept at step 1: jj has another name for this folder: none")
        case("   a command for it", way_out(crew, name, "kept at step 1"), "None")
        main, crew, name, folder = fresh()
        second = crew.make("other", "default@-")
        crew.remove(name)
        crew.remove(second)
        (Path(crew.records[name]["away"]) / "d1").chmod(0o500)
        case("a day later the disk doesn't let one of two folders go", "; ".join(crew.delete_after_a_day()), "repo-wt-task.removed-")
        (Path(crew.records[name]["away"]) / "d1").chmod(0o700)
        case("   the next time", f"{'; '.join(crew.delete_after_a_day())}, records left: {len(crew.records)}", "deleted, records left: 0")
        main, crew, name, folder = fresh()
        crew.remove(name)
        second = crew.make("task", "default@-")
        crew.stop = ("folder renamed", 0)
        try:
            crew.remove(second)
        except Stopped:
            pass
        again = KiroCrew(main)
        answers = again.delete_after_a_day()
        again.clean_up()
        folder = Path(again.records[second]["folder"])
        case("the same title twice, the second one's removal stopped, the first one's day is over", f"{answers[0]}, the second: jj {'works' if not jj(folder, 'status')[0] else 'fails'}{', git ' + ('works' if not run(folder, 'git', 'status')[0] else 'fails') if with_git else ''}", "deleted, the second: jj works" + (", git works" if with_git else ""))
        main, crew, name, folder = fresh()
        main.rename(main.with_name("moved"))
        again = KiroCrew(main)
        case("the person moved the repository", f"{again.remove(name)}. It says: {again.said[-1]}", "kept: the repository isn't at its place any more")
        main.with_name("moved").rename(main)
        case("   it's back", KiroCrew(main).remove(name), "removed")

    @part("Something arrives while Kiro Crew removes it")
    def something_arrives():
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
        case("a program makes the old folder again", f"{answer}, its file is there: {kept}, a day later: {crew.delete_after_a_day()[0]}, {left(main, crew)}", f"removed, its file is there: True, a day later: deleted, left: {'git' + chr(39) + 's entry' if with_git else 'nothing'}")
        shutil.rmtree(folder)
        if with_git:
            crew.make("task", "default@-")
            case("   the same title, once that folder is gone", crew.said[-1], "not made: git still has an entry for that place")
            ok(run(main, "git", "worktree", "remove", folder))
        case("   the same title in the end", "works" if crew.make("task", "default@-") else crew.said[-1], "works")
        main, crew, name, folder = fresh()
        (folder / "ignored.txt").write_text("notes\n")
        case("the same, and the copy has to stay", crew.remove(name, meanwhile=makes_it_again), "kept at step 6: not recorded: ignored.txt, under its new name")
        away = Path(crew.records[name]["away"])
        shutil.rmtree(folder)
        crew.clean_up()
        case("   once the old place is free", "the copy is back" if (folder / "ignored.txt").exists() and not away.exists() and crew.records[name]["state"] == "made" else "not back", "the copy is back")

    @part("Names and lists that someone else changed")
    def names_and_lists():
        main, crew, name, folder = fresh()
        second = crew.make("other", "default@-")
        folder2 = Path(crew.records[second]["folder"])
        (folder2 / "ignored.txt").write_text("nowhere else\n")
        for where, new in ((folder, "between"), (folder2, name), (folder, second)):
            ok(jj(where, "workspace", "rename", new))
        case("two copies swapped their names", crew.remove(name)[:58] + "...", "kept at step 1: jj has another name for this folder: other")
        case("   the other one's ignored file", "there" if (folder2 / "ignored.txt").exists() else "gone", "there")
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

    @part("Taking the work over with the card's commands, by what the agent typed in the copy. Each line has the person's side twice: as it was, and changed since")
    def taking_over():

        def taken_over(turn, busy):
            main, crew, _, _ = fresh(start=None)
            changes = set(ids(main, "all()"))
            name = crew.make("task", "default@-")
            folder = Path(crew.records[name]["folder"])
            for step in TURNS[turn]:
                if step == "fix":
                    the_agents_fix(folder)
                elif step == "work":
                    (folder / "work.txt").write_text("work\n")
                elif step == "news":
                    someone_pushes(main)
                else:
                    ok(jj(folder, *step.split()))
            before = files_of(folder)
            crew.turn_ended(name)
            problems = [] if files_of(folder) == before else ["the copy's files changed"]
            theirs = set(ids(main, "default@-", "commit_id"))
            if busy:
                (main / "finished.txt").write_text(FINISHED.replace("five", "five, by the person"))
                ok(jj(main, "squash", "-u"))
            card, work = crew.card(name), crew.made_in(name, main)
            crew.tell(name, work)
            for command in card:
                ok(jj(main, *command))
            text = read(main, "file", "show", "-r", "fix-login", "finished.txt")
            touched = {f for w in work for f in read(main, "diff", "--name-only", "-r", w).splitlines()}
            problems += ["the fix isn't in it"] if "fix" in TURNS[turn] and "fixed by the agent" not in text else []
            problems += ["the person's line isn't in it"] if busy and "by the person" not in text else []
            problems += [f"more in it than the agent's files: {', '.join(sorted(touched - {'finished.txt', 'work.txt'}))}"] if touched - {"finished.txt", "work.txt"} else []
            problems += ["a conflict"] if ids(main, "fix-login & conflicts()") else []
            problems += ["not on the person's work"] if not ids(main, "default@- & ::fix-login") else []
            problems += ["the person's change isn't as they left it"] if not busy and set(ids(main, "default@-", "commit_id")) != theirs else []
            answer = crew.remove(name)
            stale = "is stale" in answer
            if stale:
                ok(jj(main, *way_out(crew, name, answer)))
                answer = crew.remove(name)
            problems += [answer] if answer != "removed" else []
            crew.delete_after_a_day()
            more = set(ids(main, "all()")) - changes - set(work) - set(ids(main, "main@origin | default@"))
            problems += [f"left behind: {', '.join(subjects(main, ' | '.join(more)))}"] if more else []
            problems += [f"{len(crew.records)} record left"] if crew.records else []
            return ("right" if not problems else "WRONG: " + "; ".join(problems)) + (", after the text for a folder that is out of date" if stale else "")

        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(lambda job: taken_over(*job), [(turn, busy) for turn in TURNS for busy in (False, True)]))
        for n, turn in enumerate(TURNS):
            two = results[2 * n:2 * n + 2]
            case(turn, " | ".join(two), "right" if all(r.startswith("right") for r in two) else "right | right")

    @part("What can come between")
    def between():
        for label, command in (("a rebase of all their work after a fetch, jj rebase -s 'roots(trunk()..mutable())'", ("rebase", "-s", "roots(trunk()..mutable())", "-o", "trunk()")), ("jj abandon of the start", ("abandon",))):
            main, crew, name, folder = fresh()
            finish_work(folder)
            crew.turn_ended(name)
            the_agents_fix(folder)
            ok(jj(folder, "status"))
            (folder / "newest.txt").write_text("not recorded yet\n")
            someone_pushes(main)
            ok(jj(main, "git", "fetch"))
            before = files_of(folder)
            ok(jj(main, *command, *([f"change_id({crew.records[name]['own start']})"] if len(command) == 1 else [])))
            stopped = "stops" if jj(folder, "status")[0] else "goes on"
            bring_up_to_date(folder)
            after = files_of(folder)
            whole = all(after.get(f) == before[f] for f in ("work.txt", "newest.txt")) and ("fixed by the agent" in after.get("finished.txt", ""))
            crew.turn_ended(name)
            work = crew.made_in(name, main)
            crew.tell(name, work)
            ok(jj(main, *crew.card(name)[0]))
            on_top = "with nothing but the agent's files" if {f for w in work for f in read(main, "diff", "--name-only", "-r", w).splitlines()} == {"finished.txt", "work.txt", "newest.txt"} and not ids(main, "conflicts()") else "WRONG"
            case(f"the person runs {label}", f"jj in the copy {stopped}. After the commands of the texts the agent's files are {'all there' if whole else 'NOT all there'}, taken over {on_top}", "jj in the copy stops. After the commands of the texts the agent's files are all there, taken over with nothing but the agent's files")

        main, crew, name, folder = fresh()
        finish_work(folder)
        someone_pushes(main)
        ok(jj(main, "git", "fetch"))
        ok(jj(main, "rebase", "-b", "@", "-o", "trunk()"))
        case("the person runs a rebase of one line of work, jj rebase -b @", f"jj in the copy {'stops' if jj(folder, 'status')[0] else 'goes on'}", "jj in the copy goes on")
        main, crew, name, folder = fresh()
        finish_work(folder)
        crew.turn_ended(name)
        work = crew.made_in(name, main)
        crew.tell(name, work)
        crew.remove(name)
        crew.delete_after_a_day()
        own = crew.records[name]["own start"]
        crew.clean_up()
        waits = f"the start is {'there' if ids(main, f'change_id({own})') else 'gone'}"
        ok(jj(main, "rebase", "-s", work[0], "-o", "default@-"))
        crew.clean_up()
        case("nobody took it over before the folder was deleted", f"{waits}. Somebody does, later: the start is {'there' if ids(main, f'change_id({own})') else 'gone'}, records left: {len(crew.records)}", "the start is there. Somebody does, later: the start is gone, records left: 0")
        main, crew, name, folder = fresh()
        ok(jj(main, "bookmark", "create", "a-name", "-r", f"change_id({crew.records[name]['own start']})"))
        crew.remove(name)
        case("somebody gave the start a bookmark", f"a day later: {crew.delete_after_a_day()[0]}, the bookmark is {'there' if ids(main, 'present(a-name)') else 'gone'}", "a day later: deleted, the bookmark is there")
        for label, first in (("the place, then a branch name, as on the card", False), ("the name first", True)):
            main, crew, name, folder = fresh()
            finish_work(folder)
            crew.turn_ended(name)
            place, named = crew.card(name)
            ok(jj(main, *named))
            if not first:
                ok(jj(main, *place))
            ok(jj(main, "git", "push", "--remote", "origin", "--bookmark", "fix-login"))
            sent = subjects(main, "", main.parent / "remote.git")
            case(f"{label}, then jj git push. On the remote", ", ".join(sent), 'finished, private: start of the separate copy "task"' if first else "finished, the person's finished change")
        main, crew, name, folder = fresh()
        finish_work(folder)
        work = ids(folder, "@-")[0]
        private = """--config=git.private-commits="description('wip:*') | description('private:*')\""""
        answer = jj(folder, "git", "push", "--dry-run", "-c", work, private)[2]
        case("the agent pushes it from the copy, with the setting that jj's help shows", "refused" if "since it is private" in answer else answer.splitlines()[-1], "refused")
        ok(jj(folder, "rebase", "-s", work, "-o", "trunk()"))
        ok(jj(folder, "bookmark", "create", "fix-login", "-r", work))
        ok(jj(folder, "git", "push", "--remote", "origin", "--bookmark", "fix-login"))
        case("   it moves its work first: jj rebase -s <its first change> -o 'trunk()'", ", ".join(subjects(main, "", main.parent / "remote.git")), "finished")

    @part("While three agents work in workspaces of their own")
    def busy():
        case("8 copies made and removed beside them", beside_busy_agents(with_git, 8), "8 made, 8 removed")

    with ThreadPoolExecutor(len(parts)) as pool:
        results = list(pool.map(lambda running: running(), parts))
    return [f"\n## {'With' if with_git else 'Without'} .git", *(line for lines, _ in results for line in lines)], [title for _, wrong in results for title in wrong]


def beside_busy_agents(with_git, copies):
    """jj then often has two newest operations when a read comes."""
    main, stop, joined = repository(LAB / f"busy-{with_git}" / "repo", with_git), threading.Event(), len(JOINED)
    places = [main.parent / f"agent{i}" for i in range(3)]
    for place in places:
        ok(jj(main, "workspace", "add", "--name", place.name, "-r", "default@-", "--colocate" if with_git else "--no-colocate", place))

    def agent(place):
        for i in itertools.count():
            if stop.is_set():
                return
            (place / "notes.txt").write_text(f"{i}\n")
            jj(place, *(("describe", "-m", f"step {i}") if i % 3 else ("commit", "-m", f"done {i}")))
            time.sleep(random.uniform(0.2, 1))

    threads = [threading.Thread(target=agent, args=(place,)) for place in places]
    for thread in threads:
        thread.start()
    outcomes, crew = Counter(), KiroCrew(main)
    for i in range(copies):
        name = crew.make(f"t{i}", "default@-")
        outcomes["made" if name else crew.said[-1]] += 1
        if name:
            folder = Path(crew.records[name]["folder"])
            (folder / "work.txt").write_text(f"work {i}\n")
            jj(folder, "commit", "-m", "finished")
            crew.turn_ended(name)
            crew.tell(name, crew.made_in(name, main))
            outcomes[crew.remove(name)] += 1
    stop.set()
    for thread in threads:
        thread.join()
    return f"{', '.join(f'{count} {what}' for what, count in outcomes.items())}. Two newest operations were joined {'at least once' if len(JOINED) > joined else 'never'}"


# --- every stop ---------------------------------------------------------------------------------------------------------

EDITED = ", beside an edit"
MAKERS = ("jj workspace add", "jj workspace add" + EDITED, "jj restore", "jj commit", "jj sparse reset")
REMOVERS = ("jj status", "jj restore, for the start", "jj describe", "jj workspace forget", "git worktree remove", "jj abandon")
ORDER = ("record written", "folder made", "identity written", "jj workspace add", "jj workspace add" + EDITED, "workspace added", "start noted", "jj restore", "own start filled", "jj commit", "jj new <start>",
         "current change made", "jj sparse reset", "files written", "removal noted", "folder renamed", "jj status", "jj restore, for the start", "checks passed", "jj describe", "jj workspace forget", "name forgotten",
         "git worktree remove", "git's entry dropped", "jj abandon", "own start dropped")


def lock_files(main):
    """Locks of git's own that a killed command left. jj's end with the process."""
    return sorted(str(p.relative_to(main)) for store in (main / ".git", main / ".jj/repo/store/git") for p in store.rglob("*.lock") if "keep" not in p.parts)


def work_in(crew, main, name, label):
    """Something finished, or folded into the copy's start when that step is tested. And a file that nobody recorded."""
    folder = Path(crew.records[name]["folder"])
    (folder / "work.txt").write_text("work\n")
    ok(jj(folder, *(("squash", "-u") if label == "jj restore, for the start" else ("commit", "-m", "finished"))))
    (folder / "newest.txt").write_text("not recorded\n")
    crew.tell(name, crew.made_in(name, main) + ids(main, f"{quoted(name)}@"))


def one_stop(with_git, label, n):
    main = LAB / f"{'g' if with_git else 'j'}-{ORDER.index(label)}-{n}" / "repo"
    shutil.copytree(LAB / f"template-{with_git}", main.parent, symlinks=True)
    edited, removing = label.endswith(EDITED), ORDER.index(label) > ORDER.index("files written")
    if edited:
        (main / "mine.txt").write_text("mine, and not recorded yet\n")
    side = "change_id" if edited else "commit_id"
    before, changes, trouble, wrong = persons_side(main, side), set(ids(main, "all()")), [], []
    start = "trunk()" if label == "jj new <start>" else "default@-"
    crew = KiroCrew(main, (label.removesuffix(EDITED), n))
    try:
        name = crew.make("task", start)
        if removing:
            if label not in ("jj abandon", "own start dropped"):
                work_in(crew, main, name, label)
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
    if "stale" in jj(main, "--no-integrate-operation", "status", LEAVE_NEW_FILES)[2]:
        trouble.append("the person's own folder is out of date, and they run the commands of the texts")
        bring_up_to_date(main)
        before = (before[0], *persons_side(main, side)[1:])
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
                ok(jj(main, *way_out(crew, name, answer)))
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
        time.sleep(1.1)  # as above
        trouble.append("a second try works")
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
    if persons_side(main, side) != before:
        wrong.append("the person's side changed")
    shutil.rmtree(main.parent, ignore_errors=True)
    return label, n, "right" if not wrong else "WRONG: " + "; ".join(wrong), "; ".join(trouble)


def changes_to_the_disk(with_git, label):
    """How many this command makes. Counted in a run that nothing stops."""
    main, log = LAB / f"count-{with_git}-{ORDER.index(label)}" / "repo", LAB / f"log-{with_git}-{ORDER.index(label)}"
    shutil.copytree(LAB / f"template-{with_git}", main.parent, symlinks=True)
    if label.endswith(EDITED):
        (main / "mine.txt").write_text("mine, and not recorded yet\n")

    class Counting(KiroCrew):
        def do(self, this, name, folder, *args, program=None):
            if this != label.removesuffix(EDITED):
                return super().do(this, name, folder, *args, program=program)
            settings = [] if program else [MARK] + ([LEAVE_NEW_FILES] if folder == self.main else [])
            return super().do(this, name, folder, *args, *settings, program=[STOP_AT, "0", str(log), *(program or [JJ, "--no-pager", "--color=never"])])

    crew = Counting(main)
    name = crew.make("task", "trunk()" if label == "jj new <start>" else "default@-")
    if label in REMOVERS and label != "jj abandon":
        work_in(crew, main, name, label)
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
                    print(f"  {label:<32} {at:<26} {count:>4} x {verdict}{': ' + trouble if trouble else ''}")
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
