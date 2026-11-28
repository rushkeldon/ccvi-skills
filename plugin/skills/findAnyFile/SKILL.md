---
name: findAnyFile
description: find•status - complete whole-volume file search by name through the Find Any File app's searchfs tool, via /findAnyFile [verb]. Use when a file must be found anywhere on the disk and Spotlight (mdfind) may have missed it - inside app bundles, hidden or unindexed folders, the Trash - or when the answer must be complete. About 45 seconds per search; never use `find` over the home folder instead. macOS only; requires Find Any File to be installed.
argument-hint: "[verb] [name] [ext] [in] [kind] [path] ..."
allowed-tools: Bash(python3:*)
# Machine-readable verb schema (host-facing). The prose below remains authoritative
# for the model; this block MIRRORS it for a host that renders a verb menu and
# generates each verb's dialog from `params`. Every fact here MUST also be stated in
# the prose - the skill stays fully usable in vanilla Claude Code.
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

# findAnyFile

Complete file search by name. This skill runs `searchfs`, a command-line tool bundled
inside the **Find Any File** app (Thomas Tempelmann). `searchfs` asks the file system's own
catalog for names: there is no index to be stale and no folder walk, so it sees every file
on the volume, including the ones Spotlight skips.

It is the slow, complete option. Measured on one machine, searching every `*.fla`:

| method | time | found | note |
|---|---|---|---|
| Spotlight (`mdfind`) | 0.4 s | 1505 | misses anything Spotlight does not index (inside app bundles, excluded folders) |
| `searchfs` (this skill) | 43 s | 1845 | complete |
| `find ~` | 281 s | 1369 | home folder only |

**The rule: Spotlight first.** For an ordinary user file, run
`mdfind 'kMDItemFSName == "*.fla"c'`, which answers in under a second. Use this skill when
the file may be somewhere Spotlight skips (inside an app bundle, a hidden or unindexed
folder, the Trash), or when the list must be complete. Never run `find` over the home
folder instead.

## Invocation

Single entry point - **`/findAnyFile [verb] [args]`**:

| Form | Effect |
|---|---|
| `/findAnyFile find [name] [ext] [in] [kind] [path] [isExact] [isCaseSensitive] [shouldIncludePackages] [shouldIncludeInvisible] [shouldIncludeTrash] [depthMax] [dateModifiedAfter] [dateModifiedBefore] [sizeMin] [sizeMax] [limit]` | One whole-volume search, filtered, printed as a short capped list |
| `/findAnyFile status` | The app's path and version, the `searchfs` path, the startup volume, and whether each mounted volume can be searched |
| `/findAnyFile` (no args) | Print the help cheat-sheet (see **Help output**) |

Natural language maps the obvious way: "find every .fla on this Mac" means `find` with
`ext`, and "is Find Any File installed?" means `status`.

## Run the script

Substitute `{SKILL_DIR}` with the "Base directory for this skill" path. Quote every value:

```bash
python3 "{SKILL_DIR}/scripts/find_any_file.py" find "<name>" [--ext "<ext>"] [--in "<where>"] [...]
python3 "{SKILL_DIR}/scripts/find_any_file.py" status
```

**Run every `find` with a Bash `timeout` of 240000 ms.** One search takes about 45
seconds, and the script itself gives up after 180 seconds (exit 7).

## Params

| param | script flag | meaning |
|---|---|---|
| `name` | positional | A fragment of the file name. Several are allowed, and all must match |
| `ext` | `--ext` | The extension, with or without the leading dot |
| `in` | `--in` | `startup` (the default: the whole startup volume), `home`, or a folder path |
| `kind` | `--kind` | `file`, `dir`, or `any` (the default) |
| `path` | `--path` | Text that must appear in the item's folder path |
| `isExact` | `--exact` | The name must equal the whole file name (needs exactly one `name`) |
| `isCaseSensitive` | `--case-sensitive` | Match `name`, `ext`, and `path` in exact case |
| `shouldIncludePackages` | `--include-packages` | Also show items inside packages (app bundles and the like) |
| `shouldIncludeInvisible` | `--include-invisible` | Also show invisible items |
| `shouldIncludeTrash` | `--include-trash` | Also show items in the Trash |
| `depthMax` | `--depth-max` | At most this many levels below `in` (a direct child is 1) |
| `dateModifiedAfter` | `--date-modified-after` | Modified on or after this date |
| `dateModifiedBefore` | `--date-modified-before` | Modified on or before this date |
| `sizeMin` | `--size-min` | At least this size |
| `sizeMax` | `--size-max` | At most this size |
| `limit` | `--limit` | How many paths to print (default 200); the results file always holds them all |

- At least one of `name` or `ext` is required.
- Dates are `yyyy-MM-dd` or `yyyy-MM-dd HH:mm:ss`, in local time.
- Sizes are bytes, or an integer followed by `K`, `M`, or `G` (powers of 1024).
- A size bound drops every folder from the results.
- Matching is case-insensitive unless `isCaseSensitive` is set.

## Reading the output

Three header lines, then the paths, sorted:

```text
findAnyFile: 7 found in 45.4 s (searched ".fla" on /System/Volumes/Data)
hidden: 2 in Trash, 14 inside packages, 3 invisible
showing 7 of 7 - full list: /Users/k/.ccvi/findAnyFile/results/20261128T062952Z_63473.txt
/Users/k/Desktop/working/texas_holdem/development/fla/texas_holdem_tablet.fla
```

- **The `hidden:` line means an include flag would show more.** It lists how many matches
  were left out, and why. It is absent when nothing was hidden.
- **"Invisible" is wider than dot-files.** It covers dot-named items and anything under a
  dot-named or Finder-hidden folder: `~/Library`, `~/.ccvi`, `.git`, and, in a
  whole-volume search, `/private`, `/usr`, and `/opt`. Much developer state lives there,
  so pass `shouldIncludeInvisible` when looking for config or tool files.
- **The full list is in the results file.** `grep` or page that file instead of searching
  again. With zero found the third line reads `showing 0 of 0` and no file is written.
  Results files older than 24 hours are deleted by the next search.

## Cost discipline

Every search takes about 45 seconds no matter how narrow it is, because `searchfs` always
scans the whole volume. `in` only filters afterwards. So:

- Run **one broad search**, then filter the results file.
- Never fire several searches in a row for variations of one question.
- Never run several at once: four in parallel took 53 to 66 seconds each.

## Exit codes

| code | meaning | the agent's next move |
|---|---|---|
| 0 | ok (zero results is still 0) | read the header lines, then the paths |
| 2 | usage error | fix the invocation |
| 3 | Find Any File, or its `searchfs` tool, is not installed | tell the user; stop. Never fall back to `find` silently |
| 4 | not macOS | say the skill is macOS-only; stop |
| 5 | the volume cannot be catalog-searched, or the path is not on a mounted volume | say which volume; a plain `find` on that volume is the alternative |
| 6 | `searchfs` failed some other way | report its stderr |
| 7 | timed out | report it; do not retry in a loop |

**Exit 3 is a loud stop.** Tell the user Find Any File is missing and where the script
looked. Do not substitute `find` or Spotlight without saying so.

## What this skill does not do

- No search by file contents, tags, comments, file kind, or last-opened date. The app's
  window does those, and `mdfind` covers most of them.
- No network volumes, and no "all disks" scope: `in` is the startup volume, the home
  folder, or one folder.
- It never opens the app's window and never takes the screen.
- It cannot search a volume without a catalog (an exFAT stick, for one): that is exit 5.
- macOS only: every verb exits 4 elsewhere.

## Help output

When the user runs `/findAnyFile` with no arguments (or asks what it can do), reply with
exactly this - no preamble, no postscript:

```text
/findAnyFile · v0.0.49 - complete file search via Find Any File's searchfs:
• find [name] [ext] [in] [kind] [path] [isExact] [isCaseSensitive] [shouldIncludePackages] [shouldIncludeInvisible] [shouldIncludeTrash] [depthMax] [dateModifiedAfter] [dateModifiedBefore] [sizeMin] [sizeMax] [limit] - one whole-volume search by name, filtered and capped
• status - the app's version and path, the searchfs path, and which volumes can be searched

Requires Find Any File (http://apps.tempel.org). About 45 s per search. Results file: ~/.ccvi/findAnyFile/results/.
```
