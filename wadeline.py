"""Wadeline: check written claims about a git repository against the files at one commit.

Inspired by Team Sylas's claim-checker - github.com/teamsylas-local/claim-checker, Apache 2.0.
Not made or maintained by the Team Sylas project; other instances of the same models may work on it.
Own code. Licensed under Apache 2.0.

It reads files as text. It never runs anything from the repository it checks.
"""
import argparse
import ast
import csv
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction

__version__ = "0.1.1"

SUPPORTED = "SUPPORTED"
CONTRADICTED = "CONTRADICTED"
COULDNT = "COULDN'T CHECK"

LIMITS = """What this report can't tell you:
- Whether a check means the same as its sentence. A person has to read both.
- Anything about sentences with no check. "wadeline scan" lists the numbers nobody checked;
  claims without a number are not found at all.
- What the code does when it runs. A number found in code may not be used.
- Whether the saved results are right, or why something happened."""

MAX_BYTES = 200_000_000


class CantCheck(Exception):
    """A reason why a claim can't be checked."""


class BadClaims(Exception):
    """The claims file itself is wrong."""


# ---------------------------------------------------------------- the repository

class Repo:
    """Read-only view of a git repository at one commit."""

    def __init__(self, path, rev="HEAD"):
        self.path = path
        self._cache = {}
        try:
            out = self._git("rev-parse", "--verify", "--end-of-options", rev + "^{commit}")
        except CantCheck as e:
            raise BadClaims("can't find commit %r in %r (%s)" % (rev, path, e))
        self.commit = out.decode().strip()

    def _git(self, *args):
        env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1", LC_ALL="C")
        try:
            r = subprocess.run(["git", "-C", self.path, *args], capture_output=True, env=env)
        except OSError as e:
            raise CantCheck("git didn't start: %s" % e)
        if r.returncode:
            text = r.stderr.decode("utf-8", "replace").strip()
            raise CantCheck(text.splitlines()[0] if text else "git failed")
        return r.stdout

    def read(self, path):
        """The text of one file at the commit."""
        if path not in self._cache:
            self._cache[path] = self._read(path)
        return self._cache[path]

    def _read(self, path):
        if path.startswith("/") or "\\" in path or ".." in path.split("/") or "\0" in path:
            raise CantCheck("%s is not a path inside the repository (use / and no ..)" % path)
        entries = self._git("ls-tree", "-z", "-l", "--full-tree", self.commit, "--", path)
        for entry in entries.split(b"\0"):
            meta, _, name = entry.partition(b"\t")
            if name.decode("utf-8", "replace") == path:
                break
        else:
            raise CantCheck("%s isn't in the repository at this commit" % path)
        mode, kind, sha, size = meta.split()
        if kind != b"blob" or mode == b"120000":
            raise CantCheck("%s is a folder, a link or a submodule, not a file" % path)
        if int(size) > MAX_BYTES:
            raise CantCheck("%s is too big to read" % path)
        data = self._git("cat-file", "blob", sha.decode())
        if data.startswith(b"version https://git-lfs"):
            raise CantCheck("%s is only a Git LFS pointer, not the file itself" % path)
        try:
            return data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise CantCheck("%s isn't UTF-8 text" % path)


# ---------------------------------------------------------------- numbers

NUM = r"[+-]?(?:\d{1,3}(?:,\d{3})+(?![\d,])|\d+)(?:\.\d+)?(?:[eE][+-]?\d{1,3})?"
PLAIN = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d{1,3})?")
WORDS = {w: i for i, w in enumerate(
    "two three four five six seven eight nine ten eleven twelve".split(), 2)}


def to_number(text, where):
    text = text.strip()
    if len(text) > 100:
        raise CantCheck("%s is too long to be a number" % where)
    if not PLAIN.fullmatch(text):
        raise CantCheck("%s is %s, not a number" % (where, repr(text) if text else "empty"))
    return Fraction(text)


def show(x):
    """A Fraction for people: whole, or up to 6 significant digits."""
    if abs(x) >= 10 ** 300:
        return "a number with more than 300 digits"
    if x.denominator == 1:
        return "{:,}".format(x.numerator)
    s = "%.6g" % float(x)
    return s if Fraction(s) == x else "about " + s


# ---------------------------------------------------------------- reading one value

SUM_GOES_ON = re.compile(r"[ \t]*(?:[*+|&^@?]|/(?!\*)|<<|>>|-[ \t]*[\w(.+-]|%[ \t]*[\w(.+-]"
                         r"|(?:if|or|and)\b)")


def find_number(text, pattern, path):
    """The number at {number}. The words around it must occur exactly once in the file."""
    before, after = pattern.split("{number}")

    def words(s):
        return r"[ \t]+".join(re.escape(p) for p in re.split(r"\s+", s))

    left = (r"(?<!\w)" if re.match(r"\w", before) else "") + words(before)
    if not before.strip():
        left += r"(?<![\w.,])"
    right = words(after) + (r"(?!\w)" if re.search(r"\w$", after) else "") if after.strip() else ""
    hits = list(re.finditer(left + "(" + NUM + r")(?!\w|[.,]\d)" + right, text))
    if not hits:
        raise CantCheck("%r isn't in %s" % (pattern, path))
    lines = [text.count("\n", 0, m.start(1)) + 1 for m in hits]
    if len(hits) > 1:
        raise CantCheck("%r is in %s %d times (lines %s); add more of the line around it"
                        % (pattern, path, len(hits), ", ".join(map(str, lines[:5]))))
    m = hits[0]
    if not right and SUM_GOES_ON.match(text, m.end()):
        raise CantCheck("the number at %s line %d may be part of a longer sum; if it isn't, add the "
                        "words after it to find" % (path, lines[0]))
    where = "%s line %d" % (path, lines[0])
    return to_number(m.group(1).replace(",", ""), where), where


COND = re.compile(r"\s*([^<>=!]*[^<>=!\s])\s*(<=|>=|!=|=|<|>)\s*((?![<>=!]).*?)\s*")


def table_number(text, spec, path):
    """One number worked out from a CSV table."""
    sep = spec.get("separator", "\t" if path.endswith(".tsv") else ",")
    try:
        rows = [(r.line_num, row) for r in [csv.reader(io.StringIO(text, newline=""), delimiter=sep,
                                                       strict=True)] for row in r if row]
    except csv.Error as e:
        raise CantCheck("%s isn't a clean table: %s" % (path, e))
    if not rows:
        raise CantCheck("%s is empty" % path)
    head = [h.strip() for h in rows[0][1]]

    def col(name):
        if head.count(name) != 1:
            raise CantCheck("%s has %s column called %r"
                            % (path, "no" if name not in head else "more than one", name))
        return head.index(name)

    for n, row in rows[1:]:
        if len(row) != len(head):
            raise CantCheck("%s line %d has %d cells, the header has %d"
                            % (path, n, len(row), len(head)))
    conds = spec.get("where", [])
    kept = rows[1:]
    for c in [conds] if isinstance(conds, str) else conds:
        name, op, want = COND.fullmatch(c).groups()
        i = col(name)
        kept = [(n, row) for n, row in kept if holds(row[i], op, want, "%s line %d" % (path, n))]
    take = spec["take"]
    where = "%s, %s of %d rows" % (path, len(kept), len(rows) - 1)
    if take == "count":
        return Fraction(len(kept)), where
    i = col(spec["column"])
    if not kept:
        raise CantCheck("no rows in %s fit" % path)
    if take in ("first", "last"):
        n, row = kept[0 if take == "first" else -1]
        at = "%s line %d" % (path, n)
        return to_number(row[i], at), at
    vals = [to_number(row[i], "%s line %d" % (path, n)) for n, row in kept]
    return {"total": sum(vals), "smallest": min(vals), "largest": max(vals),
            "average": sum(vals) / len(vals)}[take], where


def holds(cell, op, want, where):
    cell = cell.strip()
    if op in ("=", "!=") and not PLAIN.fullmatch(want):
        return (cell == want) == (op == "=")
    a, b = to_number(cell, where), to_number(want, "the condition")
    return {"=": a == b, "!=": a != b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]


# ---------------------------------------------------------------- the sum

def parse_sum(text):
    """Parse + - * / ( ), numbers and names. Nothing else is allowed."""
    if len(text) > 500:
        raise BadClaims("work_out is too long")
    try:
        tree = ast.parse(text.strip(), mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        raise BadClaims("can't read work_out %r" % text)
    names = set()

    def walk(n):
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            walk(n.left), walk(n.right)
        elif isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            walk(n.operand)
        elif isinstance(n, ast.Name):
            names.add(n.id)
        elif not (isinstance(n, ast.Constant) and type(n.value) in (int, float)
                  and PLAIN.fullmatch(ast.get_source_segment(text.strip(), n) or "")):
            raise BadClaims("work_out may only use + - * / ( ), numbers and names: %r" % text)
    walk(tree)
    return tree, names


def work_out(tree, text, values):
    def go(n):
        if isinstance(n, ast.Name):
            return values[n.id]
        if isinstance(n, ast.Constant):
            return Fraction(ast.get_source_segment(text.strip(), n))
        if isinstance(n, ast.UnaryOp):
            v = go(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        a, b = go(n.left), go(n.right)
        if isinstance(n.op, ast.Div):
            if b == 0:
                raise CantCheck("the sum divides by zero")
            return a / b
        return a + b if isinstance(n.op, ast.Add) else a - b if isinstance(n.op, ast.Sub) else a * b
    return go(tree)


# ---------------------------------------------------------------- the claims file

@dataclass
class Claim:
    id: str
    sentence: str
    values: dict
    sum_text: str
    tree: ast.AST
    test: str            # is, at_least or at_most
    claimed: Decimal
    within: Decimal | None
    reader: dict | None
    report: str = ""
    written_by: str = ""

    def fingerprint(self):
        """Changes when the sentence or any part of the check changes."""
        parts = [squash(self.sentence), self.report, self.values, self.sum_text, self.test,
                 str(self.claimed), str(self.within)]
        return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:12]

    def rule(self):
        words = {"is": "is", "at_least": "is at least", "at_most": "is at most"}[self.test]
        return "%s %s %s%s" % (self.sum_text, words, self.claimed,
                               " (give or take %s)" % self.within if self.within is not None else "")


def squash(s):
    return " ".join(s.split())


def sentence_pattern(sentence):
    """The exact words, whatever the line breaks, and never cut out of a longer word or number."""
    s = squash(sentence)
    return re.compile((r"(?<!\w)(?<!\d[.,])" if re.match(r"\w", s) else "")
                      + r"\s+".join(map(re.escape, s.split()))
                      + (r"(?!\w|[.,]\d)" if re.search(r"\w$", s) else ""))


def _keys(d, need, may, what):
    if not isinstance(d, dict):
        raise BadClaims("%s should be a table" % what)
    for k in need:
        if k not in d:
            raise BadClaims("%s has no %r" % (what, k))
    for k in d:
        if k not in need and k not in may:
            raise BadClaims("%s has %r, which Wadeline doesn't know" % (what, k))


def _text(d, k, what):
    if not isinstance(d[k], str) or not d[k].strip():
        raise BadClaims("%s: %r should be text" % (what, k))
    return d[k]


def _number(v, what):
    if type(v) not in (int, Decimal) or not Decimal(v).is_finite() or abs(Decimal(v).adjusted()) > 300:
        raise BadClaims("%s should be a number" % what)
    return Decimal(v)


def load_claims(text):
    try:
        doc = tomllib.loads(text, parse_float=Decimal)
    except (ValueError, RecursionError) as e:
        raise BadClaims("the claims file isn't valid TOML: %s" % e)
    _keys(doc, ["report", "claim"], ["written_by"], "the claims file")
    report = _text(doc, "report", "the claims file")
    author = _text(doc, "written_by", "the claims file") if "written_by" in doc else ""
    if not isinstance(doc["claim"], list) or not doc["claim"]:
        raise BadClaims("the claims file has no [[claim]]")
    claims, seen = [], set()
    for n, c in enumerate(doc["claim"], 1):
        what = "claim %d" % n
        _keys(c, ["id", "sentence", "values", "work_out"],
              ["is", "at_least", "at_most", "within", "reader"], what)
        what = "claim %r" % _text(c, "id", what)
        if c["id"] in seen:
            raise BadClaims("two claims are called %r" % c["id"])
        seen.add(c["id"])
        tests = [t for t in ("is", "at_least", "at_most") if t in c]
        if len(tests) != 1:
            raise BadClaims("%s needs exactly one of is, at_least, at_most" % what)
        if "within" in c and tests != ["is"]:
            raise BadClaims("%s: within only goes with is" % what)
        within = _number(c["within"], what + ": within") if "within" in c else None
        if within is not None and within < 0:
            raise BadClaims("%s: within can't be below zero" % what)
        tree, names = parse_sum(_text(c, "work_out", what))
        if not isinstance(c["values"], dict) or not c["values"]:
            raise BadClaims("%s needs at least one value" % what)
        if names != set(c["values"]):
            raise BadClaims("%s: work_out uses %s but values has %s"
                            % (what, sorted(names) or "no names", sorted(c["values"])))
        for name, v in c["values"].items():
            check_value(v, "%s, value %r" % (what, name))
        reader = c.get("reader")
        if reader is not None:
            _keys(reader, ["name", "match", "fingerprint"], ["on", "note"], what + ", reader")
            _text(reader, "name", what), _text(reader, "fingerprint", what)
            if type(reader["match"]) is not bool:
                raise BadClaims("%s, reader: match should be true or false" % what)
        claims.append(Claim(c["id"], _text(c, "sentence", what), c["values"], c["work_out"].strip(),
                            tree, tests[0], _number(c[tests[0]], what + ": " + tests[0]), within,
                            reader, report, author))
    return claims


TAKES = ("first", "last", "count", "total", "smallest", "largest", "average")


def check_value(v, what):
    _keys(v, ["file"], ["find", "column", "take", "where", "separator"], what)
    for k in v:
        if k != "where":
            _text(v, k, what) if k != "separator" else None
    if "find" in v:
        if set(v) != {"file", "find"}:
            raise BadClaims("%s: use find, or column and take, not both" % what)
        if "\n" in v["find"] or "\r" in v["find"]:
            raise BadClaims("%s: find should be on one line" % what)
        if v["find"].count("{number}") != 1 or not v["find"].replace("{number}", "").strip():
            raise BadClaims("%s: find needs some words and {number} once" % what)
        return
    if v.get("take") not in TAKES:
        raise BadClaims("%s needs find, or take = one of %s" % (what, ", ".join(TAKES)))
    if (v["take"] == "count") == ("column" in v):
        raise BadClaims("%s: every take needs a column, except count, which has none" % what)
    if not isinstance(v.get("separator", ","), str) or len(v.get("separator", ",")) != 1 \
            or v.get("separator", ",") in '\r\n"':
        raise BadClaims("%s: separator should be one character" % what)
    conds = v.get("where", [])
    for c in [conds] if isinstance(conds, str) else conds if isinstance(conds, list) else [None]:
        if not isinstance(c, str) or not COND.fullmatch(c):
            raise BadClaims("%s: where should look like \"seed = 1\"" % what)


# ---------------------------------------------------------------- checking

@dataclass
class Result:
    claim: Claim
    answer: str
    reason: str
    found: list = field(default_factory=list)
    notes: list = field(default_factory=list)


def judge(claim, value):
    """(answer, reason) for a worked-out value."""
    want = Fraction(claim.claimed)
    if claim.test == "at_least":
        ok = value >= want
    elif claim.test == "at_most":
        ok = value <= want
    elif claim.within is not None:
        ok = abs(value - want) <= Fraction(claim.within)
    else:
        ok = value == want
        half = Fraction(1, 2) * Fraction(10) ** min(claim.claimed.as_tuple().exponent, 0)
        if not ok and abs(value - want) <= half:
            return COULDNT, ("it works out to %s, which only rounds to %s; if the sentence means a "
                             "rounded number, say so with within" % (show(value), claim.claimed))
    if ok:
        return SUPPORTED, "it works out to %s" % show(value)
    return CONTRADICTED, "it works out to %s, which is %s away from %s" % (
        show(value), show(abs(value - want)), claim.claimed)


def can_fail(claim, values):
    """Names of the values that can turn the answer into CONTRADICTED when they are wrong."""
    strong = []
    for name, x in values.items():
        step = abs(x) + 1
        for wrong in (x + step, x - step, x * 2 + 1, x / 2, -x, x + step * 1000, x - step * 1000,
                      x + step * 10 ** 12, x - step * 10 ** 12):
            try:
                got = judge(claim, work_out(claim.tree, claim.sum_text, {**values, name: wrong}))
            except CantCheck:
                continue
            if got[0] == CONTRADICTED:
                strong.append(name)
                break
    return strong


def check(claim, repo):
    res = Result(claim, COULDNT, "")
    try:
        times = len(sentence_pattern(claim.sentence).findall(repo.read(claim.report)))
        if not times:
            raise CantCheck("the sentence isn't in %s any more, or was changed" % claim.report)
        if times > 1:
            res.notes.append("the sentence is in the report %d times" % times)
        if claim.reader and claim.reader["match"] is False \
                and claim.reader["fingerprint"] == claim.fingerprint():
            raise CantCheck("%s read it and says the check doesn't match the sentence"
                            % claim.reader["name"])
        values = {}
        for name, v in claim.values.items():
            body = repo.read(v["file"])
            if "find" in v:
                values[name], where = find_number(body, v["find"], v["file"])
            else:
                values[name], where = table_number(body, v, v["file"])
            res.found.append("%s = %s (%s)" % (name, show(values[name]), where))
        res.answer, res.reason = judge(claim, work_out(claim.tree, claim.sum_text, values))
        if res.answer == SUPPORTED:
            strong = can_fail(claim, values)
            if not strong:
                raise CantCheck("this check can't fail: no wrong value changes its answer")
            for name in values:
                if name not in strong:
                    res.notes.append("a wrong %s would go unnoticed" % name)
    except CantCheck as e:
        res.answer, res.reason = COULDNT, str(e)
    if not any(n == abs(claim.claimed) for _, _, n in numbers(claim.sentence)):
        res.notes.append("the number %s isn't in the sentence" % claim.claimed)
    return res


def reading(claim):
    """What the report says about the person who compared the sentence with the check."""
    r = claim.reader
    if not r:
        return "nobody has compared the sentence with the check yet"
    if r["fingerprint"] != claim.fingerprint():
        return "changed since %s read it, so it needs reading again" % r["name"]
    says = "%s says the check %s the sentence" % (r["name"], "matches" if r["match"] else "doesn't match")
    if claim.written_by and claim.written_by.strip().lower() == r["name"].strip().lower():
        says += ", but %s also wrote it" % r["name"]
    return says


# ---------------------------------------------------------------- numbers nobody checked

DATE = re.compile(r"\b\d{4}-\d\d-\d\d\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b|\b\d{1,2}:\d\d(?::\d\d)?\b")
TOKEN = re.compile(r"(?<![\w@#])(?<!(?<!\.)\.)(?<![A-Za-z_][-/])(?P<n>" + NUM + r")(?P<unit>[A-Za-z]{0,3})(?!\w|\.\d)|\b(?P<w>"
                   + "|".join(WORDS) + r")\b", re.I)
SCALE = {"k": 1000, "K": 1000, "M": 10 ** 6, "B": 10 ** 9}


def numbers(text):
    """(start, end, value without its sign) for every number that isn't in a name or a date."""
    masked = DATE.sub(lambda m: "_" * len(m.group()), text)
    out = []
    for m in TOKEN.finditer(masked):
        if m["w"]:
            n = Decimal(WORDS[m["w"].lower()])
        else:
            n = abs(Decimal(m["n"].replace(",", ""))) * SCALE.get(m["unit"], 1)
        out.append((m.start(), m.end(), n))
    return out


def scan(text, claims):
    """(checked, unchecked, dates): unchecked is {line number: [line, [numbers]]}."""
    covered = []
    for c in claims:
        covered += [(m.start(), m.end(), abs(c.claimed))
                    for m in sentence_pattern(c.sentence).finditer(text)]
    lines = text.split("\n")
    checked, unchecked = 0, {}
    for start, end, n in numbers(text):
        line = text.count("\n", 0, start)
        begin = text.rfind("\n", 0, start) + 1
        if re.fullmatch(r"\s*", text[begin:start]) and re.match(r"[.)]\s", text[end:]):
            continue  # the "1." of a numbered list
        if any(a <= start and end <= b and n == v for a, b, v in covered):
            checked += 1
        else:
            unchecked.setdefault(line + 1, [lines[line].strip(), []])[1].append(text[start:end])
    return checked, unchecked, len(DATE.findall(text))


# ---------------------------------------------------------------- the command line

def clean(s):
    """Files can hold anything, so keep control characters away from the terminal."""
    return "".join(ch if ch.isprintable() or ch == "\n" else "?" for ch in s)


def say(s=""):
    print(clean(s))


def cmd_check(claims, repo):
    results = [check(c, repo) for c in claims]
    say("Wadeline %s, commit %s" % (__version__, repo.commit))
    say("Report: %s. Changes that aren't committed are not seen." % claims[0].report)
    for r in results:
        say("\n%s  [%s]" % (r.answer, r.claim.id))
        say('  sentence: "%s"' % squash(r.claim.sentence))
        say("  check:    " + r.claim.rule())
        say("  answer:   " + r.reason)
        for f in r.found:
            say("  found:    " + f)
        for n in r.notes:
            say("  note:     " + n)
        say("  reader:   " + reading(r.claim))
    try:
        checked, unchecked, _ = scan(repo.read(claims[0].report), claims)
        left = sum(len(v[1]) for v in unchecked.values())
        say("\nNumbers in the report: %d with a check, %d without." % (checked, left))
    except CantCheck as e:
        say("\nThe report itself can't be read: %s" % e)
    say("\n" + LIMITS)
    answers = {r.answer for r in results}
    return 1 if CONTRADICTED in answers else 2 if COULDNT in answers else 0


def cmd_scan(claims, repo):
    report = claims[0].report
    try:
        checked, unchecked, dates = scan(repo.read(report), claims)
    except CantCheck as e:
        raise BadClaims(str(e))
    say("Numbers without a check in %s, commit %s\n" % (report, repo.commit))
    for n, (line, nums) in unchecked.items():
        say("line %d: %s" % (n, ", ".join(nums)))
        say("    " + (line if len(line) <= 160 else line[:157] + "..."))
    say("\n%d with a check, %d without. Left out: %d dates and times, and numbers inside names."
        % (checked, sum(len(v[1]) for v in unchecked.values()), dates))
    say("Claims without a number are not found.")
    return 0


def cmd_read(claims):
    say("For each claim: does the check mean the same as the sentence? No answers are shown.")
    say("Then add the lines below it to the claims file, with your name and true or false.")
    for c in claims:
        say("\n[%s]" % c.id)
        say('  sentence: "%s"  (%s)' % (squash(c.sentence), c.report))
        say("  check:    " + c.rule())
        for name, v in c.values.items():
            if "find" in v:
                how = "the number at %r in %s" % (v["find"], v["file"])
            else:
                w = v.get("where", [])
                w = [w] if isinstance(w, str) else w
                how = "%s of %s in %s%s" % (v["take"], v.get("column", "rows"), v["file"],
                                            " where " + " and ".join(w) if w else "")
            say("  %s: %s" % (name, how))
        say('  reader = { name = "", match = , fingerprint = "%s" }' % c.fingerprint())
    return 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="wadeline", description="Check written claims about a git "
                                "repository against its files at one commit.", epilog=LIMITS,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, text in (("check", "check every claim"),
                       ("scan", "list the numbers in the report that have no check"),
                       ("read", "show sentences and checks, without answers, for a fresh reader")):
        s = sub.add_parser(name, help=text)
        s.add_argument("claims", help="the claims file (.toml)")
        if name != "read":
            s.add_argument("--repo", default=".", help="the git repository (default: this folder)")
            s.add_argument("--commit", default="HEAD", help="the commit to look at (default: HEAD)")
    a = p.parse_args(argv)
    try:
        try:
            with open(a.claims, encoding="utf-8-sig") as f:
                claims = load_claims(f.read())
        except (OSError, UnicodeDecodeError) as e:
            raise BadClaims("can't read %s: %s" % (a.claims, e))
        if a.cmd == "read":
            return cmd_read(claims)
        repo = Repo(a.repo, a.commit)
        return cmd_check(claims, repo) if a.cmd == "check" else cmd_scan(claims, repo)
    except BrokenPipeError:
        sys.stdout = open(os.devnull, "w")
        return 3
    except BadClaims as e:
        print("wadeline: " + clean(str(e)), file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
