---
humanEngineerDifficulty: 4
name: findAnyFile skill - complete whole-volume file search through Find Any File's searchfs
version: "1.0"
overview: "Add a `findAnyFile` skill to the ccvi-skills suite: one stdlib Python script that runs the `searchfs` command-line tool bundled inside the Find Any File app, filters its output, and prints a short, capped result. Verbs: find and status. It fails loudly when Find Any File is not installed. Every behaviour of searchfs this plan relies on was probed on 2026-11-27 and is listed under Conventions."
todos:
  - id: script-core
    content: "Write plugin/skills/findAnyFile/scripts/find_any_file.py: macOS gate, app and searchfs lookup with loud failure, argparse with subcommands find and status, the exit-code map"
    status: completed
  - id: script-find
    content: "Implement `find_any_file.py find`: one bounded searchfs run, path normalisation and dedupe, the filter chain (names, ext, in, path, depthMax, Trash, packages, invisible), the results file, and the capped output"
    status: completed
  - id: script-status
    content: "Implement `find_any_file.py status`: app path and version, searchfs path, startup volume, and a 3-second support check for each mounted volume under /Volumes"
    status: completed
  - id: skill-md
    content: "Write plugin/skills/findAnyFile/SKILL.md: frontmatter with the verbs block, when to use it versus Spotlight, param-to-flag table, exit-code table, the measured costs, help output with the version stamp"
    status: completed
  - id: tests
    content: "Write test/test_find_any_file.py: the real script as a subprocess against a fake app bundle whose searchfs is a stub that logs argv and prints fixture paths; all cases in step 5 green"
    status: completed
  - id: suite-plumbing
    content: "Wire the suite: STAMPS and MANIFEST_SKILLS in build.py, README intro, table row, and skill-name list, both marketplace.json descriptions, repo CLAUDE.md layout block"
    status: completed
  - id: bbpi
    content: "Run BBPI: bump plugin.json to the next version, build, --check, all four test harnesses, commit by explicit paths, push, install, then one live find and one live status through the installed copy"
    status: in_progress
isProject: false
---

# findAnyFile skill - complete whole-volume file search through Find Any File's searchfs

## Problem / Context

Keldon uses the Mac app **Find Any File** (Thomas Tempelmann, version 2.6.1 on this
machine) and asked on 2026-11-27 for a skill that puts it in an agent's hands, built and
shipped the same way as the `gemini` skill.

The app bundles a command-line tool:
`/Applications/Find Any File.app/Contents/MacOS/searchfs`. It asks the kernel to scan a
volume's file catalog for a name, with no index and no folder walk. Measured on this
machine, searching every `*.fla`:

| method | time | found | note |
|---|---|---|---|
| Spotlight (`mdfind`) | 0.4 s | 1505 | misses anything Spotlight does not index (inside app bundles, excluded folders) |
| `searchfs` | 43 s | 1845 | complete |
| `find ~` | 281 s | 1369 | home folder only |

So the skill's job is the **complete** search: slower than Spotlight, far faster than
`find`, and it sees everything. Keldon's decisions (2026-11-27): the name is
`/findAnyFile`; when Find Any File is not installed the skill **fails loudly** (no silent
fallback to `find` or Spotlight); booleans follow his naming rule (`is`/`should` prefix);
other params follow the Yoda rule (`dateModifiedAfter`, `depthMax`).

## Approach

One skill, `findAnyFile`, with two verbs:

```text
/findAnyFile find [name] [ext] [in] [kind] [path] [isExact] [isCaseSensitive] [shouldIncludePackages] [shouldIncludeInvisible] [shouldIncludeTrash] [depthMax] [dateModifiedAfter] [dateModifiedBefore] [sizeMin] [sizeMax] [limit]
/findAnyFile status
```

One file, `plugin/skills/findAnyFile/scripts/find_any_file.py`, stdlib only. `find` runs
`searchfs` **once** against a whole volume (it cannot do less), then filters the result in
Python. `searchfs` does natively only what was proven to work: a single name term, files
or folders only, exact name, modified-date bounds, and size bounds. Everything else
(several name terms, extension, folder scope, case sensitivity, depth, Trash, package
contents, invisible items) is a filter on its output.

The output is short by design: three or four header lines, then at most `limit` paths. The
full filtered list is always written to a file whose path is printed, so an agent never
has to pour thousands of paths into its context or pay for a second 45-second search.

Model for file layout, test shape, and suite wiring: the `gemini` skill
([SKILL.md](../plugin/skills/gemini/SKILL.md),
[gemini.py](../plugin/skills/gemini/scripts/gemini.py),
[test_gemini.py](../test/test_gemini.py)).

## Conventions & assumptions

- **Names.** Skill name and skill folder: `findAnyFile` (camelCase, Keldon's choice;
  `claude plugin validate` accepted it on 2026-11-27). Script: `find_any_file.py`. Test:
  `test/test_find_any_file.py`. Help stamp: `/findAnyFile · v<version>`.
- **Indentation 2 spaces**, Python 3.9+ syntax only (no `match`, no `X | Y` unions),
  matching `gemini.py`. No em dashes in new prose. Oxford comma. Tag every code fence.
- **Mac-only.** When `sys.platform != "darwin"` (or env `FINDANYFILE_PLATFORM` is set to
  anything other than `darwin`, the test hook), every verb prints
  `findAnyFile: macOS only` and exits 4.
- **Probed facts about `searchfs` (2026-11-27, Find Any File 2.6.1, macOS 27, APFS). The
  plan is built on these; do not re-derive them from the tool's help text, which is wrong
  or silent on several.**
  - Usage: `searchfs [flags] [--] <name> <volpath>`. It prints one absolute path per line
    on stdout and exits 0, also when nothing matched.
  - **The startup volume is `/System/Volumes/Data`.** Searching `/` returns nothing in
    3 s (it is the sealed system volume). `/Volumes/internal` behaves the same as `/`.
  - **It always searches the whole volume.** Given a folder as `<volpath>` it searched the
    entire volume anyway and took just as long. Folder scope must be a filter.
  - **Time: about 43 s alone, 53 to 66 s with four running at once**, regardless of the
    term, the flags, or how few results match.
  - Name matching is a substring of the file name and is **always case-insensitive**, with
    and without `-e`. `-e` matches the whole name. Spaces and non-ASCII names work as
    plain arguments.
  - Paths come back in the form applications use (`/Users/...`, `/private/tmp/...`), with
    no `/System/Volumes/Data` prefix, EXCEPT for the few items that exist only under that
    prefix (seen: `/System/Volumes/Data/sw`, `/System/Volumes/Data/home`).
  - **The same path can be printed twice** (seen on one hard-linked build artifact).
  - `-f` files only and `-d` folders only work.
  - **`-h` and `-H` (visible / invisible only) do not work**: `-h` still returned
    dot-files and files with the hidden flag, and `-H` returned nothing. Never pass them.
  - `-m "yyyy-MM-dd"` is a lower bound on the modified date and `-M` the upper bound (both
    also accept `"yyyy-MM-dd HH:mm:ss"`, local time). `-s N` is a lower bound on size in
    bytes and `-S N` the upper bound. A size bound drops every folder from the results.
  - **Results include the Trash and the insides of packages (app bundles) by default.**
  - Names inside macOS-protected folders are returned (seen:
    `/Library/Application Support/com.apple.TCC/TCC.db`) with no Full Disk Access prompt.
  - A volume that cannot be catalog-searched (seen: an exFAT stick) exits **2**
    immediately with `Volume does not support searchfs: <path>` on stderr. A path that is
    not a volume exits **1** with `Not a volume path: <path>`.
  - `-n` (negate) returned 11 million lines and 1.4 GB in 159 s. **Never expose or pass
    `-n`.**
  - `-N` prints `Total found: N` on stderr. Not used.
- **Exit codes** are the contract between the script and SKILL.md. The SKILL.md table must
  list exactly these:

  | code | meaning | the agent's next move |
  |---|---|---|
  | 0 | ok (zero results is still 0) | read the header lines, then the paths |
  | 2 | usage error | fix the invocation |
  | 3 | Find Any File, or its `searchfs` tool, is not installed | tell the user; stop. Never fall back to `find` silently |
  | 4 | not macOS | say the skill is macOS-only; stop |
  | 5 | the volume cannot be catalog-searched, or the path is not on a mounted volume | say which volume; a plain `find` on that volume is the alternative |
  | 6 | `searchfs` failed some other way | report its stderr |
  | 7 | timed out | report it; do not retry in a loop |

- **Env hooks** (documented in the script's docstring; used by the tests):
  - `FINDANYFILE_APP`: path of the app bundle. When set it is the ONLY place looked.
  - `FINDANYFILE_PLATFORM`: overrides `sys.platform` for the macOS gate.
  - `FINDANYFILE_TIMEOUT`: seconds one `searchfs` run may take (default `180`).
  - `FINDANYFILE_STARTUP`: the startup volume path (default `/System/Volumes/Data`).
- **Every line the script prints is safe for the transcript**: paths and counts only.
- **The pre-existing staged rename in this repo** (`git status` shows
  `R doc/archive/work_skill_and_plugin_merge.plan.review.md -> doc/work_skill_and_plugin_merge.plan.review.md`)
  is not part of this work. Do not touch it, and do not let the final commit sweep it in
  (see step 7).
- **If reality does not match this plan, STOP and surface it. Do not improvise.**

## The steps

### 1. Script core (`script-core`)

Create `plugin/skills/findAnyFile/scripts/find_any_file.py`: shebang
`#!/usr/bin/env python3`, and a module docstring holding the usage lines, the exit-code
table, the env hooks, and the probed facts from Conventions (condensed, with the date).
Why the facts go in the docstring: the script header is where the next agent meets them.

- **`main()`**: argparse with subcommands `find` and `status`. Apply the macOS gate first
  (exit 4). A bad invocation exits 2 (argparse's default). No subcommand: print usage,
  exit 2.
- **`locate_app()`**: candidates, in order: `$FINDANYFILE_APP` when set (then it is the
  only candidate); otherwise `/Applications/Find Any File.app`, then
  `~/Applications/Find Any File.app`. The first candidate whose
  `Contents/MacOS/searchfs` is an executable file wins; return `(app_path, searchfs_path)`.
  When none qualifies, print to stderr and exit 3:

  ```text
  findAnyFile: Find Any File is not installed, or its searchfs tool is missing.
  looked in: <candidate 1>, <candidate 2>
  get it from http://apps.tempel.org (set FINDANYFILE_APP for a non-standard location).
  ```

  Both verbs call `locate_app()` before anything else.
- **`app_version(app_path)`**: `plistlib.load` of `Contents/Info.plist`, key
  `CFBundleShortVersionString`; `unknown` on any error.

DONE-WHEN: with no args the script exits 2; `FINDANYFILE_PLATFORM=linux ... find x`
prints the macOS-only line and exits 4; `FINDANYFILE_APP=/nonexistent ... find x` prints
the three-line message and exits 3.

### 2. `find` (`script-find`)

```text
find_any_file.py find [name ...] [--ext EXT] [--in WHERE] [--kind file|dir|any] [--path TEXT]
                      [--exact] [--case-sensitive]
                      [--include-packages] [--include-invisible] [--include-trash]
                      [--depth-max N] [--date-modified-after DATE] [--date-modified-before DATE]
                      [--size-min SIZE] [--size-max SIZE] [--limit N]
```

**Argument rules (any violation prints one line naming the problem and exits 2):**

- `name`: zero or more fragments. At least one `name` or `--ext` is required. Each name
  must be non-empty and must not contain `/`.
- `--ext`: an extension with or without the leading dot; stored without it, non-empty, no
  `/`.
- `--exact` needs exactly one `name`.
- `--kind` default `any`. `--limit` default `200`, an integer of 1 or more.
- `--depth-max`: an integer of 1 or more.
- Dates must match `^\d{4}-\d{2}-\d{2}( \d{2}:\d{2}:\d{2})?$`.
- Sizes: an integer of bytes, or an integer followed by `K`, `M`, or `G` (any case;
  powers of 1024). Convert to bytes.
- `--in`: `startup` (default), `home`, or a path to an existing folder (expand `~`, make
  absolute). A path that does not exist or is not a folder exits 2.

**Resolve the scope** into `(volume, root)`:

- `startup`: `volume = $FINDANYFILE_STARTUP` or `/System/Volumes/Data`; `root = "/"`.
- `home`: same volume; `root = os.path.realpath(os.path.expanduser("~"))`.
- a folder: `root = os.path.realpath(folder)`. Find its mount point by walking up from
  `root` until `os.path.ismount(p)`. When the mount point is `/`, the volume is the
  startup volume. Otherwise the volume is the mount point.

**Build the `searchfs` call:**

- Term: with `--exact`, the one name. Otherwise the LONGEST name (first on a tie). With
  no names, `"." + ext`.
- Flags, each only when asked for: `-e` (`--exact`), `-f` (`--kind file`), `-d`
  (`--kind dir`), `-m DATE` (`--date-modified-after`), `-M DATE`
  (`--date-modified-before`), `-s BYTES` (`--size-min`), `-S BYTES` (`--size-max`).
- argv: `[searchfs, <flags...>, "--", term, volume]`. Never `-h`, `-H`, `-n`, or `-N`.
- Run with `subprocess.run(..., capture_output=True, timeout=FINDANYFILE_TIMEOUT)`; measure
  wall time. Decode stdout as UTF-8 with `errors="surrogateescape"`.
- `subprocess.TimeoutExpired`: print `findAnyFile: searchfs timed out after <N> s`, exit 7.
- Exit code 2 with `does not support searchfs` in stderr, or exit code 1 with
  `Not a volume path` in stderr: print
  `findAnyFile: <volume> cannot be catalog-searched (<stderr first line>)`, exit 5.
- Any other non-zero exit: print `findAnyFile: searchfs failed (exit <code>): <stderr first line>`,
  exit 6.

**Normalise, in this order:** split stdout on `\n`, drop empty lines. For each path that
starts with `<startup volume>/`: strip that prefix when the stripped path exists
(`os.path.lexists`), otherwise keep the path as printed. Then dedupe, keeping first-seen
order.

**The filter chain.** `base` is the path's last component. Apply in this order; a path
dropped by one stage is not seen by later stages:

1. **names**: every `name` must be a substring of `base`. With `--exact`, `base` must
   equal the name. Compare case-insensitively (lowercase both sides) unless
   `--case-sensitive`, where the comparison is exact-case.
2. **ext**: `base` must end with `"." + ext`, same case rule.
3. **in**: when `root` is not `/`, the path must start with `root + "/"`. (The root
   folder itself is never a result.)
4. **path** (`--path TEXT`): `TEXT` must be a substring of the path's directory part
   (`os.path.dirname`), same case rule.
5. **depthMax**: `rel` = the path relative to `root`; its number of components must be at
   most N (a direct child of `root` has depth 1).
6. **The three hide filters.** Each looks only at the components of `rel` (the part
   strictly below `root`), so pointing `--in` at a folder that is itself in the Trash, in
   a package, or hidden still shows what is in it. They are evaluated in this order and
   the FIRST that applies is the one counted:
   - **Trash** (skipped with `--include-trash`): any component of `rel` is `.Trash` or
     `.Trashes`. Count as `hidden_trash`.
   - **packages** (skipped with `--include-packages`): any component of `rel` EXCEPT the
     last has an extension (lowercased) in the fixed set
     `PACKAGE_EXTENSIONS = {app, appex, bundle, component, docset, dsym, fcpbundle, framework, key, kext, logicx, mdimporter, numbers, pages, photoslibrary, pkg, playground, plugin, prefpane, qlgenerator, rtfd, saver, sparsebundle, wdgt, xcarchive, xcodeproj, xcworkspace, xpc}`.
     The package itself is a normal result; only what is inside it is hidden. Count as
     `hidden_packages`.
   - **invisible** (skipped with `--include-invisible`): any component of `rel`,
     INCLUDING the last, starts with `.`, or has the macOS hidden flag
     (`os.lstat(p).st_flags & stat.UF_HIDDEN`; an `OSError` counts as not hidden). Check
     the flag for each ancestor folder below `root` and for the item; cache the answer per
     folder in a dict so each folder is stat-ed once. Count as `hidden_invisible`.

Sort the surviving paths alphabetically (plain string sort).

**The results file.** Write every surviving path, one per line, to
`~/.ccvi/findAnyFile/results/<UTC yyyymmddThhmmssZ>_<pid>.txt` (create the folder).
Before writing, delete files in that folder whose modified time is more than 24 hours
old. Why a file: the agent can `grep` or page it without another 45-second search.

**Output** (stdout, nothing else), where `shown = min(limit, found)`:

```text
findAnyFile: <found> found in <seconds, one decimal> s (searched "<term>" on <volume>)
hidden: <a> in Trash, <b> inside packages, <c> invisible
showing <shown> of <found> - full list: <results file path>
<path>
<path>
```

- The `hidden:` line lists only the non-zero counts, joined with `, `, and is omitted
  entirely when all three are zero. It is what tells the agent that an include flag would
  change the answer.
- With zero found, the third line reads `showing 0 of 0` with no results file written
  and no ` - full list:` part.
- Exit 0.

DONE-WHEN: the step-5 test cases for `find` pass. Live on this machine,
`python3 .../find_any_file.py find --ext fla --in ~/Desktop/working/texas_holdem`
exits 0 in under 120 s, its first line starts `findAnyFile: ` and names
`/System/Volumes/Data`, and `texas_holdem_tablet_MO_flashplayer.fla` is among the paths.

### 3. `status` (`script-status`)

`find_any_file.py status` prints, after `locate_app()`:

```text
findAnyFile: Find Any File <version> at <app path>
searchfs: <searchfs path>
startup volume: <startup volume>
volume: <mount path> - searchable | not searchable (<reason>)
```

- One `volume:` line per entry of `/Volumes` that is a real mount point
  (`os.path.ismount`) and not a symlink (`os.path.islink` false), sorted by name. No such
  entries: no `volume:` lines.
- The support check for one volume: run
  `[searchfs, "-e", "--", "findanyfile-status-probe-7f3a9c", mount]` with a 3-second
  timeout. `TimeoutExpired` (the search is running): `searchable`. Exit 2 or 1:
  `not searchable (<stderr first line>)`. Exit 0 within 3 s: `searchable`.
  Why 3 s: an unsupported volume answers at once; a supported one takes tens of seconds.
- Exit 0.

DONE-WHEN: the step-5 test cases for `status` pass. Live on this machine it prints version
`2.6.1` and exits 0.

### 4. SKILL.md (`skill-md`)

Create `plugin/skills/findAnyFile/SKILL.md`, modelled on gemini's.

**Frontmatter** (keep gemini's comment block above `verbs:`):

```yaml
---
name: findAnyFile
description: find•status - complete whole-volume file search by name through the Find Any File app's searchfs tool, via /findAnyFile [verb]. Use when a file must be found anywhere on the disk and Spotlight (mdfind) may have missed it - inside app bundles, hidden or unindexed folders, the Trash - or when the answer must be complete. About 45 seconds per search; never use `find` over the home folder instead. macOS only; requires Find Any File to be installed.
argument-hint: "[verb] [name] [ext] [in] [kind] [path] ..."
allowed-tools: Bash(python3:*)
verbs:
  find:   { order: 1, params: [ { name: name,                   type: string,  required: false },
                                { name: ext,                    type: string,  required: false },
                                { name: in,                     type: string,  required: false, default: startup },
                                { name: kind,                   type: string,  required: false, default: any },
                                { name: path,                   type: string,  required: false },
                                { name: isExact,                type: boolean, required: false, default: false },
                                { name: isCaseSensitive,        type: boolean, required: false, default: false },
                                { name: shouldIncludePackages,  type: boolean, required: false, default: false },
                                { name: shouldIncludeInvisible, type: boolean, required: false, default: false },
                                { name: shouldIncludeTrash,     type: boolean, required: false, default: false },
                                { name: depthMax,               type: string,  required: false },
                                { name: dateModifiedAfter,      type: string,  required: false },
                                { name: dateModifiedBefore,     type: string,  required: false },
                                { name: sizeMin,                type: string,  required: false },
                                { name: sizeMax,                type: string,  required: false },
                                { name: limit,                  type: string,  required: false, default: "200" } ] }
  status: { order: 2, params: [] }
---
```

**Body sections, in order:**

1. **What it is.** Two short paragraphs: it runs the `searchfs` tool inside the Find Any
   File app, which asks the file system's own catalog for names (no index, no folder
   walk), so it is complete where Spotlight is not. Then the measured table from Problem /
   Context and the rule: **Spotlight first** (`mdfind 'kMDItemFSName == "*.fla"c'`, under
   a second) for ordinary user files; this skill when the file may be somewhere Spotlight
   skips or the list must be complete; never `find` over the home folder.
2. **Invocation.** A table with `/findAnyFile find ...` (the full signature from
   Approach), `/findAnyFile status`, and `/findAnyFile` (help). The literal strings
   `/findAnyFile find` and `/findAnyFile status` must appear (the `build.py --check` drift
   tripwire looks for them).
3. **Run the script.** `python3 "{SKILL_DIR}/scripts/find_any_file.py" find ...` and
   `... status`, with `{SKILL_DIR}` from "Base directory for this skill". **Run every
   `find` with a Bash `timeout` of 240000 ms.** Quote every value.
4. **Params.** One table, in signature order: param, script flag, meaning. Flags:
   `name` positional (several allowed, all must match), `ext` `--ext`, `in` `--in`
   (`startup`, `home`, or a folder path), `kind` `--kind`, `path` `--path`, `isExact`
   `--exact`, `isCaseSensitive` `--case-sensitive`, `shouldIncludePackages`
   `--include-packages`, `shouldIncludeInvisible` `--include-invisible`,
   `shouldIncludeTrash` `--include-trash`, `depthMax` `--depth-max`, `dateModifiedAfter`
   `--date-modified-after`, `dateModifiedBefore` `--date-modified-before`, `sizeMin`
   `--size-min`, `sizeMax` `--size-max`, `limit` `--limit`. State under it: at least one
   of `name` or `ext` is required; dates are `yyyy-MM-dd` or `yyyy-MM-dd HH:mm:ss`, local
   time; sizes are bytes or `K`/`M`/`G`; a size bound drops folders.
5. **Reading the output.** The three header lines, with one sample. Spell out: the
   `hidden:` line means an include flag would show more; "invisible" covers dot-named
   items and anything under a dot-named or Finder-hidden folder (`~/Library`, `~/.ccvi`,
   `.git`), which is where much developer state lives, so pass `shouldIncludeInvisible`
   when looking for config or tool files; the full list is in the results file, so
   `grep` that file instead of searching again.
6. **Cost discipline.** Every search takes about 45 seconds no matter how narrow it is,
   because the whole volume is scanned and `in` only filters afterwards. So: one broad
   search, then filter the results file; never fire several searches in a row for
   variations of one question; do not run several at once (four in parallel each took 53
   to 66 s).
7. **Exit codes.** The table from Conventions, verbatim, plus one line: exit 3 is a loud
   stop. Tell the user Find Any File is missing and where the script looked. Do not
   substitute `find` or Spotlight without saying so.
8. **What this skill does not do.** No search by file contents, tags, comments, file
   kind, or last-opened date (the app's window does those; `mdfind` covers most). No
   network volumes. It never opens the app's window. It cannot search a volume without a
   catalog (exFAT sticks): exit 5.
9. **Help output.** A `text` fence whose first line is
   `/findAnyFile · v<the version now in plugin.json> - complete file search via Find Any File's searchfs:`,
   then one line per verb in signature form, then
   `Requires Find Any File (http://apps.tempel.org). About 45 s per search. Results file: ~/.ccvi/findAnyFile/results/.`
   `build.py` restamps the version.

DONE-WHEN: the file exists, its frontmatter parses as YAML
(`python3 -c "import yaml,sys; yaml.safe_load(open(sys.argv[1]).read().split('---')[1])" <file>`),
and the two `/findAnyFile <verb>` strings and the exit-code table are present.

### 5. Tests (`tests`)

Create `test/test_find_any_file.py` in the shape of [test_gemini.py](../test/test_gemini.py):
a `check(name, cond, detail)` helper, `main()` returning an exit code, a summary line,
exit 1 on any failure.

- **Fixtures** (per case, in `tempfile.mkdtemp()`, removed afterwards):
  - Fake `HOME` (so the results folder lands in the temp dir).
  - A fake app bundle `<tmp>/Fake.app` with `Contents/Info.plist` (written with
    `plistlib`, `CFBundleShortVersionString` = `9.9.9`) and an executable
    `Contents/MacOS/searchfs` stub (a `#!/bin/sh` script) that: appends its argv, one
    argument per line followed by a `--` separator line, to `$FAKE_LOG`; sleeps
    `$FAKE_SLEEP` seconds when set; prints the file `$FAKE_OUT` to stdout when set;
    prints `$FAKE_ERR` to stderr when set; exits `${FAKE_EXIT:-0}`.
  - A real folder tree `<tmp>/vol/...` holding the files the fixture paths name, so
    `lexists` and the hidden-flag check see real files. The stub's `$FAKE_OUT` lists
    absolute paths into it.
  - Env for every run: `FINDANYFILE_APP=<tmp>/Fake.app`, `FINDANYFILE_PLATFORM=darwin`,
    `FINDANYFILE_STARTUP=<tmp>/startup` (a folder that exists), and `--in <tmp>/vol` on
    `find` calls unless the case says otherwise.
- **Cases (each one `check`):**
  1. No args: exit 2.
  2. `FINDANYFILE_PLATFORM=linux`: exit 4 and the macOS-only line.
  3. `FINDANYFILE_APP` pointing at a folder with no `searchfs`: exit 3, stderr holds
     `is not installed` and the looked-in path, and the stub log is empty.
  4. `find` with neither a name nor `--ext`: exit 2.
  5. `find --exact a b`: exit 2. `find a/b`: exit 2. `find x --limit 0`: exit 2.
     `find x --size-min 10Q`: exit 2. `find x --date-modified-after 2026/01/01`: exit 2.
     `find x --in <tmp>/nope`: exit 2.
  6. Term choice: `find ab longest c` passes `longest` as the term; `find --ext fla`
     passes `.fla`. The argv ends `--`, term, volume, and never contains `-h`, `-H`,
     `-n`, or `-N`.
  7. Native flags: `--kind file --exact --date-modified-after 2026-01-01
     --date-modified-before "2026-02-01 10:00:00" --size-min 2K --size-max 1M` puts `-f`,
     `-e`, `-m 2026-01-01`, `-M 2026-02-01 10:00:00`, `-s 2048`, and `-S 1048576` in the
     stub's argv. `--kind dir` puts `-d`.
  8. Volume choice: with `--in <tmp>/vol` (not its own mount, so its mount point is `/`)
     the volume argument is the `FINDANYFILE_STARTUP` value.
  9. Several names: only paths whose base name holds every fragment survive,
     case-insensitively.
  10. `--case-sensitive`: `Alpha.FLA` survives `find Alpha` and is dropped by
      `find alpha`.
  11. `--ext fla`: keeps `a.fla` and `B.FLA`, drops `notes.flash.txt`.
  12. `--in`: a fixture path outside `<tmp>/vol` is dropped.
  13. `--path`: keeps only paths whose folder part holds the text.
  14. `--depth-max 1`: keeps direct children of the root, drops deeper paths.
  15. Trash: a path under `<tmp>/vol/.Trash/` is hidden, the header says `1 in Trash`,
      and `--include-trash --include-invisible` shows it.
  16. Packages: `<tmp>/vol/X.app` itself is shown; `<tmp>/vol/X.app/Contents/in.txt` is
      hidden with `1 inside packages`; `--include-packages` shows it.
  17. Invisible: `<tmp>/vol/.dot.txt`, `<tmp>/vol/.git/config`, and a file given the
      hidden flag with `chflags hidden` are all hidden with `3 invisible`;
      `--include-invisible` shows all three.
  18. Counting order: a path under `.Trash` is counted only as Trash, not also as
      invisible.
  19. Normalise: with `FINDANYFILE_STARTUP=<tmp>/startup`, a stub line
      `<tmp>/startup<tmp>/vol/a.fla` (the prefixed form of an existing path) comes out as
      `<tmp>/vol/a.fla`; a duplicated line is printed once; a prefixed line whose stripped
      path does not exist is kept as printed.
  20. Output shape: the first line matches
      `^findAnyFile: \d+ found in \d+\.\d s \(searched ".*" on .*\)$`; with no hidden
      items there is no `hidden:` line; paths are sorted.
  21. Limit: 5 results with `--limit 2` print `showing 2 of 5 - full list: <path>`,
      exactly 2 paths, and the results file holds all 5.
  22. Zero results: exit 0, `showing 0 of 0`, and no results file.
  23. Old results files (modified time set 2 days back with `os.utime`) are deleted by
      the next `find`; a fresh one is kept.
  24. `FAKE_EXIT=2 FAKE_ERR="Volume does not support searchfs: /x"`: exit 5.
      `FAKE_EXIT=1 FAKE_ERR="Not a volume path: /x"`: exit 5.
  25. `FAKE_EXIT=9 FAKE_ERR=boom`: exit 6 and `boom` in the output.
  26. `FAKE_SLEEP=3 FINDANYFILE_TIMEOUT=1`: exit 7.
  27. `status`: exit 0, prints `Find Any File 9.9.9`, the stub's path, and the startup
      volume line.

DONE-WHEN: `python3 test/test_find_any_file.py` exits 0 with every check green.

### 6. Suite plumbing (`suite-plumbing`)

- **[build.py](../build.py) `STAMPS`:** after the gemini tuple, append
  `(p("plugin", "skills", "findAnyFile", "SKILL.md"), re.compile(r"/findAnyFile · v\d+\.\d+\.\d+"), "/findAnyFile · v{v}"),`.
- **`MANIFEST_SKILLS`:** after the gemini entry, append

  ```python
  {
    "name": "findAnyFile",
    "invocation": "/findAnyFile [verb] [args]",
    "verbs": [
      {"name": "find", "params": [_param("name", False, "freeform"),
                                  _param("ext", False, "freeform"),
                                  _param("in", False, "dir", "startup"),
                                  _param("kind", False, "freeform", "any"),
                                  _param("path", False, "freeform"),
                                  _param("isExact", False, "flag"),
                                  _param("isCaseSensitive", False, "flag"),
                                  _param("shouldIncludePackages", False, "flag"),
                                  _param("shouldIncludeInvisible", False, "flag"),
                                  _param("shouldIncludeTrash", False, "flag"),
                                  _param("depthMax", False, "freeform"),
                                  _param("dateModifiedAfter", False, "freeform"),
                                  _param("dateModifiedBefore", False, "freeform"),
                                  _param("sizeMin", False, "freeform"),
                                  _param("sizeMax", False, "freeform"),
                                  _param("limit", False, "freeform", "200")]},
      {"name": "status", "params": []},
    ],
  },
  ```

- **[README.md](../README.md):**
  - Add `findAnyFile` to the intro sentence's skill list (the line ending "shipped as
    **one plugin with one version**").
  - Append a table row after `gemini`, in the same HTML-list style: skill `findAnyFile`,
    invocation `/findAnyFile [verb] [args]`, description "Complete whole-volume file
    search by name through the Find Any File app's `searchfs` tool: sees what Spotlight
    skips, about 45 s per search; fails loudly when the app is not installed.", then
    `verbs` with `find` (each param with a few words, in signature order) and `status`.
  - Add `ccvi-skills:findAnyFile` to the namespaced-names list.
- **[marketplace.json](../.claude-plugin/marketplace.json):** extend both `description`
  strings to name `findAnyFile` in the existing sentence style (first: add it to the list
  of skill names; second: add "and complete file search via /findAnyFile [verb]"). Keep it
  valid JSON.
- **[CLAUDE.md](../CLAUDE.md) Layout block:** add `skills/findAnyFile/SKILL.md`,
  `skills/findAnyFile/scripts/find_any_file.py - findAnyFile fast-path script`, and
  `test/test_find_any_file.py - findAnyFile script tests; dev-only, never packaged`.

DONE-WHEN: `python3 build.py` succeeds, `python3 build.py --check` exits 0, and
`manifest.json` has a `findAnyFile` skill with verbs `find` (16 params) and `status`.

### 7. BBPI (`bbpi`)

Follow the repo CLAUDE.md BBPI ritual, with one change to the commit step:

- Bump `plugin/.claude-plugin/plugin.json` to the next patch version.
- `python3 build.py`, then `python3 build.py --check`, `python3 test/test_modes.py`,
  `python3 test/test_autoprompt.py`, `python3 test/test_gemini.py`, and
  `python3 test/test_find_any_file.py`. All must exit 0.
- **Commit by explicit paths, not `git add -A`.** The index already holds a staged rename
  that is not part of this work; leave it exactly as it is. Take the path list from
  `git status --short`, leaving out the two `work_skill_and_plugin_merge.plan.review.md`
  paths: it is every file this plan created or changed, this plan file, and every file
  `build.py` restamped. Then
  `git add <those paths>` and
  `git commit -m "findAnyFile: a new skill - complete file search through Find Any File's searchfs; v<new version>" -- <those paths>`.
  Push to `main`.
- `unzip -o -q ccvi-skills.zip -d ~/.ccvi/ccvi-skills/plugin/` and confirm the installed
  `plugin.json` shows the new version.
- Through the **installed** script
  (`~/.ccvi/ccvi-skills/plugin/skills/findAnyFile/scripts/find_any_file.py`), run
  `status`, then `find --ext fla --in ~/Desktop/working/texas_holdem` with a 240000 ms
  Bash timeout.

DONE-WHEN: the installed version reads the new version; the live `status` prints
`Find Any File 2.6.1`; the live `find` exits 0 and lists
`texas_holdem_tablet_MO_flashplayer.fla`.

## Out of scope

- Opening or scripting the Find Any File window (its AppleScript dictionary, saved
  searches, "in Finder selection"). The skill never takes the screen.
- Searching by contents, tags, comments, kind, or last-opened date.
- The `all disks`, `local disks`, and `network volumes` scopes of the app's menu. `in`
  takes `startup`, `home`, or one folder.
- A cache of earlier searches, and any `searchfs` flag not named in step 2 (especially
  `-n`, `-h`, `-H`).
- A fallback to `find` or `mdfind` inside the script. Exit 3 and exit 5 are the answer.
- Any edit to Keldon's global `~/.claude/CLAUDE.md`. (A line pointing agents at this
  skill may be worth adding; that is his call, raise it in the final report.)
- Any edit to ccvi-idea, to `../skills-anthropic`, or to `~/.ccvi/ccvi-skills/` other
  than the BBPI unzip.
- The staged rename already in this repo's index.

## Verification

- `python3 test/test_find_any_file.py`, `python3 test/test_gemini.py`,
  `python3 test/test_autoprompt.py`, `python3 test/test_modes.py`, and
  `python3 build.py --check` all exit 0.
- `unzip -l ccvi-skills.zip | grep skills/findAnyFile/` lists `SKILL.md` and
  `scripts/find_any_file.py`, and no test file.
- `FINDANYFILE_APP=/nonexistent python3 .../find_any_file.py find x` exits 3 with the
  loud three-line message.
- A live `find` from the installed copy prints the header lines and real paths in under
  120 s; a live `status` names version 2.6.1.
- `git status --short` afterwards shows only the pre-existing staged rename.
- In a **new** Claude Code session the skill list shows `ccvi-skills:findAnyFile`.
