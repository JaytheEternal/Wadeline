import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import wadeline as w  # noqa: E402

FILES = {
    "report.md": "# Report\n\nThe wait was 4 days, or 8 in\nall. We lost 84% of 1,200 births on 2026-12-26.\n"
                 "Range 28.4-29.3%, 5.4k left, 3/4 seeds, two runs of BP-1 at 9414f29.\nSame line. Same line.\n",
    "sim.py": "DAY = 4300   # steps per day\nif short:\n    DAY = 4 * EVERY\nCAP = 1_000\nBIG = 1,500\n"
              "NEG = -7\nHALF = 12 // 2\nTODAY = 9\nSLOW = 5 ms\nMAX = 2 * EVERY\nLOW = 3  # MIN = 3\n",
    "t.csv": "t,seed,n,name\n34400,1,10,a\n34401,1,20,b\n34402,2,60,a\n",
    "bad.csv": "t,n\n1,\n2,x\n",
    "na.csv": "seed,n\n1,10\nNA,20\n",
    "ragged.csv": "t,n\n1,2,3\n",
    "twice.csv": "n,n\n1,2\n",
    "t.tsv": "a\tb\n1\t2\n",
    "lfs.csv": "version https://git-lfs.github.com/spec/v1\noid sha256:0\n",
    "huge.csv": "n\n%s\nwide %s\n1e99\n" % ("9" * 5000, "8" * 5000),
    "sub/x.txt": "N = 5\n",
}


def git(d, *a):
    return subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com",
                           "-c", "commit.gpgsign=false", *a], check=True, capture_output=True).stdout


def write(d, files):
    for p, text in files.items():
        p = os.path.join(d, p)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(text)


def commit(d):
    git(d, "add", "-A")
    git(d, "commit", "-qm", "x")


def toml(values, work_out="v", rule="is = 4", sentence="The wait was 4 days", extra=""):
    return ('report = "report.md"\n[[claim]]\nid = "c"\nsentence = "%s"\nwork_out = "%s"\n%s\n%s\n'
            "[claim.values]\n%s\n" % (sentence, work_out, rule, extra, values))


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = cls.tmp.name
        git(cls.dir, "init", "-q")
        write(cls.dir, FILES)
        with open(os.path.join(cls.dir, "bin.dat"), "wb") as f:
            f.write(b"\xff\xfe\x00")
        git(cls.dir, "add", "-A")
        blob = subprocess.run(["git", "-C", cls.dir, "hash-object", "-w", "--stdin"], input=b"sim.py",
                              check=True, capture_output=True).stdout.decode().strip()
        git(cls.dir, "update-index", "--add", "--cacheinfo", "120000,%s,link.py" % blob)
        git(cls.dir, "commit", "-qm", "x")
        cls.repo = w.Repo(cls.dir)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def one(self, *a, **k):
        return w.check(w.load_claims(toml(*a, **k))[0], self.repo)

    def answer(self, want, *a, **k):
        r = self.one(*a, **k)
        self.assertEqual(r.answer, want, r.reason)
        return r


V = 'v = { file = "t.csv", column = "%s", take = "%s" }'


class Answers(Base):
    def test_the_real_mistake(self):
        vals = V.replace("v =", "s =") % ("t", "first") + '\nd = { file = "sim.py", find = "DAY = {number} # steps" }'
        r = self.answer(w.CONTRADICTED, vals, "s / d")
        self.assertIn("works out to 8, which is 4 away from 4", r.reason)
        self.assertIn("sim.py line 1", r.found[1])
        self.answer(w.SUPPORTED, vals, "s / d", "is = 8", "The wait was 4 days, or 8 in all")

    def test_takes(self):
        for take, n in dict(first=10, last=60, total=90, smallest=10, largest=60, average=30).items():
            self.answer(w.SUPPORTED, V % ("n", take), rule="is = %d" % n)
            self.answer(w.CONTRADICTED, V % ("n", take), rule="is = %d" % (n + 1))
        self.answer(w.SUPPORTED, 'v = { file = "t.csv", take = "count" }', rule="is = 3")

    def test_where(self):
        for cond, n in (("seed = 1", 2), ("seed = 1.0", 2), ("seed != 1", 1), ("n > 10", 2), ("n >= 10", 3),
                        ("n < 60", 2), ("n <= 10", 1), ("name = a", 2), ("name != a", 1), ("name = z", 0)):
            self.answer(w.SUPPORTED, 'v = { file = "t.csv", take = "count", where = "%s" }' % cond,
                        rule="is = %d" % n)
        self.answer(w.SUPPORTED, 'v = { file = "t.csv", take = "count", where = ["seed = 1", "name = a"] }',
                    rule="is = 1")

    def test_bounds_and_within(self):
        big = V % ("n", "largest")
        self.answer(w.SUPPORTED, big, rule="at_most = 60")
        self.answer(w.CONTRADICTED, big, rule="at_most = 59")
        self.answer(w.SUPPORTED, big, rule="at_least = 60")
        self.answer(w.CONTRADICTED, big, rule="at_least = 61")
        self.answer(w.SUPPORTED, big, rule="is = 58\nwithin = 2")
        self.answer(w.CONTRADICTED, big, rule="is = 58\nwithin = 1.9")

    def test_rounding_is_never_silent(self):
        for work, n in (("v / 7", "8.57"), ("v / 7", "9")):     # 60 / 7 = 8.571...
            r = self.answer(w.COULDNT, V % ("n", "last"), work, "is = " + n)
            self.assertIn("rounds to", r.reason)
        self.answer(w.CONTRADICTED, V % ("n", "last"), "v / 7", "is = 8.6\nwithin = 0.01")
        self.answer(w.CONTRADICTED, V % ("n", "last"), "v / 7", "is = 8.58")

    def test_exact_sums(self):
        self.answer(w.SUPPORTED, V % ("n", "first"), "v * 0.1 + 0.2", "is = 1.2")
        self.answer(w.SUPPORTED, V % ("n", "first"), "-(v - 4) / 3", "is = -2")


class CouldntCheck(Base):
    def no(self, reason, *a, **k):
        self.assertIn(reason, self.answer(w.COULDNT, *a, **k).reason)

    def test_files(self):
        for path, why in (("gone.txt", "isn't in the repository"), ("sub", "folder"), ("bin.dat", "UTF-8"),
                          ("link.py", "a link"),
                          ("lfs.csv", "LFS"), ("../x", "inside"), ("/etc/passwd", "inside"),
                          ("sub/../sim.py", "inside")):
            self.no(why, 'v = { file = "%s", find = "N = {number}" }' % path)

    def test_find(self):
        for find, why in (("DAY = {number}", "2 times (lines 1, 3)"), ("NOPE = {number}", "isn't in"),
                          ("CAP = {number}", "isn't in"), ("HALF = {number}", "longer sum"), ("AY = {number}", "isn't in"),
                          ("MAX = {number}", "longer sum"), ("BIG = {number} m", "isn't in"),
                          ("SLOW = {number} m", "isn't in"), ("DAY = {number} # step", "isn't in")):
            self.no(why, 'v = { file = "sim.py", find = "%s" }' % find)
        self.answer(w.SUPPORTED, 'v = { file = "sim.py", find = "SLOW = {number} ms" }', rule="is = 5")
        self.answer(w.SUPPORTED, 'v = { file = "sim.py", find = "DAY = {number} # steps per day" }', rule="is = 4300")
        self.answer(w.SUPPORTED, 'v = { file = "sim.py", find = "BIG = {number}" }', rule="is = 1500")
        self.answer(w.SUPPORTED, 'v = { file = "sim.py", find = "NEG = {number}" }', rule="is = -7")

    def test_sums_after_the_number(self):
        for tail in ("% 5", "%5", "- -2", "- .5", "-2", "- x", "+ 1", "* 2", "** 2", "/ 2", "// 2", "<< 3", ">> 1",
                     "| 1", "& 1", "^ 1", "@ m", "if x else 9", "or 3", "? 1 : 2"):
            with self.assertRaises(w.CantCheck, msg=tail):
                w.find_number("N = 12 %s\n" % tail, "N = {number}", "f")
        for tail in ("", ";", ",", ")", "%", " %", "  # note", " /* note */", " days", ".", " - "):
            self.assertEqual(w.find_number("N = 12%s\n" % tail, "N = {number}", "f")[0], 12, tail)
        self.assertEqual(w.find_number("N = 12 // note\n", "N = {number} // note", "f")[0], 12)

    def test_conditions_on_missing_numbers(self):
        for cond in ("seed != 1", "seed = 1", "seed > 1"):
            self.no("not a number", 'v = { file = "na.csv", take = "count", where = "%s" }' % cond)
        self.answer(w.SUPPORTED, 'v = { file = "na.csv", take = "count", where = "seed != NA" }', rule="is = 1")

    def test_tables(self):
        self.no("no column", V % ("zz", "first"))
        self.no("not a number", V % ("name", "first"))
        self.no("no rows", 'v = { file = "t.csv", column = "n", take = "total", where = "seed = 9" }')
        self.no("empty", 'v = { file = "bad.csv", column = "n", take = "first" }')
        self.no("not a number", 'v = { file = "bad.csv", column = "n", take = "last" }')
        self.no("cells", 'v = { file = "ragged.csv", column = "t", take = "first" }')
        self.no("more than one", 'v = { file = "twice.csv", column = "n", take = "first" }')
        self.no("not a number", 'v = { file = "t.csv", take = "count", where = "name > 3" }')
        self.answer(w.SUPPORTED, 'v = { file = "t.tsv", column = "b", take = "first" }', rule="is = 2")

    def test_sentence_changed(self):
        self.no("isn't in report.md any more", V % ("n", "first"), rule="is = 10", sentence="The wait was 5 days")

    def test_sentence_is_not_part_of_a_longer_word_or_number(self):
        for cut in ("The wait was 4 day", "he wait was 4 days", "00 births on", "lost 84% of 1", "Range 28",
                    "4-29.3%, 5.4k left"):
            self.no("any more", V % ("n", "first"), rule="is = 10", sentence=cut)
        self.answer(w.SUPPORTED, V % ("n", "first"), rule="is = 10", sentence="1,200 births")

    def test_sentence_found_twice(self):
        r = self.answer(w.SUPPORTED, V % ("n", "first"), rule="is = 10", sentence="Same line.")
        self.assertIn("the sentence is in the report 2 times", r.notes)

    def test_check_that_cannot_fail(self):
        self.no("can't fail", V % ("n", "first"), "v * 0 + 4")
        self.no("can't fail", V % ("n", "first"), "v - v", "is = 0")

    def test_value_that_does_not_matter(self):
        r = self.answer(w.SUPPORTED, V % ("n", "first") + "\n" + V.replace("v =", "u =") % ("n", "last"),
                        "v + u * 0", "is = 10")
        self.assertIn("a wrong u would go unnoticed", r.notes)

    def test_huge_numbers(self):
        self.no("too long", 'v = { file = "huge.csv", column = "n", take = "first" }')
        self.no("too long", 'v = { file = "huge.csv", find = "wide {number}" }')
        r = self.answer(w.CONTRADICTED, 'v = { file = "huge.csv", column = "n", take = "last" }', " * ".join("v" * 60))
        self.assertIn("more than 300 digits", r.reason)
        with self.assertRaises(w.BadClaims):
            w.load_claims(toml(V % ("n", "first"), rule="is = " + "9" * 5000))

    def test_divide_by_zero(self):
        self.no("divides by zero", V % ("n", "first"), "v / (v - v)")


class Reader(Base):
    def claim(self, reader="", work_out="v"):
        return w.load_claims('written_by = "Ann"\n' + toml(V % ("n", "first"), work_out, "is = 10", extra=reader))[0]

    def line(self, name="Bo", match="true", fp=None):
        return 'reader = { name = "%s", match = %s, fingerprint = "%s" }' % (
            name, match, fp or self.claim().fingerprint())

    def test_states(self):
        self.assertIn("nobody", w.reading(self.claim()))
        self.assertIn("Bo says the check matches", w.reading(self.claim(self.line())))
        self.assertIn("also wrote it", w.reading(self.claim(self.line("ann"))))
        self.assertNotIn("also wrote", w.reading(self.claim(self.line())))
        self.assertIn("needs reading again", w.reading(self.claim(self.line(), "v + 0")))

    def test_fingerprint_covers_everything(self):
        a = dict(values=V % ("n", "first"), work_out="v", rule="is = 10", sentence="The wait was 4 days")
        prints = {w.load_claims(toml(**{**a, **change}))[0].fingerprint() for change in (
            {}, {"values": V % ("n", "last")}, {"work_out": "v + 1"}, {"rule": "is = 11"}, {"rule": "at_most = 10"},
            {"rule": "is = 10\nwithin = 1"}, {"sentence": "The wait was 5 days"})}
        self.assertEqual(len(prints), 7)

    def test_mismatch_blocks_the_answer(self):
        r = w.check(self.claim(self.line(match="false")), self.repo)
        self.assertEqual(r.answer, w.COULDNT)
        r = w.check(self.claim(self.line(match="false"), "v + 0"), self.repo)   # old reading, new check
        self.assertEqual(r.answer, w.SUPPORTED)

    def test_read_shows_no_answers(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            w.cmd_read([self.claim()])
        self.assertNotIn("SUPPORTED", out.getvalue())
        self.assertIn(self.claim().fingerprint(), out.getvalue())


class Scan(Base):
    def test_numbers(self):
        got = [str(n) for _, _, n in w.numbers(FILES["report.md"])]
        self.assertEqual(got, ["4", "8", "84", "1200", "28.4", "29.3", "5400.0", "3", "4", "2"])

    def test_ranges_and_words(self):
        for text, want in (("weights -127..127", [127, 127]), ("0..127.", [0, 127]), ("v0.1.0", []),
                           ("0.1.0", []), ("two or Three", [2, 3]), ("a file.5 b", [])):
            self.assertEqual([int(n) for _, _, n in w.numbers(text)], want, text)

    def test_covered_only_by_the_matching_number(self):
        cs = w.load_claims(toml(V % ("n", "first"), sentence="The wait was 4 days, or 8 in all"))
        checked, un, dates = w.scan(FILES["report.md"], cs)
        self.assertEqual((checked, dates), (1, 1))
        self.assertEqual(un[3][1], ["8"])
        self.assertEqual(un[4][1], ["84", "1,200"])

    def test_numbered_list_marks(self):
        self.assertEqual(w.scan("1. one thing\n2) 7 things\n", [])[1], {2: ["2) 7 things", ["7"]]})

    def test_note_when_number_is_missing(self):
        self.assertTrue(any("isn't in the sentence" in n for n in self.one(V % ("n", "first"), rule="is = 10").notes))
        self.assertFalse(self.one(V % ("n", "first")).notes)


class ClaimsFile(Base):
    def test_bad_files(self):
        ok = V % ("n", "first")
        good = toml(ok)
        w.load_claims(good)
        for bad in ("", "x = ", 'report = "r"\nclaim = []', good.replace("is = 4", ""),
                    good.replace("is = 4", "is = 4\nat_most = 5"), good.replace("is = 4", 'is = "4"'),
                    good.replace("is = 4", "is = true"), good.replace("is = 4", "is = nan"),
                    good.replace("is = 4", "is = 4\nwithin = -1"), good.replace("is = 4", "is = 4\nwhitin = 1"),
                    good.replace("is = 4", "at_most = 4\nwithin = 1"),
                    good + good.split("\n", 1)[1], toml(ok, "v + u"), toml(ok, "4"),
                    toml(ok, "__import__('os')"), toml(ok, "v ** 9"), toml(ok, "v.real"), toml(ok, "v +"),
                    toml(ok, "v + True"), toml(ok, "v + 0x10"), toml(ok + '\nu = { file = "t.csv", take = "count" }'),
                    toml('v = { file = "t.csv", take = "count", column = "n" }'),
                    toml('v = { file = "t.csv", take = "total" }'), toml('v = { file = "t.csv", take = "median" }'),
                    toml('v = { file = "t.csv" }'), toml('v = { file = "t.csv", find = "DAY" }'),
                    toml('v = { file = "t.csv", find = "{number}" }'),
                    toml('v = { file = "t.csv", find = "DAY =\\n{number}" }'),
                    toml('v = { file = "t.csv", take = "count", separator = ";;" }'),
                    *(toml('v = { file = "t.csv", take = "count", where = "%s" }' % c)
                      for c in ("seed", "seed == 1", "seed => 1", "seed =< 1", "seed <> 1", "= 1"))):
            with self.assertRaises(w.BadClaims, msg=bad):
                w.load_claims(bad)


class CommandLine(Base):
    def run_it(self, *args, claims=None):
        path = os.path.join(self.dir, "..", os.path.basename(self.dir) + ".toml")
        write(os.path.dirname(path), {os.path.basename(path): claims or ""})
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = w.main([args[0], path, *args[1:]])
        os.remove(path)
        return code, out.getvalue() + err.getvalue()

    def test_exit_codes_and_limits(self):
        for rule, code in (("is = 10", 0), ("is = 4", 1), ("is = 10.0", 0)):
            got, text = self.run_it("check", "--repo", self.dir, claims=toml(V % ("n", "first"), rule=rule))
            self.assertEqual(got, code, text)
            self.assertIn("What this report can't tell you", text)
            self.assertIn("nobody has compared", text)
        self.assertEqual(self.run_it("check", "--repo", self.dir, claims=toml(V % ("zz", "first")))[0], 2)
        self.assertEqual(self.run_it("check", "--repo", self.dir, claims="x")[0], 3)
        good = toml(V % ("n", "first"))
        self.assertEqual(self.run_it("check", "--repo", self.dir, "--commit", "nope", claims=good)[0], 3)
        self.assertEqual(self.run_it("scan", "--repo", self.dir, claims=good)[0], 0)

    def test_control_characters(self):
        self.assertEqual(w.clean("a\x1b[31mb\n"), "a?[31mb\n")


class Commits(unittest.TestCase):
    def test_only_the_named_commit_counts(self):
        with tempfile.TemporaryDirectory() as d:
            git(d, "init", "-q")
            write(d, FILES)
            commit(d)
            old = w.Repo(d).commit
            write(d, {"t.csv": "t,n\n1,99\n"})
            c = w.load_claims(toml(V % ("n", "first"), rule="is = 10"))[0]
            self.assertEqual(w.check(c, w.Repo(d)).answer, w.SUPPORTED)      # not committed: not seen
            commit(d)
            self.assertEqual(w.check(c, w.Repo(d)).answer, w.CONTRADICTED)
            self.assertEqual(w.check(c, w.Repo(d, old)).answer, w.SUPPORTED)

    def test_not_a_repository(self):
        with tempfile.TemporaryDirectory() as d, self.assertRaises(w.BadClaims):
            w.Repo(d)


if __name__ == "__main__":
    unittest.main()
