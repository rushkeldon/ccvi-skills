#!/usr/bin/env python3
"""
find_any_file.py - complete whole-volume file search through the `searchfs` tool bundled
inside the Find Any File app (Thomas Tempelmann, http://apps.tempel.org).

Usage:
  find_any_file.py find [name ...] [--ext EXT] [--in WHERE] [--kind file|dir|any] [--path TEXT]
                        [--exact] [--case-sensitive]
                        [--include-packages] [--include-invisible] [--include-trash]
                        [--depth-max N] [--date-modified-after DATE] [--date-modified-before DATE]
                        [--size-min SIZE] [--size-max SIZE] [--limit N]
  find_any_file.py status

`find` runs searchfs ONCE against a whole volume (it cannot do less), then filters the
output here. The full filtered list goes to ~/.ccvi/findAnyFile/results/; stdout carries
three or four header lines and at most --limit paths.

Exit codes (the contract with SKILL.md):
  0  ok (zero results is still 0)
  2  usage error
  3  Find Any File, or its searchfs tool, is not installed (loud; never a silent fallback)
  4  not macOS
  5  the volume cannot be catalog-searched, or the path is not on a mounted volume
  6  searchfs failed some other way
  7  timed out

Env hooks (used by test/test_find_any_file.py):
  FINDANYFILE_APP       path of the app bundle; when set it is the ONLY place looked
  FINDANYFILE_PLATFORM  overrides sys.platform for the macOS gate
  FINDANYFILE_TIMEOUT   seconds one searchfs run may take (default 180)
  FINDANYFILE_STARTUP   the startup volume path (default /System/Volumes/Data)

Probed facts about searchfs (2026-11-27, Find Any File 2.6.1, macOS 27, APFS). Build on
these, not on the tool's help text, which is wrong or silent on several:
  - Usage: searchfs [flags] [--] <name> <volpath>. One absolute path per line on stdout,
    exit 0, also when nothing matched.
  - The startup volume is /System/Volumes/Data. Searching / returns nothing (it is the
    sealed system volume); /Volumes/internal behaves like /.
  - It ALWAYS searches the whole volume. A folder as <volpath> still scans everything and
    takes just as long, so folder scope is a filter here.
  - About 43 s alone, 53 to 66 s with four at once, whatever the term or flags.
  - Name matching is a substring of the file name and always case-insensitive, with and
    without -e. -e matches the whole name. Spaces and non-ASCII names work as plain args.
  - Paths come back in the form applications use (/Users/..., /private/tmp/...), without
    the /System/Volumes/Data prefix, EXCEPT items that exist only under that prefix
    (seen: /System/Volumes/Data/sw, /System/Volumes/Data/home).
  - The same path can be printed twice (seen on a hard-linked build artifact).
  - -f files only and -d folders only work.
  - -h and -H (visible / invisible only) do NOT work: -h still returned dot-files and
    hidden-flag files, -H returned nothing. Never pass them.
  - -m "yyyy-MM-dd" is a lower bound on the modified date, -M the upper bound (both also
    take "yyyy-MM-dd HH:mm:ss", local time). -s N is a lower bound on size in bytes, -S N
    the upper bound. A size bound drops every folder.
  - Results include the Trash and the insides of packages by default.
  - Names inside macOS-protected folders are returned with no Full Disk Access prompt.
  - A volume without a catalog (seen: exFAT) exits 2 at once with
    "Volume does not support searchfs: <path>". A non-volume path exits 1 with
    "Not a volume path: <path>".
  - -n (negate) returned 11 million lines and 1.4 GB in 159 s. NEVER pass -n.
  - -N prints "Total found: N" on stderr. Not used.

Stdlib only. Python 3.9+.
"""

import argparse
import datetime
import os
import plistlib
import re
import stat
import subprocess
import sys
import time

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_NOT_INSTALLED = 3
EXIT_NOT_MACOS = 4
EXIT_NOT_SEARCHABLE = 5
EXIT_SEARCHFS_FAILED = 6
EXIT_TIMEOUT = 7

APP_NAME = "Find Any File.app"
STARTUP_DEFAULT = "/System/Volumes/Data"
TIMEOUT_DEFAULT = 180.0
LIMIT_DEFAULT = 200
STATUS_PROBE_TERM = "findanyfile-status-probe-7f3a9c"
# An unsupported volume answers at once; a supported one takes tens of seconds.
STATUS_PROBE_SECONDS = 3
RESULTS_MAX_AGE_SECONDS = 24 * 60 * 60

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}( \d{2}:\d{2}:\d{2})?$")
SIZE_RE = re.compile(r"^(\d+)([KMG])?$", re.IGNORECASE)
SIZE_UNITS = {"K": 1024, "M": 1024 ** 2, "G": 1024 ** 3}

PACKAGE_EXTENSIONS = frozenset((
  "app", "appex", "bundle", "component", "docset", "dsym", "fcpbundle", "framework",
  "key", "kext", "logicx", "mdimporter", "numbers", "pages", "photoslibrary", "pkg",
  "playground", "plugin", "prefpane", "qlgenerator", "rtfd", "saver", "sparsebundle",
  "wdgt", "xcarchive", "xcodeproj", "xcworkspace", "xpc",
))
TRASH_NAMES = frozenset((".Trash", ".Trashes"))


def fail(code, *lines):
  for line in lines:
    print(line, file=sys.stderr)
  sys.exit(code)


def usage_fail(message):
  fail(EXIT_USAGE, "findAnyFile: " + message)


def startup_volume():
  return os.environ.get("FINDANYFILE_STARTUP") or STARTUP_DEFAULT


def locate_app():
  """(app_path, searchfs_path) of the first installed Find Any File; exits 3 when none."""
  override = os.environ.get("FINDANYFILE_APP")
  if override:
    candidates = [override]
  else:
    candidates = [os.path.join("/Applications", APP_NAME),
                  os.path.join(os.path.expanduser("~/Applications"), APP_NAME)]
  for app in candidates:
    searchfs = os.path.join(app, "Contents", "MacOS", "searchfs")
    if os.path.isfile(searchfs) and os.access(searchfs, os.X_OK):
      return app, searchfs
  fail(EXIT_NOT_INSTALLED,
       "findAnyFile: Find Any File is not installed, or its searchfs tool is missing.",
       "looked in: " + ", ".join(candidates),
       "get it from http://apps.tempel.org (set FINDANYFILE_APP for a non-standard location).")


def app_version(app_path):
  try:
    with open(os.path.join(app_path, "Contents", "Info.plist"), "rb") as fh:
      return str(plistlib.load(fh)["CFBundleShortVersionString"])
  except Exception:
    return "unknown"


def first_line(raw):
  text = raw.decode("utf-8", errors="replace").strip()
  return text.split("\n")[0] if text else "no message"


# ----------------------------------------------------------------------------- find

def parse_int_min1(value, flag):
  if not re.match(r"^\d+$", value) or int(value) < 1:
    usage_fail("{} must be an integer of 1 or more, got '{}'".format(flag, value))
  return int(value)


def parse_size(value, flag):
  m = SIZE_RE.match(value)
  if not m:
    usage_fail("{} must be bytes or an integer followed by K, M, or G, got '{}'".format(
      flag, value))
  return int(m.group(1)) * SIZE_UNITS.get((m.group(2) or "").upper(), 1)


def parse_date(value, flag):
  if not DATE_RE.match(value):
    usage_fail("{} must be yyyy-MM-dd or yyyy-MM-dd HH:mm:ss, got '{}'".format(flag, value))
  return value


def resolve_scope(where):
  """(volume, root): the volume searchfs scans, and the folder results are filtered to."""
  startup = startup_volume()
  if where == "startup":
    return startup, "/"
  if where == "home":
    return startup, os.path.realpath(os.path.expanduser("~"))
  folder = os.path.abspath(os.path.expanduser(where))
  if not os.path.isdir(folder):
    usage_fail("--in must be startup, home, or an existing folder, got '{}'".format(where))
  root = os.path.realpath(folder)
  mount = root
  while not os.path.ismount(mount):
    mount = os.path.dirname(mount)
  return (startup if mount == "/" else mount), root


def run_searchfs(searchfs, flags, term, volume):
  """(paths, seconds) from one bounded searchfs run; exits 5, 6, or 7 on failure."""
  timeout = float(os.environ.get("FINDANYFILE_TIMEOUT") or TIMEOUT_DEFAULT)
  argv = [searchfs] + flags + ["--", term, volume]
  started = time.monotonic()
  try:
    r = subprocess.run(argv, capture_output=True, timeout=timeout)
  except subprocess.TimeoutExpired:
    fail(EXIT_TIMEOUT, "findAnyFile: searchfs timed out after {:g} s".format(timeout))
  seconds = time.monotonic() - started
  if r.returncode != 0:
    err = r.stderr.decode("utf-8", errors="replace")
    if ((r.returncode == 2 and "does not support searchfs" in err)
        or (r.returncode == 1 and "Not a volume path" in err)):
      fail(EXIT_NOT_SEARCHABLE, "findAnyFile: {} cannot be catalog-searched ({})".format(
        volume, first_line(r.stderr)))
    fail(EXIT_SEARCHFS_FAILED, "findAnyFile: searchfs failed (exit {}): {}".format(
      r.returncode, first_line(r.stderr)))
  out = r.stdout.decode("utf-8", errors="surrogateescape")
  return [line for line in out.split("\n") if line], seconds


def normalise(paths):
  """Strip the startup-volume prefix where the stripped path exists; dedupe in order."""
  prefix = startup_volume().rstrip("/") + "/"
  seen = set()
  result = []
  for path in paths:
    if path.startswith(prefix):
      stripped = path[len(prefix) - 1:]
      if os.path.lexists(stripped):
        path = stripped
    if path not in seen:
      seen.add(path)
      result.append(path)
  return result


def has_hidden_flag(path):
  try:
    return bool(os.lstat(path).st_flags & stat.UF_HIDDEN)
  except (OSError, AttributeError):
    return False


def is_invisible(root, parts, folder_cache):
  """True when any component below root is dot-named or carries the macOS hidden flag."""
  current = root
  last = len(parts) - 1
  for i, part in enumerate(parts):
    if part.startswith("."):
      return True
    current = os.path.join(current, part)
    if i == last:
      if has_hidden_flag(current):
        return True
    else:
      if current not in folder_cache:
        folder_cache[current] = has_hidden_flag(current)
      if folder_cache[current]:
        return True
  return False


def filter_paths(paths, args, root):
  """(survivors sorted, hidden counts) after the filter chain, in the plan's order."""
  fold = (lambda s: s) if args.case_sensitive else (lambda s: s.lower())
  names = [fold(n) for n in args.name]
  ext_suffix = fold("." + args.ext) if args.ext else None
  path_text = fold(args.path) if args.path else None
  root_prefix = None if root == "/" else root + "/"
  hidden = {"trash": 0, "packages": 0, "invisible": 0}
  folder_cache = {}
  survivors = []
  for path in paths:
    base = fold(os.path.basename(path))
    if args.exact:
      if base != names[0]:
        continue
    elif any(n not in base for n in names):
      continue
    if ext_suffix and not base.endswith(ext_suffix):
      continue
    if root_prefix:
      if not path.startswith(root_prefix):
        continue
      rel = path[len(root_prefix):]
    else:
      rel = path.lstrip("/")
    if path_text and path_text not in fold(os.path.dirname(path)):
      continue
    parts = rel.split("/")
    if args.depth_max and len(parts) > args.depth_max:
      continue
    if not args.include_trash and any(part in TRASH_NAMES for part in parts):
      hidden["trash"] += 1
      continue
    if not args.include_packages and any(
        os.path.splitext(part)[1][1:].lower() in PACKAGE_EXTENSIONS for part in parts[:-1]):
      hidden["packages"] += 1
      continue
    if not args.include_invisible and is_invisible(root, parts, folder_cache):
      hidden["invisible"] += 1
      continue
    survivors.append(path)
  survivors.sort()
  return survivors, hidden


def write_results(paths):
  """Write the full list to the results folder (pruning files over 24 h old); its path."""
  folder = os.path.join(os.path.expanduser("~"), ".ccvi", "findAnyFile", "results")
  os.makedirs(folder, exist_ok=True)
  cutoff = time.time() - RESULTS_MAX_AGE_SECONDS
  for name in os.listdir(folder):
    old = os.path.join(folder, name)
    try:
      if os.path.isfile(old) and os.path.getmtime(old) < cutoff:
        os.remove(old)
    except OSError:
      pass
  stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
  target = os.path.join(folder, "{}_{}.txt".format(stamp, os.getpid()))
  with open(target, "w", encoding="utf-8", errors="surrogateescape", newline="\n") as fh:
    for path in paths:
      fh.write(path + "\n")
  return target


def cmd_find(args):
  app, searchfs = locate_app()

  if not args.name and args.ext is None:
    usage_fail("give at least one name or --ext")
  for name in args.name:
    if not name or "/" in name:
      usage_fail("a name must be non-empty and must not contain '/', got '{}'".format(name))
  if args.ext is not None:
    args.ext = args.ext[1:] if args.ext.startswith(".") else args.ext
    if not args.ext or "/" in args.ext:
      usage_fail("--ext must be a non-empty extension with no '/'")
  if args.exact and len(args.name) != 1:
    usage_fail("--exact needs exactly one name")
  limit = parse_int_min1(args.limit, "--limit")
  args.depth_max = parse_int_min1(args.depth_max, "--depth-max") if args.depth_max else None

  flags = []
  if args.exact:
    flags.append("-e")
  if args.kind == "file":
    flags.append("-f")
  elif args.kind == "dir":
    flags.append("-d")
  if args.date_modified_after:
    flags += ["-m", parse_date(args.date_modified_after, "--date-modified-after")]
  if args.date_modified_before:
    flags += ["-M", parse_date(args.date_modified_before, "--date-modified-before")]
  if args.size_min:
    flags += ["-s", str(parse_size(args.size_min, "--size-min"))]
  if args.size_max:
    flags += ["-S", str(parse_size(args.size_max, "--size-max"))]

  volume, root = resolve_scope(args.where)
  # max() returns the first of equally long names, which is the tie rule.
  term = max(args.name, key=len) if args.name else "." + args.ext

  raw, seconds = run_searchfs(searchfs, flags, term, volume)
  survivors, hidden = filter_paths(normalise(raw), args, root)
  found = len(survivors)

  print('findAnyFile: {} found in {:.1f} s (searched "{}" on {})'.format(
    found, seconds, term, volume))
  labels = (("trash", "in Trash"), ("packages", "inside packages"), ("invisible", "invisible"))
  parts = ["{} {}".format(hidden[key], label) for key, label in labels if hidden[key]]
  if parts:
    print("hidden: " + ", ".join(parts))
  if found:
    shown = min(limit, found)
    print("showing {} of {} - full list: {}".format(shown, found, write_results(survivors)))
    for path in survivors[:shown]:
      print(path)
  else:
    print("showing 0 of 0")
  return EXIT_OK


# --------------------------------------------------------------------------- status

def volume_support(searchfs, mount):
  try:
    r = subprocess.run([searchfs, "-e", "--", STATUS_PROBE_TERM, mount],
                       capture_output=True, timeout=STATUS_PROBE_SECONDS)
  except subprocess.TimeoutExpired:
    return "searchable"
  if r.returncode in (1, 2):
    return "not searchable ({})".format(first_line(r.stderr))
  return "searchable"


def cmd_status(args):
  app, searchfs = locate_app()
  print("findAnyFile: Find Any File {} at {}".format(app_version(app), app))
  print("searchfs: " + searchfs)
  print("startup volume: " + startup_volume())
  try:
    entries = sorted(os.listdir("/Volumes"))
  except OSError:
    entries = []
  for name in entries:
    mount = os.path.join("/Volumes", name)
    if os.path.islink(mount) or not os.path.ismount(mount):
      continue
    print("volume: {} - {}".format(mount, volume_support(searchfs, mount)))
  return EXIT_OK


# ----------------------------------------------------------------------------- main

def build_parser():
  parser = argparse.ArgumentParser(
    prog="find_any_file.py", allow_abbrev=False,
    description="Complete whole-volume file search through Find Any File's searchfs.")
  sub = parser.add_subparsers(dest="verb")
  find = sub.add_parser("find", allow_abbrev=False, help="search a whole volume by name")
  find.add_argument("name", nargs="*")
  find.add_argument("--ext")
  find.add_argument("--in", dest="where", default="startup")
  find.add_argument("--kind", choices=("file", "dir", "any"), default="any")
  find.add_argument("--path")
  find.add_argument("--exact", action="store_true")
  find.add_argument("--case-sensitive", action="store_true")
  find.add_argument("--include-packages", action="store_true")
  find.add_argument("--include-invisible", action="store_true")
  find.add_argument("--include-trash", action="store_true")
  find.add_argument("--depth-max")
  find.add_argument("--date-modified-after")
  find.add_argument("--date-modified-before")
  find.add_argument("--size-min")
  find.add_argument("--size-max")
  find.add_argument("--limit", default=str(LIMIT_DEFAULT))
  sub.add_parser("status", allow_abbrev=False, help="report the app, searchfs, and volumes")
  return parser


def main():
  platform = os.environ.get("FINDANYFILE_PLATFORM") or sys.platform
  if platform != "darwin":
    fail(EXIT_NOT_MACOS, "findAnyFile: macOS only")
  # Paths are arbitrary bytes; never let one unencodable name kill the listing.
  sys.stdout.reconfigure(errors="surrogateescape")
  parser = build_parser()
  args = parser.parse_args()
  if args.verb == "find":
    return cmd_find(args)
  if args.verb == "status":
    return cmd_status(args)
  parser.print_usage(sys.stderr)
  return EXIT_USAGE


if __name__ == "__main__":
  sys.exit(main())
