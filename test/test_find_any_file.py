#!/usr/bin/env python3
"""
Harness for plugin/skills/findAnyFile/scripts/find_any_file.py.

Runs the real script as a subprocess against a throwaway HOME and a fake app bundle
whose `searchfs` is a shell stub: it logs its argv to $FAKE_LOG, optionally sleeps,
prints the fixture file $FAKE_OUT, prints $FAKE_ERR to stderr, and exits $FAKE_EXIT.
The fixture paths point into a real folder tree, so the script's existence and
hidden-flag checks see real files. No real searchfs run happens here.

Run:  python3 test/test_find_any_file.py     (exit 0 = all green; exit 1 = failures)

Dev artifact - NOT shipped in any package (lives outside the skill dir).
"""

import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SCRIPT = os.path.join(REPO, "plugin", "skills", "findAnyFile", "scripts", "find_any_file.py")

STUB = r"""#!/bin/sh
if [ -n "$FAKE_LOG" ]; then
  for a in "$@"; do printf '%s\n' "$a" >> "$FAKE_LOG"; done
  printf '%s\n' "--" >> "$FAKE_LOG"
fi
[ -n "$FAKE_SLEEP" ] && sleep "$FAKE_SLEEP"
[ -n "$FAKE_OUT" ] && cat "$FAKE_OUT"
[ -n "$FAKE_ERR" ] && printf '%s\n' "$FAKE_ERR" >&2
exit "${FAKE_EXIT:-0}"
"""

HEADER_RE = re.compile(r'^findAnyFile: \d+ found in \d+\.\d s \(searched ".*" on .*\)$')

results = []


def check(name, cond, detail=""):
  results.append((name, bool(cond)))
  mark = "ok  " if cond else "FAIL"
  print("{} {}{}".format(mark, name, "" if cond else "  -- " + str(detail)[:600]))


class Env:
  """One throwaway world: HOME, Fake.app, a startup folder, and the vol/ tree."""

  def __init__(self):
    # realpath: searchfs reports /private/var/..., and so does the script's root.
    self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="findanyfile_test_"))
    self.home = self.path("home")
    self.app = self.path("Fake.app")
    self.startup = self.path("startup")
    self.vol = self.path("vol")
    self.log = self.path("searchfs.log")
    self.out = self.path("searchfs.out")
    for folder in (self.home, self.startup, self.vol,
                   os.path.join(self.app, "Contents", "MacOS")):
      os.makedirs(folder)
    with open(os.path.join(self.app, "Contents", "Info.plist"), "wb") as fh:
      plistlib.dump({"CFBundleShortVersionString": "9.9.9"}, fh)
    self.stub = os.path.join(self.app, "Contents", "MacOS", "searchfs")
    with open(self.stub, "w") as fh:
      fh.write(STUB)
    os.chmod(self.stub, 0o755)

  def path(self, *parts):
    return os.path.join(self.tmp, *parts)

  def make(self, *rels):
    """Create empty files under vol/ (a trailing slash makes a folder); their paths."""
    made = []
    for rel in rels:
      full = os.path.join(self.vol, rel.rstrip("/"))
      if rel.endswith("/"):
        os.makedirs(full, exist_ok=True)
      else:
        os.makedirs(os.path.dirname(full), exist_ok=True)
        open(full, "w").close()
      made.append(full)
    return made

  def run(self, args, extra=None):
    env = dict(os.environ, HOME=self.home, FINDANYFILE_APP=self.app,
               FINDANYFILE_PLATFORM="darwin", FINDANYFILE_STARTUP=self.startup,
               FAKE_LOG=self.log)
    for key in ("FINDANYFILE_TIMEOUT", "FAKE_OUT", "FAKE_ERR", "FAKE_EXIT", "FAKE_SLEEP"):
      env.pop(key, None)
    env.update(extra or {})
    r = subprocess.run([sys.executable, SCRIPT] + args, capture_output=True, text=True,
                       env=env, timeout=60)
    return r.returncode, r.stdout, r.stderr

  def find(self, args, lines=(), scoped=True, extra=None):
    """Run `find` with the stub printing `lines`; (code, stdout, stderr)."""
    with open(self.out, "w") as fh:
      fh.write("".join(line + "\n" for line in lines))
    if os.path.exists(self.log):
      os.remove(self.log)
    env = {"FAKE_OUT": self.out}
    env.update(extra or {})
    return self.run(["find"] + args + (["--in", self.vol] if scoped else []), env)

  def argv(self):
    """The stub's argv from its first logged call."""
    if not os.path.exists(self.log):
      return []
    lines = open(self.log).read().split("\n")
    # The call's own "--" precedes term and volume; the separator line follows them.
    end = lines.index("--") + 3
    return lines[:end]

  def results_dir(self):
    return os.path.join(self.home, ".ccvi", "findAnyFile", "results")

  def close(self):
    shutil.rmtree(self.tmp, ignore_errors=True)


def listed(out):
  """The result paths of a find's stdout (everything after the `showing` line)."""
  lines = out.rstrip("\n").split("\n")
  for i, line in enumerate(lines):
    if line.startswith("showing "):
      return lines[i + 1:]
  return []


def case(fn):
  e = Env()
  try:
    fn(e)
  except Exception as ex:
    check("{} raised".format(fn.__name__), False, repr(ex))
  finally:
    e.close()


def c01_no_args(e):
  code, out, err = e.run([])
  check("1 no args exits 2", code == 2, (code, out, err))


def c02_not_macos(e):
  code, out, err = e.run(["find", "x"], {"FINDANYFILE_PLATFORM": "linux"})
  check("2 non-macOS exits 4 with the macOS-only line",
        code == 4 and "findAnyFile: macOS only" in out + err, (code, out, err))


def c03_not_installed(e):
  empty = e.path("Empty.app")
  os.makedirs(empty)
  code, out, err = e.run(["find", "x"], {"FINDANYFILE_APP": empty})
  check("3 app without searchfs exits 3, names where it looked, runs nothing",
        code == 3 and "is not installed" in err and empty in err
        and not os.path.exists(e.log), (code, out, err))


def c04_no_term(e):
  code, out, err = e.find([])
  check("4 find with neither a name nor --ext exits 2",
        code == 2 and not os.path.exists(e.log), (code, err))


def c05_bad_args(e):
  bad = {
    "--exact a b": ["--exact", "a", "b"],
    "a/b": ["a/b"],
    "--limit 0": ["x", "--limit", "0"],
    "--size-min 10Q": ["x", "--size-min", "10Q"],
    "--date-modified-after 2026/01/01": ["x", "--date-modified-after", "2026/01/01"],
  }
  codes = {label: e.find(args)[0] for label, args in bad.items()}
  codes["--in nope"] = e.find(["x", "--in", e.path("nope")], scoped=False)[0]
  check("5 bad arguments all exit 2 without running searchfs",
        all(c == 2 for c in codes.values()) and not os.path.exists(e.log), codes)


def c06_term_choice(e):
  e.find(["ab", "longest", "c"])
  a1 = e.argv()
  e.find(["--ext", "fla"])
  a2 = e.argv()
  e.find(["aaa", "bbb"])
  a3 = e.argv()
  banned = {"-h", "-H", "-n", "-N"}
  check("6 term is the longest name (first on a tie), or .ext; argv ends -- term volume",
        a1[-3:] == ["--", "longest", e.startup] and a2[-3:] == ["--", ".fla", e.startup]
        and a3[-2] == "aaa" and not banned & set(a1 + a2 + a3), (a1, a2, a3))


def c07_native_flags(e):
  e.find(["x", "--kind", "file", "--exact", "--date-modified-after", "2026-01-01",
          "--date-modified-before", "2026-02-01 10:00:00",
          "--size-min", "2K", "--size-max", "1M"])
  a = e.argv()

  def pair(flag, value):
    return flag in a and a[a.index(flag) + 1] == value

  ok = ("-f" in a and "-e" in a and pair("-m", "2026-01-01")
        and pair("-M", "2026-02-01 10:00:00") and pair("-s", "2048")
        and pair("-S", "1048576"))
  e.find(["x", "--kind", "dir"])
  b = e.argv()
  e.find(["x"])
  c = e.argv()
  check("7 native flags reach searchfs; none are passed unasked",
        ok and "-d" in b and "-f" not in b and c == ["--", "x", e.startup], (a, b, c))


def c08_volume_choice(e):
  e.find(["x"])
  check("8 a folder whose mount point is / searches the startup volume",
        e.argv()[-1] == e.startup, e.argv())


def c09_several_names(e):
  paths = e.make("Alpha_Beta.txt", "alpha.txt", "beta.txt", "BETA-ALPHA.md")
  code, out, _ = e.find(["alpha", "beta"], paths)
  check("9 every name fragment must match, case-insensitively",
        code == 0 and listed(out) == sorted([paths[0], paths[3]]), out)


def c10_case_sensitive(e):
  paths = e.make("Alpha.FLA")
  hit = listed(e.find(["Alpha", "--case-sensitive"], paths)[1])
  miss = listed(e.find(["alpha", "--case-sensitive"], paths)[1])
  check("10 --case-sensitive keeps Alpha, drops alpha", hit == paths and miss == [],
        (hit, miss))


def c11_ext(e):
  paths = e.make("a.fla", "B.FLA", "notes.flash.txt")
  code, out, _ = e.find(["--ext", ".fla"], paths)
  check("11 --ext keeps a.fla and B.FLA, drops notes.flash.txt",
        code == 0 and listed(out) == sorted(paths[:2]), out)


def c12_in(e):
  inside = e.make("a.fla")
  outside = e.path("elsewhere", "b.fla")
  os.makedirs(os.path.dirname(outside))
  open(outside, "w").close()
  code, out, _ = e.find(["--ext", "fla"], inside + [outside, e.vol])
  check("12 --in drops paths outside the folder, and the folder itself",
        code == 0 and listed(out) == inside, out)


def c13_path(e):
  paths = e.make("src/Main/a.txt", "docs/a.txt", "main_a.txt")
  code, out, _ = e.find(["a", "--path", "main"], paths)
  check("13 --path matches the folder part only", code == 0 and listed(out) == paths[:1], out)


def c14_depth(e):
  paths = e.make("a.txt", "one/a.txt", "one/two/a.txt")
  d1 = listed(e.find(["a.txt", "--depth-max", "1"], paths)[1])
  d2 = listed(e.find(["a.txt", "--depth-max", "2"], paths)[1])
  check("14 --depth-max counts components below the root",
        d1 == paths[:1] and d2 == sorted(paths[:2]), (d1, d2))


def c15_trash(e):
  paths = e.make(".Trash/old.txt")
  code, out, _ = e.find(["old"], paths)
  shown = listed(e.find(["old", "--include-trash", "--include-invisible"], paths)[1])
  check("15 Trash is hidden and counted; the include flags show it",
        code == 0 and "hidden: 1 in Trash" in out and listed(out) == [] and shown == paths,
        (out, shown))


def c16_packages(e):
  paths = e.make("X.app/", "X.app/Contents/in.txt")
  code, out, _ = e.find(["x.app"], paths[:1])
  code2, out2, _ = e.find(["in.txt"], paths[1:])
  shown = listed(e.find(["in.txt", "--include-packages"], paths[1:])[1])
  check("16 a package is shown, its insides hidden; --include-packages shows them",
        listed(out) == paths[:1] and "hidden:" not in out
        and "hidden: 1 inside packages" in out2 and listed(out2) == []
        and shown == paths[1:], (out, out2, shown))


def c17_invisible(e):
  paths = e.make(".dot.txt", ".git/config", "ghost.txt")
  subprocess.run(["chflags", "hidden", paths[2]], check=True)
  code, out, _ = e.find(["o"], paths)
  shown = listed(e.find(["o", "--include-invisible"], paths)[1])
  check("17 dot names, dot folders, and the hidden flag are all invisible",
        code == 0 and "hidden: 3 invisible" in out and listed(out) == []
        and shown == sorted(paths), (out, shown))


def c18_counting_order(e):
  paths = e.make(".Trash/X.app/.dot.txt")
  code, out, _ = e.find(["dot"], paths)
  check("18 the first hide filter that applies is the only one counted",
        code == 0 and "hidden: 1 in Trash\n" in out and "invisible" not in out
        and "packages" not in out, out)


def c19_normalise(e):
  real = e.make("a.fla")[0]
  ghost = e.startup + e.path("vol", "gone.fla")
  # Unscoped, the root is /, and the temp dir sits under the Finder-hidden /private.
  code, out, _ = e.find(["--ext", "fla", "--include-invisible"],
                        [e.startup + real, real, e.startup + real, ghost], scoped=False)
  check("19 the startup prefix is stripped when the stripped path exists; dupes collapse",
        code == 0 and listed(out) == sorted([real, ghost]), out)


def c20_output_shape(e):
  paths = e.make("b.txt", "a.txt", "c.txt")
  code, out, err = e.find(["txt"], [paths[2], paths[0], paths[1]])
  lines = out.rstrip("\n").split("\n")
  check("20 header shape, no hidden line, sorted paths, quiet stderr",
        code == 0 and HEADER_RE.match(lines[0]) and "hidden:" not in out
        and lines[1].startswith("showing 3 of 3 - full list: ")
        and lines[2:] == sorted(paths) and err == "", (out, err))


def c21_limit(e):
  paths = e.make(*["f{}.txt".format(i) for i in range(5)])
  code, out, _ = e.find(["txt", "--limit", "2"], paths)
  m = re.search(r"^showing 2 of 5 - full list: (.+)$", out, re.M)
  full = open(m.group(1)).read().split("\n")[:-1] if m else None
  check("21 --limit caps stdout; the results file holds everything",
        code == 0 and m and listed(out) == sorted(paths)[:2] and full == sorted(paths)
        and os.path.dirname(m.group(1)) == e.results_dir(), (out, full))


def c22_zero(e):
  code, out, _ = e.find(["nothing"], [])
  lines = out.rstrip("\n").split("\n")
  has_files = os.path.isdir(e.results_dir()) and os.listdir(e.results_dir())
  check("22 zero results: exit 0, `showing 0 of 0`, no results file",
        code == 0 and lines[-1] == "showing 0 of 0" and len(lines) == 2 and not has_files,
        (out, has_files))


def c23_prune(e):
  os.makedirs(e.results_dir())
  old = os.path.join(e.results_dir(), "old.txt")
  fresh = os.path.join(e.results_dir(), "fresh.txt")
  for p in (old, fresh):
    open(p, "w").close()
  two_days = time.time() - 2 * 24 * 60 * 60
  os.utime(old, (two_days, two_days))
  e.find(["a"], e.make("a.txt"))
  check("23 results files over 24 h old are deleted; fresh ones stay",
        not os.path.exists(old) and os.path.exists(fresh)
        and len(os.listdir(e.results_dir())) == 2, os.listdir(e.results_dir()))


def c24_not_searchable(e):
  c1, o1, e1 = e.find(["x"], extra={"FAKE_EXIT": "2",
                                    "FAKE_ERR": "Volume does not support searchfs: /x"})
  c2, o2, e2 = e.find(["x"], extra={"FAKE_EXIT": "1", "FAKE_ERR": "Not a volume path: /x"})
  check("24 an unsearchable volume or a non-volume path exits 5",
        (c1, c2) == (5, 5) and "cannot be catalog-searched" in e1
        and "Not a volume path: /x" in e2, (c1, e1, c2, e2))


def c25_other_failure(e):
  code, out, err = e.find(["x"], extra={"FAKE_EXIT": "9", "FAKE_ERR": "boom"})
  check("25 any other searchfs failure exits 6 with its stderr",
        code == 6 and "boom" in out + err and "exit 9" in out + err, (code, out, err))


def c26_timeout(e):
  code, out, err = e.find(["x"], extra={"FAKE_SLEEP": "3", "FINDANYFILE_TIMEOUT": "1"})
  check("26 a searchfs run past the timeout exits 7",
        code == 7 and "timed out after 1 s" in out + err, (code, out, err))


def c27_status(e):
  code, out, err = e.run(["status"])
  lines = out.split("\n")
  check("27 status prints the version, the searchfs path, and the startup volume",
        code == 0 and lines[0] == "findAnyFile: Find Any File 9.9.9 at " + e.app
        and lines[1] == "searchfs: " + e.stub
        and lines[2] == "startup volume: " + e.startup, (code, out, err))


def main():
  for fn in (c01_no_args, c02_not_macos, c03_not_installed, c04_no_term, c05_bad_args,
             c06_term_choice, c07_native_flags, c08_volume_choice, c09_several_names,
             c10_case_sensitive, c11_ext, c12_in, c13_path, c14_depth, c15_trash,
             c16_packages, c17_invisible, c18_counting_order, c19_normalise,
             c20_output_shape, c21_limit, c22_zero, c23_prune, c24_not_searchable,
             c25_other_failure, c26_timeout, c27_status):
    case(fn)
  failed = [n for n, ok in results if not ok]
  print("\n{} checks, {} failed".format(len(results), len(failed)))
  return 1 if failed else 0


if __name__ == "__main__":
  sys.exit(main())
