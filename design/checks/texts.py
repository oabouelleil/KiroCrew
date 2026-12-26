"""The commands of the texts, in states that two_versions.py doesn't have.

    python3 texts.py <jj program> <new empty folder> [the parts to run, such as 1 3]

Every case runs with and without .git, except part 7, which needs one. Part 1, 3 and 5 also run with more than a second between the commands, because jj notes whole seconds.
"4 of 4" are these four runs. Where they differ, each result has its own line.
"""

import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from itertools import count
from pathlib import Path

from base import Lab

lab = Lab(sys.argv[1], sys.argv[2])
top, git, read = lab.top, lab.git, lab.read
print(lab.version(), flush=True)
numbers = count()
FAST = [("fast", True), ("fast", False)]
BOTH = [*FAST, ("slow", True), ("slow", False)]
FIX = {"fix.txt": "the fix\n"}


def jj(where, *words, ok=True):
    if where.parent.name == "slow":
        time.sleep(1.1)
    return lab.jj(where, *words, ok=ok)


def lines(where, revset, field="change_id.short(8)"):
    """Lowest change first."""
    return read(where, "log", "--no-graph", "--reversed", "-r", revset, "-T", f'{field} ++ "\\n"').splitlines()


def titled(title):
    return f'description(exact:"{title}\\n")'


def heads(repo):
    return {path.name for path in (repo / ".jj/repo/op_heads/heads").iterdir()}


def text(**changed):
    """The numbers 1 to 20, one on each line. text(n5="here") has another line 5."""
    return "".join(changed.get(f"n{n}", str(n)) + "\n" for n in range(1, 21))


seed = top / "seed"
git(top, "init", "-q", str(seed))
for name in ("login.txt", "page.txt"):
    (seed / name).write_text(text())
git(seed, "add", ".")
git(seed, "commit", "-q", "-m", "base")
(top / "fast").mkdir()
(top / "slow").mkdir()


def remote():
    bare = top / f"remote-{next(numbers)}.git"
    git(top, "clone", "-q", "--bare", str(seed), str(bare))
    return bare


def clone(source, run, name="here"):
    folder = top / run[0] / f"{next(numbers)}-{name}"
    jj(top, "git", "clone", "--colocate" if run[1] else "--no-colocate", str(source), str(folder))
    return folder


def write(repo, files):
    """{name: text}. A Path instead of a text makes a link. A name with / turns a file of that name into a folder."""
    for name, content in files.items():
        path = repo / name
        if path.parent.is_file():
            path.parent.unlink()
        path.parent.mkdir(exist_ok=True)
        if isinstance(content, Path):
            path.unlink(missing_ok=True)
            path.symlink_to(content)
        else:
            path.write_text(content)


def newer_main(bare, name):
    """Somebody else pushes a commit to main."""
    away = clone(bare, ("fast", True), "away")
    write(away, {f"{name}.txt": f"{name}\n"})
    jj(away, "commit", "-m", f"On main: {name}")
    jj(away, "bookmark", "set", "main", "-r", "@-")
    jj(away, "git", "push", "--bookmark", "main")


def versions(run, first, *others, moved=()):
    """One change, and other versions of it side by side, all made from the same operation. Each is (its files, its text). moved: the commits on main that the versions go onto.
    Returns the repository, the change's ID and the commit of each version."""
    bare = remote()
    here = clone(bare, run)
    for number, (files, _) in enumerate((first, *others)):
        jj(here, "new", "main", "-m", f"helper {number}")
        write(here, files)
    jj(here, "new", "main", "-m", first[1])
    this = lines(here, "@")[0]
    jj(here, "restore", "--from", titled("helper 0"), "--into", this)
    jj(here, "new", "main")
    for name in dict.fromkeys(moved):
        newer_main(bare, name)
        jj(here, "git", "fetch")
    (start,), made = heads(here), []
    for number, (_, words) in enumerate(others, 1):
        at, steps = start, [("restore", "--from", titled(f"helper {number}"), "--into", this)]
        steps += [("describe", "-r", this, "-m", words)] if words != first[1] else []
        steps += [("rebase", "-r", this, "-o", titled(f"On main: {moved[number - 1]}"))] if moved else []
        for step in steps:
            old = heads(here)
            jj(here, f"--at-operation={at}", *step)
            at = next(iter(heads(here) - old), at)
        made.append(lab.jj(here, "--ignore-working-copy", f"--at-operation={at}", "log", "--no-graph", "-r", this, "-T", "commit_id").stdout)
    jj(here, "status")
    jj(here, "abandon", 'description(substring:"helper ")')
    return here, this, made


def said(done):
    line = next((line for line in done.stderr.splitlines() if line.startswith(("Error", "Successfully", "Nothing"))), "")
    line = re.sub(r"[0-9a-f]{12,}|(?<=change_id\()\w+|\b[k-z]{8,}\b", "<ID>", line.removeprefix("Error: "))
    return f"exit {done.returncode}" + (f" ({line.rstrip('.')})" if line else "")


def command(words, this):
    return [word.replace("<ID>", this) for word in words]


def shown(words):
    return "jj " + " ".join(f'"{word}"' if set(word) & set("()|&: ") else word for word in words)


def join(repo, this, *ways):
    """The usual two commands: the second one only if jj converge stops."""
    ran = []
    for way in ways:
        ran.append(jj(repo, *command(way, this), ok=False))
        if way[0] == "converge" and not ran[-1].returncode:
            break
    return ran


def left(repo, this):
    return f"versions left: {len(lines(repo, f'change_id({this})', 'commit_id'))}"


def missing(repo, wanted):
    """Which wanted line isn't on the disk, and whether a change that can still be edited adds it."""
    found = []
    for name, line in wanted.items():
        path = repo / name
        now = path.read_text() if path.is_file() else ""
        if line not in now.splitlines() or "<<<<<<<" in now:
            changes = lines(repo, f'mutable() & diff_lines(exact:"{line}")')
            found.append(f"{name} {'has marks' if '<<<<<<<' in now else f'is without its line {line!r}' if path.exists() else 'is GONE'}{'' if changes else ', and no change has it'}")
    return "; ".join(found) or "nothing is missing"


def show(work, cases, runs=FAST, width=40):
    """work(run, *case) for all runs of each case. One line for each different answer."""
    with ThreadPoolExecutor(32) as pool:
        for case, answers in [(case, [(run, pool.submit(work, run, *case)) for run in runs]) for case in cases]:
            groups = {}
            for run, answer in answers:
                groups.setdefault(answer.result(), []).append(f"{run[0]} {'with' if run[1] else 'without'} .git")
            for answer, same in groups.items():
                print(f"      {str(case[0]):{width}} {len(same)} of {len(runs)}{'' if len(same) == len(runs) else ' (' + ', '.join(same) + ')'}: {answer}", flush=True)


ABOVE = "change_id(<ID>) & (change_id(<ID>)+)::"
CONVERGE = ("converge", "--no-interactive", "-r", "change_id(<ID>)")
SIDE_BY_SIDE = ("squash", "-u", "--from", "change_id(<ID>) ~ ::@", "--into", "change_id(<ID>) & ::@")
IN_A_ROW = ("squash", "-u", "--from", ABOVE, "--into", "roots(change_id(<ID>) & ::(change_id(<ID>)-))")


# 1. One version of a change sits on top of another

def after_a_fetch(run, where_it_sits):
    """A change was pushed. Another computer changed it and pushed again, it was changed here too, and then: jj git fetch, jj rebase -b @ -o topic@origin."""
    bare = remote()
    here = clone(bare, run)
    write(here, FIX)
    jj(here, "commit", "-m", "Fix the login")
    this = lines(here, "@-")[0]
    jj(here, "bookmark", "create", "topic", "-r", "@-")
    jj(here, "git", "push", "--bookmark", "topic")
    there = clone(bare, run, "there")
    jj(there, "bookmark", "track", "topic", "--remote", "origin")
    jj(there, "edit", this)
    write(there, {"page.txt": text(n5="there")})
    wanted = {"fix.txt": "the fix", "page.txt": "there", "login.txt": "here"}
    if where_it_sits == "somebody's change is in between":
        jj(there, "new", "-m", "Their change")
        write(there, {"theirs.txt": "theirs\n"})
        jj(there, "bookmark", "set", "topic", "-r", "@")
        wanted["theirs.txt"] = "theirs"
    jj(there, "git", "push", "--bookmark", "topic")
    jj(here, "edit", this)
    write(here, {"login.txt": text(n5="here")})
    if where_it_sits == "below the current one":
        jj(here, "new", "-m", "Add a test")
        write(here, {"test.txt": "the test\n"})
        wanted["test.txt"] = "the test"
    jj(here, "git", "fetch")
    if where_it_sits != "side by side":
        jj(here, "rebase", "-b", "@", "-o", "topic@origin")
    return here, this, wanted


def push(here):
    done = jj(here, "git", "push", "--bookmark", "topic", "--dry-run", ok=False)
    moves = re.search(r"topic \[(.*?) (?:from|to) ", done.stderr)
    return said(done) if done.returncode else f"goes ({moves[1]})" if moves else "nothing to push"


def one_on_top(run, where_it_sits, way):
    here, this, wanted = after_a_fetch(run, where_it_sits)
    found, before = lines(here, ABOVE.replace("<ID>", this), "commit_id"), heads(here)
    done = jj(here, *command(way, this), ok=False)
    changed = "" if heads(here) != before else ", and changed nothing"
    return f"{'one is on top' if found else 'none is on top'}; {said(done)}{changed}; {left(here, this)}" + ("" if changed else f"; {missing(here, wanted)}; a push (dry run): {push(here)}")


def three_versions(run, how, way):
    trees = [{**FIX, "page.txt": text(n5="there")}, {**FIX, "login.txt": text(n5="here")}, {**FIX, "more.txt": "more\n"}]
    here, this, (one, two, last) = versions(run, (FIX, "Fix the login"), *((files, "Fix the login") for files in trees))
    jj(here, "rebase", "-r", two, "-o", one)
    upper = lines(here, ABOVE.replace("<ID>", this), "commit_id")[0]
    if how == "three in a row":
        jj(here, "rebase", "-r", last, "-o", upper)
        upper = lines(here, ABOVE.replace("<ID>", this), "commit_id")[-1]
    jj(here, "new", upper)
    ran = [jj(here, *command(way, this), ok=False)]
    if way == IN_A_ROW and how != "three in a row":
        ran += join(here, this, CONVERGE, SIDE_BY_SIDE)
    return f"{', then '.join(map(said, ran))}; {left(here, this)}; {missing(here, {'fix.txt': 'the fix', 'page.txt': 'there', 'login.txt': 'here', 'more.txt': 'more'})}"


def part_1():
    print("\n## 1. One version of a change sits on top of another")
    print(f"   Is there one? This finds it: \"{ABOVE}\"")
    for way in (CONVERGE, SIDE_BY_SIDE, IN_A_ROW):
        print(f"   {shown(way)}")
        show(one_on_top, [(where, way) for where in ("the current change", "below the current one", "somebody's change is in between", "side by side")], BOTH)
        if way != SIDE_BY_SIDE:
            show(three_versions, [(how, way) for how in ("three in a row", "two in a row, and one beside them")], BOTH)
    print("   With one beside them, the usual two commands follow after the last one: converge, and the squash if it stops")


# 2. Two changes further down have a conflict in the same file

CONFLICTS = "conflicts() & (trunk()..@)"
NOW = {"a text, and a file that isn't finished": ("In progress", True), "no text, and a file that isn't finished": ("", True), "nothing in it, as after jj commit": ("", False), "a merge with nothing in it": ("merge", False),
       "both places are repaired in it already": ("In progress", "repaired"), "that repair was finished with jj commit": ("In progress", "finished")}


def in_conflict(run, now):
    """main changed line 2 and line 15 of login.txt. "Fix the login" has a conflict in line 2, and "Add a button" above it in line 15."""
    bare = remote()
    here = clone(bare, run)
    write(here, {"login.txt": text(n2="mine")})
    jj(here, "commit", "-m", "Fix the login")
    write(here, {"login.txt": text(n2="mine", n15="button")})
    jj(here, "commit", "-m", "Add a button")
    title, open_file = NOW[now]
    if title == "merge":
        jj(here, "new", "main", "-m", "Another line of work")
        write(here, {"other.txt": "other\n"})
        jj(here, "new", titled("Add a button"), "@")
    elif title:
        jj(here, "describe", "-m", title)
    if open_file:
        write(here, {"open.txt": "not finished\n"})
    there = clone(bare, run, "there")
    write(there, {"login.txt": text(n2="theirs", n15="theirs")})
    jj(there, "commit", "-m", "Theirs")
    jj(there, "bookmark", "set", "main", "-r", "@-")
    jj(there, "git", "push", "--bookmark", "main")
    jj(here, "git", "fetch")
    jj(here, "rebase", "-b", "@", "-o", "trunk()")
    if open_file in ("repaired", "finished"):
        write(here, {"login.txt": text(n2="repaired", n15="repaired")})
    if open_file == "finished":
        jj(here, "commit", "-m", "Take out the marks", "login.txt")
        jj(here, "describe", "-m", title)
    return here


def lowest(here):
    """The lowest change with a conflict: [ID, title]."""
    rows = lines(here, CONFLICTS, 'change_id.short(8) ++ " " ++ description.first_line()')
    return rows[0].split(" ", 1) if rows else None


def both(here):
    """What each of the two changes adds to the file."""
    adds = lambda title: "/".join(re.findall(r"^\+(?!\+\+)(.*)$", read(here, "diff", "--git", "-r", titled(title), "login.txt"), re.M)) or "nothing"
    return ", ".join(f"{title} ({adds(title)})" if lines(here, titled(title)) else f"{title} IS GONE" for title in ("Fix the login", "Add a button"))


def one_command(run, now):
    here, ran = in_conflict(run, now), []
    write(here, {"login.txt": text(n2="repaired", n15="repaired")})
    while (found := lowest(here)) and len(ran) < 4:
        source = () if not ran else ("--from", lines(here, f"roots(({found[0]}::@) ~ conflicts())")[0])
        ran.append(jj(here, "squash", "-u", *source, "--into", found[0], "login.txt", ok=False))
    return f"{', '.join(map(said, ran))}; still in conflict: {len(lines(here, CONFLICTS))}; {both(here)}"


def new_squash_edit(run, now):
    here, back, order, away = in_conflict(run, now), [], [], False
    this, parents = lines(here, "@")[0], lines(here, "@-")
    dropped = bool(lines(here, '@ & empty() & description(exact:"")'))
    while (found := lowest(here)) and len(order) < 5:
        order.append(found[1])
        jj(here, "new", found[0])
        away |= not (here / "open.txt").exists()
        write(here, {"login.txt": text(n2="repaired", n15="theirs" if found[1] == "Fix the login" else "repaired")})
        jj(here, "squash", "-u")
        done = jj(here, "edit", this, ok=False)
        if bool(done.returncode) != dropped:
            back.append("NOT AS EXPECTED")
        back.append("jj edit")
        if done.returncode:
            jj(here, "new", *parents)
            this = lines(here, "@")[0]
            back[-1] = "jj edit doesn't find it, jj new <its parents> does"
    disk = "right" if (here / "login.txt").read_text() == text(n2="repaired", n15="repaired") else "NOT RIGHT"
    kept = "" if not NOW[now][1] else f"; the file that isn't finished {'left the folder and ' if away else ''}{'is there' if (here / 'open.txt').exists() else 'IS LOST'}"
    return f"repaired: {', '.join(order)}; {', '.join(dict.fromkeys(back))}; still in conflict: {len(lines(here, CONFLICTS))}; {both(here)}; the file on the disk: {disk}{kept}; parents of the current change: {len(lines(here, '@-'))}"


def with_a_template(run, words):
    """Your own settings give every new change a text."""
    here = clone(remote(), run)
    write(here, FIX)
    jj(here, "commit", "-m", "Fix the login")
    lab.jj(here, "new", "@-", '--config=templates.new_description="\'wip\\n\'"')
    write(here, {"fix.txt": "repaired\n"})
    done = lab.jj(here, *words, ok=False, JJ_EDITOR="/bin/false")
    return f"exit {done.returncode}{', and it wanted to open an editor' if '/bin/false' in done.stderr else ''}; the repair is in the change below: {'yes' if read(here, 'file', 'show', '-r', titled('Fix the login'), 'fix.txt') == 'repaired' + chr(10) else 'no'}"


def part_2():
    print("\n## 2. main changed line 2 and line 15 of a file. \"Fix the login\" has a conflict in line 2, and \"Add a button\" above it in line 15")
    print("   In brackets is what each of the two adds afterwards. It should be \"repaired\", once in each. On the left is what the current change is like")
    print("   Before version 3.2: repair the file, then jj squash -u --into <the lowest one> login.txt. After a refresh the same, with --from <the first change above it that has no conflict>")
    show(one_command, [(now,) for now in NOW])
    print("   Now: jj new <the lowest one>, repair what is in conflict there, jj squash -u, jj edit <your change>. Then the same for the next one")
    show(new_squash_edit, [(now,) for now in NOW])
    print("   With templates.new_description in your own settings, so that jj new gives the new change a text:")
    show(lambda run, how: with_a_template(run, how.split()[1:]), [("jj squash",), ("jj squash -u",)])


# 3. Two versions side by side, and jj converge stops

SAME_TEXT = ("describe", "-r", "change_id(<ID>)", "-m", "Fix the login")
DEBUG = {"login.txt": text(n5="the fix", n10="debug")}
STORIES = {"one side took out a line, the other added one": ([{"login.txt": text(n5="the fix")}, {"login.txt": text(n5="the fix", n10="debug", n15="more")}], text(n5="the fix", n15="more")),
           "the same, and you're on the other side": ([{"login.txt": text(n5="the fix", n10="debug", n15="more")}, {"login.txt": text(n5="the fix")}], text(n5="the fix", n15="more")),
           "each side added a line": ([{"login.txt": text(n1="here", n5="the fix", n10="debug")}, {"login.txt": text(n5="the fix", n10="debug", n18="there")}], text(n1="here", n5="the fix", n10="debug", n18="there"))}
WORDS = {"two texts": ("Fix the login page", "Fix the login for good"), "one text": ("Fix the login", "Fix the login")}
MOVED = {"": (), ", and both had moved to a newer main": ("newer", "newer"), ", and each had moved to another newer main": ("newer", "newest")}


def side_by_side(run, story, words, moved, ways):
    trees, right = STORIES[story]
    here, this, (one, _) = versions(run, (DEBUG, "Fix the login"), *zip(trees, WORDS[words]), moved=MOVED[moved])
    jj(here, "new", one)
    ran = join(here, this, *ways)
    now = (here / "login.txt").read_text()
    return f"{', then '.join(map(said, ran))}; {left(here, this)}; the file: {'has marks' if '<<<<<<<' in now else 'right' if now == right else 'the line that was taken out IS BACK' if 'debug' in now and 'debug' not in right else 'NOT RIGHT'}"


def part_3():
    print("\n## 3. Two versions side by side. The current change sits on one of them")
    for words in WORDS:
        for moved in MOVED:
            for ways in ((CONVERGE, SIDE_BY_SIDE), (SAME_TEXT, CONVERGE, SIDE_BY_SIDE)):
                if words == "one text" and ways[0] == SAME_TEXT:
                    continue
                print(f"   {words}{moved}: {', then '.join(shown(way) for way in ways[:-1])}, and the squash if that stops")
                show(side_by_side, [(story, words, moved, ways) for story in STORIES], BOTH, 46)


# 4. One side made the file a folder or a link

def became(run, kind, take, ways):
    """take: which side the person wants, by the ID that the made-up file names for it."""
    other = {"page.txt/inner.txt": "inner\n"} if kind == "a folder" else {"page.txt": Path("login.txt")}
    trees = [{**FIX, "page.txt": text(n5="edited")}, {**FIX, **other}]
    here, this, (one, _) = versions(run, (FIX, "Fix the login"), *((files, "Fix the login") for files in trees))
    jj(here, "new", one)
    ran = join(here, this, *ways)
    path = here / "page.txt"
    rows = {row.split()[1]: re.findall(r"\b[k-z]{8} ([0-9a-f]{8})\b", row) for row in path.read_text().splitlines()[1:] if "Adding" in row}
    kinds = ", ".join(sorted(rows))
    (commit,) = rows["file" if take == "the edit" else {"a folder": "tree", "a link": "symlink"}[kind]]
    done = jj(here, "restore", "--from", commit, "root:page.txt", ok=False)
    jj(here, "squash", "-u", ok=False)
    now = "the edit" if path.is_file() and not path.is_symlink() and "edited" in path.read_text() else "the folder" if (path / "inner.txt").is_file() else "the link" if path.is_symlink() else "NEITHER"
    return f"{', then '.join(map(said, ran))}; page.txt names one commit each for: {kinds}; {said(done)}; now it's {now}; still in conflict: {len(lines(here, 'conflicts()'))}"


def part_4():
    print("\n## 4. One side edited page.txt, the other made it a folder or a link. The file has no marks then, only a line with an ID for each side")
    for ways in ((CONVERGE,), (SIDE_BY_SIDE,)):
        print(f"   {shown(ways[0])}, then jj restore --from <the ID in the file> root:page.txt, for the side you want")
        show(became, [(kind, take, ways) for kind in ("a folder", "a link") for take in ("the edit", "the other")])


# 5. Three versions, one of them on main

NEW_ID = ("metaedit", "--update-change-id", "-r", "change_id(<ID>) & mutable()")
OF_MINE = [tuple(word.replace("change_id(<ID>)", "change_id(<ID>) & mutable()") for word in way) for way in (CONVERGE, SIDE_BY_SIDE)]


def one_on_main(run, how, ways):
    trees = [{**FIX, "page.txt": text(n5="there")}, {**FIX, "login.txt": text(n5="here")}, {**FIX, "more.txt": "more\n"}]
    texts = ("Fix the login",) * 3 if how == "one text" else ("Fix the login page", "Fix the login for good", "Fix the login")
    here, this, (one, _, last) = versions(run, (FIX, "Fix the login"), *zip(trees, texts))
    jj(here, "bookmark", "set", "main", "-r", last)
    jj(here, "git", "push", "--bookmark", "main")
    jj(here, "new", one)
    ran = join(here, this, *ways[:-1])
    ran.append(jj(here, *command(ways[-1], this), ok=False))
    own = lines(here, "trunk()..@ & ~empty()")
    return f"{', then '.join(map(said, ran))}; changes of yours: {len(lines(here, 'mutable() & ~empty()'))}, in one line below the current one: {len(own)}, still divergent: {len(lines(here, 'divergent()'))}; {missing(here, {'page.txt': 'there', 'login.txt': 'here'})}"


def part_5():
    print("\n## 5. A change has two versions of yours, and a third one is on main")
    for ways in ((NEW_ID,), (*OF_MINE, NEW_ID)):
        print(f"   {', then '.join(shown(way) for way in ways)}")
        show(one_on_main, [(how, ways) for how in ("one text", "two texts")], BOTH)


# 6. The start of a copy stays below the work

START = 'private: start of the separate copy "Fix the login"'
A_START = 'description(substring:"private: start of the separate copy ")'
REBUILT = {"nothing special": lambda jj, start, first, last: None,
           "jj parallelize <the start> <the first change>": lambda jj, start, first, last: jj("parallelize", start, first),
           "that, and the start got another text": lambda jj, start, first, last: (jj("describe", "-r", start, "-m", "Everything so far"), jj("parallelize", start, first)),
           "jj parallelize, all of them": lambda jj, start, first, last: jj("parallelize", f"{start}::{last}"),
           "jj duplicate, all of them": lambda jj, start, first, last: (jj("duplicate", f"{start}::{last}"), jj("new", f"heads({A_START}:: ~ {start}::)")),
           "jj squash of the start into the first change": lambda jj, start, first, last: jj("squash", "-u", "--from", start, "--into", first)}


def rebuilt(run, how):
    """The person has a finished change that isn't pushed. The agent works in a copy with a start of its own, and rebuilds its history. Then the commands of the card."""
    here = clone(remote(), run)
    write(here, {"mine.txt": "mine\n"})
    jj(here, "commit", "-m", "Mine")
    copy = here.parent / f"{here.name}-copy"
    jj(here, "workspace", "add", "--name", "copy", "-r", "main", *(["--colocate"] if run[1] else []), str(copy))
    jj(copy, "restore", "--from", "default@-")
    jj(copy, "commit", "-m", START)
    start = lines(copy, "@-")[0]
    for name, title in (("fix.txt", "Fix the login"), ("test.txt", "Add a test")):
        write(copy, {name: f"{name}\n"})
        jj(copy, "commit", "-m", title)
    first, last = (lines(copy, f"::@ & {titled(title)}")[0] for title in ("Fix the login", "Add a test"))
    REBUILT[how](lambda *words: jj(copy, *words), start, first, last)
    work = f"(trunk()..copy@) ~ copy@ ~ present({start}) ~ {A_START}"
    lowest_one, tips = lines(copy, work)[0], " | ".join(lines(copy, f"heads({work})"))
    names = lambda: ", ".join(lines(here, f"trunk()..({tips})", f'if(description.starts_with("private:") || change_id.short(8) == "{start}", "THE START", description.first_line())'))
    check = f"(present({start}) | {A_START}) & (trunk()..({tips}))"
    trial = re.findall("no-integrate-operation was requested: ([0-9a-f]+)", lab.jj(here, "--no-integrate-operation", "rebase", "-s", lowest_one, "-o", "default@-").stderr)[-1]
    in_a_trial = lab.jj(here, "--ignore-working-copy", f"--at-operation={trial}", "log", "--no-graph", "-r", check, "-T", 'change_id.short(8) ++ "\\n"').stdout.splitlines()
    jj(here, "rebase", "-s", lowest_one, "-o", "default@-")
    found = lines(here, check)
    said_so = f"a trial of the first command says the same: {'yes' if in_a_trial == found else 'NO'}; after it a push would publish: {names()}"
    if found:
        jj(here, "abandon", *found)
        said_so += f"; the check finds the start; after jj abandon <the start>: {names()}"
    files = {name for tip in tips.split(" | ") for name in read(here, "file", "list", "-r", tip).splitlines()}
    lost = {"mine.txt", "fix.txt", "test.txt"} - files
    return f"{said_so}; {'files that are missing: ' + ', '.join(sorted(lost)) if lost else 'every file is there'}; conflicts: {len(lines(here, 'conflicts()'))}"


def part_6():
    print("\n## 6. The agent rebuilt its history. Is the start of its copy still below the work, after the card's first command: jj rebase -s <the first change> -o default@-?")
    print(f"   The check: (present(<the start>) | {A_START}) & (trunk()..<the work>)")
    show(rebuilt, [(how,) for how in REBUILT], FAST, 46)


# 7. Only git's index holds a version of a file

def staged(run, name):
    """You staged a version with git add, and edited the file again."""
    here = clone(remote(), run)
    write(here, {name: text(n2="staged")})
    git(here, "add", name)
    write(here, {name: text(n2="staged", n3="newest")})
    letters = lambda: git(here, "status", "--porcelain", "--", name).stdout[:2]
    before, old = letters(), git(here, "show", f":{name}").stdout == text(n2="staged")
    git(here, "restore", "--staged", name)
    return f"git status says {before!r}; git show :{name} is the staged version: {'yes' if old else 'NO'}; after git restore --staged {name} it says {letters()!r}; the file on the disk: {'as it was' if (here / name).read_text() == text(n2='staged', n3='newest') else 'NOT AS IT WAS'}"


def part_7():
    print("\n## 7. Only git's index holds a version of a file, so an update stops. Do the commands of its text show that version, and take it out of the way?")
    show(staged, [("login.txt",), ("new.txt",)], [("fast", True)])


PARTS = {"1": part_1, "2": part_2, "3": part_3, "4": part_4, "5": part_5, "6": part_6, "7": part_7}
for number in sys.argv[3:] or PARTS:
    PARTS[number]()
