"""One change has two versions, a folder is out of date, or a conflict sits in a change further down. Do the commands in the texts put it right?

    python3 two_versions.py <jj program> <new empty folder>

Every case runs with and without .git, as fast as possible and with more than a second between the commands, as when people work: jj notes whole seconds.
"4 of 4" are these four runs. Where they differ, each result has its own line, with what those runs have in common.
"""

import json
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import count, product

from base import Lab, first_line

lab = Lab(sys.argv[1], sys.argv[2])
top, git, read = lab.top, lab.git, lab.read
print(lab.version())
seed, numbers = top / "seed", count()
git(top, "init", "-q", str(seed))
(seed / ".gitignore").write_text("*.log\n")
(seed / "a.txt").write_text("a\n")
(seed / "b.txt").write_text("b\n")
LONG = [str(n) for n in range(1, 10)]
for name in ("login", "page"):
    (seed / f"{name}.txt").write_text("\n".join(LONG) + "\n")
git(seed, "add", ".")
git(seed, "commit", "-q", "-m", "base")
theirs = top / "theirs"
git(top, "clone", "-q", str(seed), str(theirs))
for name in ("login", "page"):
    (theirs / f"{name}.txt").write_text("\n".join(["1, theirs", *LONG[1:]]) + "\n")
git(theirs, "commit", "-q", "-a", "-m", "theirs")
RUNS = list(product(("fast", "a second apart"), ("with .git", "without .git")))


def jj(where, *words, ok=True):
    if where.name.startswith("slow"):
        time.sleep(1.1)
    return lab.jj(where, *words, ok=ok)


def new_name(run):
    return f"{'fast' if run[0] == 'fast' else 'slow'}-{next(numbers)}"


def clone(source, folder, run):
    jj(top, "git", "clone", "--colocate" if run[1] == "with .git" else "--no-colocate", str(source), str(folder))


def lines(where, revset, field):
    """Lowest change first."""
    return read(where, "log", "--no-graph", "--reversed", "-r", revset, "-T", f'{field} ++ "\\n"').splitlines()


def ids(where, revset):
    return lines(where, revset, "change_id.short(8)")


def newest_operation(where):
    return read(where, "op", "log", "-n1", "--no-graph", "-T", "id")


def save(folder, **texts):
    """save(copy, new="first") writes new.txt. None deletes the file."""
    for name, text in texts.items():
        path = folder / f"{name}.txt"
        path.unlink() if text is None else path.write_text(f"{text}\n")
    return texts


def compared(folder, newest):
    """The files that aren't on the disk as they were saved last."""
    said = []
    for name, text in newest.items():
        path = folder / f"{name}.txt"
        now = path.read_text().removesuffix("\n") if path.exists() else None
        if now != text:
            said.append(f"{name}.txt " + ("is gone" if now is None else "is back" if text is None else "has both texts, with marks" if "<<<<" in now and text in now else "has another text"))
    return ", ".join(said) or "every file as last saved"


def why(done):
    line = next((line.removeprefix("Error: ") for line in done.stderr.splitlines() if line.startswith(("Could not", "Error"))), "")
    return re.sub(r"[0-9a-f]{12,}|(?<=change_id\()\w+", "<ID>", line)


def show(label, answers, width=0, indent=6):
    """answers: [(what this run was, its result)]. One line for each result."""
    groups = {}
    for key, text in answers:
        groups.setdefault(text, []).append(key)
    for text, keys in groups.items():
        common = [", ".join(sorted({k[i] for k in keys})) for i in range(len(keys[0])) if {k[i] for k in keys} != {k[i] for k, _ in answers}]
        print(f"{' ' * indent}{label:{width}} {len(keys):2} of {len(answers)}{' (' + '; '.join(common) + ')' if common else ''}: {text}")
        label = ""


def everywhere(jobs, work):
    with ThreadPoolExecutor(8) as busy, ThreadPoolExecutor(48) as waiting:
        done = [(job, (busy if "fast" in job else waiting).submit(work, *job)) for job in jobs]
        return [(job, answer.result()) for job, answer in done]


# 1. The current change

def world(run):
    name = new_name(run)
    repo, copy = top / name, top / f"{name}-copy"
    clone(seed, repo, run)
    save(repo, shared="one")
    jj(repo, "commit", "-m", "the person's change")
    jj(repo, "workspace", "add", "--name", "copy", "-r", "@-", str(copy))
    return repo, copy


def person(repo, **texts):
    save(repo, **texts)
    jj(repo, "squash", "-u")


def new_file(repo, copy):
    newest = save(copy, new="new")
    person(repo, other="other")
    return newest


def recorded_before(repo, copy):
    save(copy, new="first")
    jj(copy, "status")
    newest = save(copy, new="second", late="late")
    person(repo, other="other")
    return newest


def same_line(repo, copy):
    newest = save(copy, shared="one, by the agent")
    person(repo, shared="one, by the person")
    return newest


def deleted(repo, copy):
    newest = save(copy, shared=None, new="new")
    person(repo, other="other")
    return newest


def another_text(repo, copy):
    """The person gives the copy's change a text, from the main folder, while the copy has edits that aren't recorded."""
    save(copy, new="first")
    jj(copy, "describe", "-m", "the agent's text")
    newest = save(copy, new="second")
    jj(repo, "describe", "-r", "copy@", "-m", "the person's text")
    person(repo, other="other")
    return newest


def both_texts(repo, copy):
    """Two versions with different texts and the same files, made by two commands at the same moment."""
    newest = save(copy, new="first")
    jj(copy, "describe", "-m", "the agent's text")
    before = newest_operation(copy)
    jj(copy, "describe", "-m", "a better text")
    jj(repo, f"--at-operation={before}", "describe", "-r", "copy@", "-m", "the person's text")
    return newest


def another_parent(repo, copy):
    """The person rebases the copy's change onto main at the moment when the agent records more."""
    save(copy, new="first")
    jj(copy, "describe", "-m", "the agent's text")
    before = newest_operation(copy)
    newest = save(copy, new="second")
    jj(copy, "status")
    jj(repo, f"--at-operation={before}", "rebase", "-r", "copy@", "-o", "main")
    return newest


def three(repo, copy):
    newest = save(copy, new="first")
    person(repo, other="other")
    jj(copy, "workspace", "update-stale", ok=False)
    newest |= save(copy, more="more")
    person(repo, other="other, again")
    return newest


CASES = {"a new file, not recorded": new_file, "recorded once, then newer edits": recorded_before, "both changed the same line": same_line, "the copy deleted a file": deleted,
         "the person gave it another text": another_text, "two texts, the same files": both_texts, "one version moved to another parent": another_parent, "it happened twice, three versions": three}
LATER = ("nothing saved since", "more saved, jj status", "more saved, not recorded")
WAYS = ("converge alone", "squash alone", "converge, and the squash if it fails", "the same with the forms of part 3")


def text_a(copy, this, way):
    converge, squash = ("converge", "--no-interactive"), ("squash", "-u", "--from", f"change_id({this}) ~ @", "--into", "@")
    if way == WAYS[3]:
        converge, squash = (*converge, "-r", f"change_id({this})"), ("squash", "-u", "--from", f"change_id({this}) ~ ::@", "--into", f"change_id({this}) & ::@")
    ran = [jj(copy, *(squash if way == WAYS[1] else converge), ok=False)]
    if way in WAYS[2:] and ran[0].returncode:
        ran.append(jj(copy, *squash, ok=False))
    return ran


def exits(ran):
    return "exit " + ", then ".join(f"{done.returncode}{' (' + why(done).rstrip('.') + ')' if done.returncode else ''}" for done in ran)


def current(case, way, later, *run):
    repo, copy = world(run)
    newest = CASES[case](repo, copy)
    stale = "stale" in jj(copy, "status", ok=False).stderr
    if stale:
        jj(copy, "workspace", "update-stale", ok=False)
    this = ids(copy, "@")[0]
    versions = lambda: len(lines(copy, f"change_id({this})", "commit_id"))
    head = f"{'the folder was stale' if stale else 'not stale'}, {versions()} versions, {compared(copy, newest)}"
    if later != LATER[0]:
        newest |= save(copy, after="saved after the text was shown", a="a, edited after the text was shown")
    if later == LATER[1]:
        jj(copy, "status")
    ran = text_a(copy, this, way)
    left, files = versions(), compared(copy, newest)
    text = " ".join(lines(copy, "@", "description.first_line()"))
    twice = None
    if way == WAYS[2] and len(ran) == 1:
        again = jj(copy, "squash", "-u", "--from", f"change_id({this}) ~ @", "--into", "@", ok=False)
        twice = "Nothing changed." in again.stderr and (versions(), compared(copy, newest)) == (left, files)
    return {"head": head, "said": f"{exits(ran)}; versions left: {left}; {files}{'; its text: ' + text if text else ''}", "joined": left == 1, "files": files, "twice": twice}


print("\n## 1. The current change has two versions")
print("   converge: jj converge --no-interactive. The squash: jj squash -u --from \"change_id(<ID>) ~ @\" --into @")
print("   The forms of part 3: jj converge --no-interactive -r \"change_id(<ID>)\", then jj squash -u --from \"change_id(<ID>) ~ ::@\" --into \"change_id(<ID>) & ::@\"")
print(f"   12 runs each: the four, with {LATER[0]}, with more files saved after the text was shown and recorded by jj status, and with more saved and not recorded")
answers = everywhere([(case, way, later, *run) for case in CASES for way in WAYS for later in LATER for run in RUNS], current)
for case in CASES:
    mine = [(job, got) for job, got in answers if job[0] == case]
    print(f"   {case}: {'; or '.join(dict.fromkeys(got['head'] for _, got in mine))}")
    for way in WAYS:
        show(way, [(job[2:], got["said"]) for job, got in mine if job[1] == way], 36)
print("   In all:")
for way in WAYS:
    got = [answer for job, answer in answers if job[1] == way]
    marks = sum("marks" in answer["files"] and job[0] != "both changed the same line" for job, answer in answers if job[1] == way)
    print(f"      {way:36} one version left in {sum(a['joined'] for a in got)} of {len(got)}; of these, a file isn't as last saved in {sum(a['joined'] and any(w in a['files'] for w in ('gone', 'another', 'back')) for a in got)}, "
          f"and has marks although only the copy had edited it in {marks}")
twice = [answer["twice"] for _, answer in answers if answer["twice"] is not None]
print(f"      the squash after a converge that worked: it says \"Nothing changed.\" and changes nothing in {sum(twice)} of {len(twice)}")


# 2. The price of jj workspace update-stale

BIG = "x" * (1024 * 1024 + 1)
KINDS = {"a.txt": "a file that jj knows, edited", "b.txt": "a file that jj knows, deleted", "new.txt": "a new file", "notes/deep.txt": "a new file in a new folder",
         "draft.txt": "a new file, recorded, then edited again", "kept.txt": "a new file, recorded, not edited since", "big.txt": "a new file over 1 MiB", "debug.log": "an ignored file"}


def price(recorded, *run):
    repo, copy = world(run)
    if recorded == "something recorded before":
        save(copy, draft="first", kept="kept")
        jj(copy, "status")
        save(copy, draft="second")
    (copy / "notes").mkdir()
    for name, text in (("notes/deep.txt", "deep\n"), ("big.txt", BIG), ("debug.log", "log\n"), ("new.txt", "new\n"), ("a.txt", "a, edited\n")):
        (copy / name).write_text(text)
    (copy / "b.txt").unlink()
    look = lambda: {name: (copy / name).read_text() if (copy / name).exists() else None for name in KINDS}
    newest = look()
    person(repo, other="other")
    jj(copy, "workspace", "update-stale", ok=False)
    this, after = ids(copy, "@")[0], look()
    other = lines(copy, f"change_id({this}) ~ @", "commit_id.short(8)")
    log = jj(copy, "log").stdout
    seen = len(other) == 1 and other[0] in log and log.count("(divergent)") == 2
    second = {name: lab.jj(copy, "--ignore-working-copy", "file", "show", "-r", other[0], f'root:"{name}"', ok=False) for name in KINDS}
    ran = text_a(copy, this, WAYS[2])
    end, answer = look(), {}
    for name, text in newest.items():
        if name in ("draft.txt", "kept.txt") and text is None:
            continue
        there = second[name].stdout if not second[name].returncode else None
        answer[name] = (("stays as it is" if after[name] == text else "LEAVES the disk" if after[name] is None else "comes back" if text is None else "gets its older text back"),
                        "deleted there too" if text is None and there is None else "yes" if there == text else "no",
                        "as last saved" if end[name] == text else "NOT as last saved")
    return seen, exits(ran), answer


print("\n## 2. The price of jj workspace update-stale. Nothing here was recorded since the edit. Then the commands of part 1: converge, and the squash if it fails")
answers = everywhere([(recorded, *run) for recorded in ("something recorded before", "nothing recorded before") for run in RUNS], price)
print(f"   jj log shows both versions, marked (divergent): {sum(got[0] for _, got in answers)} of {len(answers)}")
show("the commands:", [(job, got[1]) for job, got in answers], 13, 3)
print(f"   {'':42} {'after update-stale':26} {'in the second version':23} after the commands")
for name, kind in KINDS.items():
    rows = Counter(got[2][name] for _, got in answers if name in got[2])
    for (disk, second, end), n in rows.items():
        print(f"   {kind:42} {disk:26} {second:23} {end} ({n} of {sum(rows.values())})")


# 3. A change below the current one

STACK = (("Fix the login", "fix"), ("Add a test", "test"))


def fetched(changes, on_main=False):
    def make(run):
        """The changes are pushed. Then another computer and this one add a file to each, and this one fetches. on_main: the other computer pushed to main."""
        name = new_name(run)
        here, there, bare = top / name, top / f"{name}-there", top / f"{name}.git"
        git(top, "clone", "-q", "--bare", str(seed), str(bare))
        clone(bare, here, run)
        newest = {}
        for title, file in STACK[:changes]:
            newest |= save(here, **{file: title})
            jj(here, "commit", "-m", title)
        jj(here, "bookmark", "create", "topic", "-r", "@-")
        jj(here, "git", "push", "--bookmark", "topic")
        clone(bare, there, run)
        jj(there, "bookmark", "track", "topic", "--remote", "origin")
        for (title, file), change in zip(STACK, ids(here, "trunk()..@-")):
            jj(there, "edit", change)
            theirs_too = save(there, **{f"{file}-there": "there"})
            newest |= {} if on_main else theirs_too
            jj(there, "status")
            newest |= save(here, **{f"{file}-here": "here"})
            jj(here, "squash", "-u", "--into", change)
        if on_main:
            jj(there, "bookmark", "set", "main", "-r", "@")
        jj(there, "git", "push", "--bookmark", "main" if on_main else "topic")
        newest |= save(here, now="now")
        jj(here, "git", "fetch")
        return here, newest
    return make


def finished(run):
    """The current change had two versions, and was finished with jj commit like that."""
    repo, copy = world(run)
    newest = new_file(repo, copy)
    jj(copy, "workspace", "update-stale")
    newest |= save(copy, more="more")
    jj(copy, "commit", "-m", "Fix the login")
    newest |= save(copy, now="now")
    return copy, newest


def same_moment(run):
    """One command adds a file to the lowest change, another one gives that change a new text, at the same moment."""
    repo = top / new_name(run)
    clone(seed, repo, run)
    newest = {}
    for title, file in STACK:
        newest |= save(repo, **{file: title})
        jj(repo, "commit", "-m", title)
    newest |= save(repo, now="now")
    jj(repo, "describe", "-m", "in progress")
    low, before = ids(repo, "@--")[0], newest_operation(repo)
    newest |= save(repo, more="more")
    jj(repo, "squash", "-u", "--into", low, "more.txt")
    jj(repo, f"--at-operation={before}", "describe", "-r", low, "-m", "Fix the login, a better text")
    jj(repo, "status", ok=False)
    return repo, newest


def in_another_stack(run):
    here, _ = fetched(1)(run)
    jj(here, "new", "main")
    return here, save(here, now="now, on main")


ON_MAIN, ELSEWHERE = "one change below, and after a fetch its other version is on main", "one change that isn't below the current one but in another stack, after a fetch"
BELOW = {"one change below, after a fetch": fetched(1), "one change below: it had two versions when jj commit finished it": finished, "two changes below, after a fetch": fetched(2),
         "two commands at the same moment: two changes below and the current one": same_moment, ON_MAIN: fetched(1, on_main=True), ELSEWHERE: in_another_stack}
CONVERGE_THIS, SQUASH = ("converge", "--no-interactive", "-r", "change_id({0})"), ("squash", "-u", "--from", "change_id({0}) ~ ::@", "--into", "change_id({0}) & ::@")
FORMS = {"converge": [("converge", "--no-interactive")], "converge -r": [CONVERGE_THIS], "the squash": [SQUASH], "converge -r, and the squash if it fails": [CONVERGE_THIS, SQUASH],
         "the squash with --into @": [("squash", "-u", "--from", "change_id({0}) ~ @", "--into", "@")], "a new ID": [("metaedit", "--update-change-id", "-r", "change_id({0}) & ::@")],
         "the squash into the newer one": [("squash", "-u", "--from", "change_id({0}) ~ latest(change_id({0}))", "--into", "latest(change_id({0}))")]}
ONE_BY_ONE, ONLY = ("converge -r", "the squash", "converge -r, and the squash if it fails"), {"a new ID": ON_MAIN, "the squash into the newer one": ELSEWHERE}


def below(world_name, form, *run):
    where, newest = BELOW[world_name](run)
    todo, shown = ("divergent()", 'mutable() & description(substring:"Fix the login")') if world_name == ELSEWHERE else ("divergent() & (trunk()..@-)", "trunk()..@")
    history = lambda: " < ".join(line.removesuffix(": ") for line in lines(where, shown, 'if(current_working_copy, "(the current one)", description.first_line()) ++ ": " ++ self.diff().files().map(|f| f.path()).join(" ")')) or "Fix the login is gone"
    title = 'if(description, description.first_line(), "(no text)")'
    versions = lambda: f"two versions: {', '.join(dict.fromkeys(lines(where, 'divergent()', title))) or 'none'}"
    head, ran = f"{versions()}; {compared(where, newest)}; {history()}", []
    while (left := ids(where, todo)) and len(ran) < 8:
        for words in FORMS[form]:
            ran.append(jj(where, *[word.format(left[0]) for word in words], ok=False))
            if not ran[-1].returncode:
                break
        if ran[-1].returncode or form not in ONE_BY_ONE:
            break
    said = exits(ran)
    if form in ONE_BY_ONE[1:] and len(lines(where, f"change_id({ids(where, '@')[0]})", "commit_id")) > 1:
        said += f"; then the current one, as in part 1: {exits(text_a(where, ids(where, '@')[0], WAYS[2]))}"

    def push():
        done = jj(where, "git", "push", "--bookmark", "topic", "--dry-run", ok=False)
        moves = re.search(r"topic \[(.*?) (?:from|to) ", done.stderr)
        return f"refused, {why(done)}" if done.returncode else f"goes ({moves[1]})" if moves else first_line(done)

    pushed = f"; a push (dry run): {push()}" if "fetch" in world_name and world_name != ON_MAIN else ""
    if "conflicted" in pushed and not lines(where, "divergent()", "commit_id"):
        jj(where, "bookmark", "set", "topic", "-r", shown if world_name == ELSEWHERE else "@-")
        pushed += f"; after jj bookmark set topic -r <the joined change>: {push()}"
    return head, f"{said}; {versions()}; {compared(where, newest)}; {history()}{pushed}"


print("\n## 3. A change below the current one has two versions. Lowest first, then the next one")
for name, commands in FORMS.items():
    if len(commands) == 1:
        print(f"   {name}: jj {' '.join(f'{chr(34)}{w}{chr(34)}' if '(' in w else w for w in commands[0]).replace('{0}', '<ID>')}")
answers = everywhere([(name, form, *run) for name in BELOW for form in FORMS if ONLY.get(form, name) == name for run in RUNS], below)
for name in BELOW:
    mine = [(job, got) for job, got in answers if job[0] == name]
    print(f"   {name}\n      {'before:':39} {'; or '.join(dict.fromkeys(got[0] for _, got in mine))}")
    for form in dict.fromkeys(job[1] for job, _ in mine):
        show(form, [(job[2:], got[1]) for job, got in mine if job[1] == form], 39)


# 4. A conflict further down

STORIES = {"one file": [("Fix the login", {"login": 0}), ("Add a test", {"test": 0})],
           "one file, and the change in between edits another line of it": [("Fix the login", {"login": 0}), ("Add a test", {"login": 8})],
           "two files, from two changes": [("Fix the login", {"login": 0}), ("New page", {"page": 0}), ("Add a test", {"test": 0})],
           "two files, and the lower change also edits the other file, without a conflict": [("Fix the login", {"login": 0, "page": 8}), ("New page", {"page": 0}), ("Add a test", {"test": 0})]}
CONFLICTS = "conflicts() & (trunk()..@)"
ONE_ROOT, OWN = "the root of all conflicts", "its own lowest change"
FROM = "--from the first change above that hasn't got it, --into " + OWN


def conflicts_in(where):
    """Lowest change first: [ID, its files in conflict]."""
    return [json.loads(line) for line in lines(where, CONFLICTS, '"[" ++ json(change_id.short(8)) ++ "," ++ json(self.conflicted_files().map(|f| f.path())) ++ "]"')]


def lowest_for_each(where):
    found = {}
    for change, files in conflicts_in(where):
        for file in files:
            found.setdefault(file, change)
    return found


def titles(where, changes):
    return [lines(where, change, 'if(current_working_copy, "(the current one)", description.first_line())')[0] for change in changes]


def in_conflict(run, story):
    name = new_name(run)
    here, bare = top / name, top / f"{name}.git"
    git(top, "clone", "-q", "--bare", str(seed), str(bare))
    clone(bare, here, run)
    for title, edits in STORIES[story]:
        for file, line in edits.items():
            path = here / f"{file}.txt"
            rows = path.read_text().splitlines() if path.exists() else [""]
            rows[line] = f"{line + 1}, mine"
            path.write_text("\n".join(rows) + "\n")
        jj(here, "commit", "-m", title)
    jj(here, "bookmark", "create", "topic", "-r", "@-")
    save(here, now="now")
    git(theirs, "push", "-q", str(bare), "HEAD:main")
    jj(here, "git", "fetch")
    jj(here, "rebase", "-b", "@", "-o", "trunk()")
    repaired = {"now": "now"}
    for file in lowest_for_each(here):
        edits = {line for _, change in STORIES[story] for name, line in change.items() if f"{name}.txt" == file}
        repaired[file.removesuffix(".txt")] = "\n".join(f"{n + 1}, repaired" if n == 0 else f"{n + 1}, mine" if n in edits else row for n, row in enumerate(LONG))
    return here, repaired


def repair(story, state, way, *run):
    here, repaired = in_conflict(run, story)
    own, root = lowest_for_each(here), ids(here, f"roots({CONFLICTS})")[0]
    save(here, **repaired)
    if state != "on the disk":
        jj(here, "commit", "-m", "Take out the marks")
    ran, rows = [], conflicts_in(here)
    repaired_in = {file: ids(here, f"roots(({change}::@) ~ ({' | '.join(c for c, files in rows if file in files)}))")[0] for file, change in own.items()} if way == FROM else {}
    for file, change in own.items():
        source = ("--from", repaired_in[file]) if way == FROM else ()
        target = {"no --into": (), ONE_ROOT: ("--into", root)}.get(way, ("--into", change))
        ran.append(jj(here, "squash", "-u", *source, *target, file, ok=False))
    left = [f"{title}: {' '.join(files)}" for (change, files), title in zip(conflicts_in(here), titles(here, [c for c, _ in conflicts_in(here)]))]
    push = jj(here, "git", "push", "--bookmark", "topic", "--dry-run", ok=False)
    nothing = sum("Nothing changed." in done.stderr for done in ran)
    return f"{exits(ran)}{f', {nothing} said Nothing changed.' if nothing else ''}; still in conflict: {', '.join(left) or 'none'}; {compared(here, repaired)}; a push (dry run): {'refused, it has conflicts' if 'has conflicts' in push.stderr else 'refused, ' + why(push) if push.returncode else 'goes'}"


def expressions(story, *run):
    here, _ = in_conflict(run, story)
    title = lambda revset: titles(here, ids(here, revset))[0]
    one_root = title(f"roots({CONFLICTS})")
    with_files = lambda file: title(f'roots({CONFLICTS} & files("{file}"))')
    return {file: f"{ONE_ROOT}: {one_root}; with files(): {with_files(file)}; the first line that names it: {title(change)}" for file, change in lowest_for_each(here).items()}


def merge(*run):
    """Both parents of a merge have the file in conflict."""
    name = new_name(run)
    here, bare = top / name, top / f"{name}.git"
    git(top, "clone", "-q", "--bare", str(seed), str(bare))
    clone(bare, here, run)
    text = "\n".join(["1, {}", *LONG[1:]])
    for title in ("left", "right"):
        jj(here, "new", "main", "-m", title)
        save(here, login=text.format(title))
    jj(here, "new", 'description(exact:"left\\n")', 'description(exact:"right\\n")', "-m", "both")
    jj(here, "bookmark", "create", "topic", "-r", "@")
    jj(here, "new")
    git(theirs, "push", "-q", str(bare), "HEAD:main")
    jj(here, "git", "fetch")
    jj(here, "rebase", "-b", "@", "-o", "trunk()")
    ran = []
    while (own := lowest_for_each(here)) and len(ran) < 4:
        save(here, login=text.format("repaired"))
        ran.append(titles(here, [own["login.txt"]])[0])
        jj(here, "squash", "-u", "--into", own["login.txt"], "login.txt")
    first = f"--into its lowest change, again and again: {' '.join(ran)}; still in conflict: {', '.join(sorted(titles(here, [c for c, _ in conflicts_in(here)]))) or 'none'}"
    for title in ("left", "right"):
        jj(here, "new", f'description(exact:"{title}\\n")')
        save(here, login=text.format("repaired"))
        jj(here, "squash", "-u")
    return f"{first}; jj new <left>, repair, jj squash, and the same for right: still in conflict: {', '.join(titles(here, ids(here, 'conflicts() & (trunk()..topic)'))) or 'none'}"


print("\n## 4. A conflict further down. The person repairs the files on the disk, then runs one jj squash -u ... <file> for each")
print(f"   Which change has a file in conflict first? {ONE_ROOT[0].upper() + ONE_ROOT[1:]}: roots({CONFLICTS}). With files(): roots({CONFLICTS} & files(\"<file>\")). The first line that names the file, in the output of:")
print(f"      jj log --no-graph --reversed -r '{CONFLICTS}' -T 'change_id.short(8) ++ \" \" ++ json(self.conflicted_files().map(|f| f.path())) ++ \"\\n\"'")
answers = everywhere([(story, *run) for story in STORIES for run in RUNS], expressions)
for story in STORIES:
    print(f"   {story}")
    for file in ("login.txt", "page.txt"):
        if found := [(job[1:], got[file]) for job, got in answers if job[0] == story and file in got]:
            show(file, found, 9)
print("   And the commands:")
PARTS = [("on the disk", way) for way in ("no --into", ONE_ROOT, OWN)] + [("finished with jj commit", way) for way in (OWN, FROM)]
answers = everywhere([(story, *part, *run) for story in STORIES for part in PARTS for run in RUNS], repair)
for story in STORIES:
    print(f"   {story}")
    for state, way in PARTS:
        shown = way if way.startswith(("no", "--")) else f"--into {way}"
        show(f"the repair is {state}, {shown}", [(job[3:], got) for job, got in answers if job[:3] == (story, state, way)], 121)
print("   a merge, and both its parents have the file in conflict")
show("", everywhere(RUNS, merge))
