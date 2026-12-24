# CLAUDE.md - ccvi-skills

Repo doctrine for agents working here. Read this before editing anything under
`plugin/`.

## What this repo is

The CCVI family's skill suite: the `modes`, `plans`, and `seedprompt` Claude Code
skills as **one plugin, one version, one zip artifact**. The repo is its own
marketplace.

## Layout

```text
ccvi-skills/
  .claude-plugin/marketplace.json    - this repo is its own marketplace; source ./plugin
  plugin/
    .claude-plugin/plugin.json       - name, CANONICAL VERSION, hook registration
    hooks/enforce_modes.py           - PreToolUse hook (modes write filters)
    skills/modes/SKILL.md
    skills/modes/scripts/modes.py    - modes fast-path script
    skills/plans/SKILL.md
    skills/plans/tools/              - plan-check.cjs, archive-plans.sh, vendor/js-yaml.min.js
    skills/seedprompt/SKILL.md
    skills/cleancode/SKILL.md
    skills/cleancode/references/       - per-verb depth, read on demand
    skills/repos/SKILL.md
    skills/autoprompt/SKILL.md
    skills/autoprompt/scripts/autoprompt.py - autoprompt fast-path script
    skills/gemini/SKILL.md
    skills/gemini/scripts/gemini.py   - gemini fast-path script
    skills/findAnyFile/SKILL.md
    skills/findAnyFile/scripts/find_any_file.py - findAnyFile fast-path script
    skills/formats/SKILL.md           - its DESCRIPTION is how agents learn the .<kind>.md formats
    skills/formats/references/         - formats_index.md, template.changes.md; read on demand
  test/test_modes.py                 - golden harness; dev-only, never packaged
  test/test_autoprompt.py            - autoprompt script tests; dev-only, never packaged
  test/test_gemini.py                - gemini script tests; dev-only, never packaged
  test/test_find_any_file.py         - findAnyFile script tests; dev-only, never packaged
  build.py                           - stamp + README + manifest + zip + --check
  manifest.json                      - built artifact: signatures contract for hosts
  doc/                               - plans live here; doc/archive/ for finished ones
  README.md
  CLAUDE.md
  ccvi-skills.zip                    - built artifact: the plugin/ tree at zip root
```

## Skill shape - one skill per noun, references per verb

**The rule.** One skill per noun. Keep the verb surface on that skill, keep the host
`verbs:` schema single-sourced, keep shared doctrine stated once, and push verb-specific
depth into `references/` files that load only when that verb runs.

**Why it needs stating: a SKILL.md body loads WHOLE on invocation.** Measured
2026-10-29: `modes` 731 lines / ~16.6k tokens, `plans` 694 / ~10.4k, `cleancode` 669 /
~10.0k, `repos` 529 / ~7.7k, `seedprompt` 195 / ~3.1k. That cost is real, and it makes
splitting a fat skill into one-skill-per-verb look attractive - each body would be small.
On token arithmetic alone it even wins, because descriptions are always resident while
bodies are conditional: ten thin skills cost a few hundred tokens of description forever
to save ~14k on the turns that invoke them.

Resist it anyway, for three costs that do not appear in a token count:

- **The host verb schema is a consumer contract.** `plans` and `repos` carry a
  machine-readable `verbs:` block in frontmatter that CCVI reads to render its verb menu
  in lifecycle `order` and to generate each verb's dialog from `params`. One skill owns
  that ordered list. Split the skill and the picker has no skill to read - this breaks
  CCVI's UI, not just its ergonomics.
- **The thick part of a skill is SHARED, not per-verb.** `modes`' bulk is the storage
  location, the session-id resolution, the echo contract, the PreToolUse hook, the host
  sentinel fast path, and the write-unconditionally rule - none of which belong to one
  verb. Split it and that half either duplicates per skill (N copies that drift, the
  hand-mirrored-defect hazard multiplied) or moves behind a reference every one of them
  must load, which restores the tokens and adds a hop.
- **Dispatch gets less reliable.** With one skill the agent invokes it and then routes to
  the verb *with the doctrine already in context*. With one skill per verb the model picks
  from one-line descriptions having read no doctrine. Choosing `exclude` when the user
  meant `include` is a wrong action, not a slow one.

**So when a SKILL.md gets heavy, move depth OUT, do not break the skill UP.** `cleancode`
is the worked example: a thin body beside `references/comment_conventions.md` and
`references/naming_conventions.md`, read on demand. At 8-10k, `plans`, `cleancode`, and
`repos` are fine and need nothing. `modes` is the one outlier, and its remedy is the same
move, not a restructuring.

**Corollary for a new skill:** verbs that share an invariant belong on one skill. Two
verbs whose correctness depends on the same rule must not be able to drift, and separate
skills are exactly how that rule ends up stated twice.

## The tight-coupling doctrine

- The three skills ship together and **may assume each other is present**
  (`/plans build` bridges through `/modes agent` unconditionally; the agent-loop
  mode hands off via `/seedprompt write`).
- The skills **may assume the CCVI host is present**: the modes loader hook, the
  enforcement hook, the `<ccvi-modes>` sentinel, the Plan Editor, the seedprompt
  sidecar consumer. Runtime-resilience branches (a missing python3, a denied tool,
  a sentinel absent this turn, the sidecar not firing) stay; surface hedges do not.
- The skills **may assume `python3`** (3.9 or newer) on every platform. The CCVI host
  guarantees it: when `python3` is missing, ccvi-idea's "Python is required" card detects it
  and offers a one-click install. See ccvi-idea's
  `doc/ref/python_provisioning_spike.md` and its CLAUDE.md "Python is required". The
  missing-python3 branch above stays as a **fallback for resilience, not a supported
  configuration**. Do not grow new features around it, and do not port the scripts to Node
  to avoid Python.
- **No surface variants, ever.** This suite targets Claude Code inside the CCVI
  family only. Do not reintroduce Chat/Cowork/Desktop branches, variant dirs, or
  propagation machinery.

## Versioning and releases

- The suite version lives **only** in `plugin/.claude-plugin/plugin.json`. It starts
  at `0.0.0` and increments patch-wise: `0.0.1` ... `0.0.99`, then rolls to `0.1.0`.
  `1.0.0` is a deliberate future ship decision, not an increment.
- Release procedure is **BBPI** (below). Never bump inside build.py; the script
  stamps, it never bumps.
- `python3 build.py --check` must exit 0 before any release: it verifies all stamps
  and the zip's currency.

## Consumer contracts (ccvi-idea depends on these - breaking one is a MAJOR event)

The ccvi-idea build pulls this repo's artifacts and hard-depends on:

- **Zip layout:** the zip root IS the plugin payload (ccvi-idea extracts it to
  `~/.ccvi/ccvi-skills/plugin/`), and `skills/plans/SKILL.md` exists at that root
  (treat every `skills/<skill>/SKILL.md` path the same way). Moving either is a
  breaking change: it takes a deliberate major-style version decision AND a
  heads-up to ccvi-idea before it lands - never a silent refactor.
- **`manifest.json`** - the machine-readable signatures contract, emitted by
  build.py both beside the zip (so Gradle/Kotlin read the version without opening
  the archive) and inside the zip root. It carries the plugin version and, per
  skill, the verbs with ORDERED param lists (literal `name`, `required`, optional
  `kind` hint from {plan-file, dir, file, model, flag, freeform}, optional
  `default`). The `MANIFEST_SKILLS` structure in build.py is the canonical source:
  **any verb or param change in a SKILL.md must update it in the same commit**
  (`--check` has a drift tripwire, but it only catches renames, not param edits).
  SKILL.md prose is documentation; the JSON is the contract hosts consume.
- **Marketplace shape:** repo-as-marketplace with `.claude-plugin/marketplace.json`
  pointing at `plugin/` - the install pipeline is designed around it; keep it.
- **`<ccvi-autonomy-log>` sentinel** - where agent-loop writes its autonomy log. **The
  tag is the contract; the setting key behind it is host-local** and is deliberately not
  pinned here (ccvi-idea's namespace differs from any name this repo would invent). The
  host reads its autonomy-log-directory setting (unset/empty = the skill's own ladder
  decides) and injects
  `<ccvi-autonomy-log epoch="N">path</ccvi-autonomy-log>`, with the same trust and epoch
  rules as `<ccvi-modes>`. This is rung 1 of the four-rung ladder in the modes skill's
  autonomy-log section and is **inert until ccvi-idea implements it**: the ladder
  degrades to rungs 2-4 (a `CLAUDE.md` `Autonomy logs:` line, follow-suit discovery, then
  `<docDir>/logs/autonomy/`), so the suite ships fully functional without the host side.
  Keep the tag spelling in sync across the two repos.
- **`<ccvi-doc-dir>` sentinel** - the project's plan directory, injected as
  `<ccvi-doc-dir epoch="N">notes</ccvi-doc-dir>` with the same trust rules as
  `<ccvi-modes>` and its own independent epoch counter (highest-epoch-wins is evaluated
  per tag). It feeds `<docDir>`, which rungs 3 and 4 of the autonomy-log ladder both
  consume, and it is **never a rung** - rungs 1-3 are evaluated first, and the hint alone
  never resolves the ladder. A value that is absolute or contains `..` is ignored, as is a
  blank body (blank-is-a-miss applies to `<ccvi-autonomy-log>` too). Also **inert until
  ccvi-idea emits it**: without it `<docDir>` falls back to probing for `doc/` or `docs/`.
  Its purpose is a host whose plan directory is set to something other than `doc` - without
  the hint, plans land in `notes/` while logs land in `doc/logs/autonomy/`.
- **`<ccvi-aio>` sentinel** - where the aio workspace (hash commands and html) lives, for
  the `/aio` skill. Injected by ccvi-idea as a four-line body (plus the optional `toast` line below) with the same trust
  rules as `<ccvi-modes>` and its own epoch counter:

  ```text
  <ccvi-aio epoch="2">
  global: /Users/k/.ccvi/aio
  project: /Users/k/.ccvi/projects/-Users-k-Desktop-working-projectx/aio
  prefix: projectx-
  url: http://127.0.0.1:17396/
  toast: /Users/k/.ccvi/toast/toast_display.mjs
  </ccvi-aio>
  ```

  `url` (added 2026-11-03) is the window's page-server origin and is absent until the server
  binds. It exists because a resumed session replays the system prompt snapshotted at
  session creation, so the capability blurb cannot be trusted to carry the port.

  `toast` (added 2026-11-10) is an optional FIFTH line, `toast: <absolute path of
  toast_display.mjs>`, present only on macOS with the toast host installed. **No `toast`
  line means toasts are unavailable on that host**, and `/aio html toast` says so and stops.
  The script lives at a stable path (`~/.ccvi/toast/toast_display.mjs`), but the skill names
  it only through this line, never by guessing or falling back to that path, so a host that
  omits the line fails visibly and gets fixed.

  Both paths are absolute by nature (this sentinel states a fact, not a preference, so the
  `<ccvi-doc-dir>` containment rule does not apply). `prefix` is the project's hash-command
  namespace. Without the sentinel the skill knows only the global scope (`~/.ccvi/aio`)
  and say the project scope is unknown. The five line labels, the tag, and ccvi-idea's
  `<ccvi-hash-cmd>` wrapper and html routes are frozen in ccvi-idea's
  `doc/contracts/aio.md`; a rename is a coordinated change across both repos.
- **`ccvi_manifest.json`** - an aio html entry's metadata file, `<scope>/html/<name>/ccvi_manifest.json`.
  Keys, all optional: `label`, `order`, `hidden`, `failover` (default true), and a `toast` block
  (`width`, `height`, `timeoutMs`, `capturesOutside`, `shadowBottom`, `description`, `useWhen`,
  `fields`). Its `label`/`order`/`hidden` win over the older `ccvi:*` meta tags, which stay a
  fallback. `/aio html write` scaffolds it. Frozen in ccvi-idea's `doc/contracts/aio.md`
  (the `toast` block in `doc/contracts/toast.md`).
- **The toast script's CLI** - run as `~/.ccvi/node/current/bin/node <toast path> <verb>`:
  `list [--json]`, `describe <name> [--scope project|global]`, `display <name> [--data-json
  JSON | --data-stdin] [--id ID] [--scope project|global] [--theme NAME] [--timeout-ms N]
  [--dir auto|ltr|rtl]`, `dismiss <id>`, and `clear` (every toast on screen, and any waiting).
  Exit codes: `0` ok (prints `toast displayed: <id>`, `toast dismissed: <id>`, or `toasts
  cleared`), `2` bad request (its output lists the page's fields, and `/aio html toast` treats
  that as the field reference), `3` no live CCVI window, `4` toast host not installed (absent,
  or present but unable to run). `display` validates the whole request (page, fields, theme,
  arguments) before the window (3) and host (4) checks, so exit 2 and its field list work on
  any machine. Frozen in ccvi-idea's `doc/contracts/toast.md`; a verb, flag, or exit-code
  change is a coordinated change across both repos.

- **The autoprompt script, as ccvi-idea's sidecar calls it** - for a page click aimed at a
  project with no live window (ccvi-idea `sidecar/src/aio_autoprompt.ts`):
  `python3 <plugin>/skills/autoprompt/scripts/autoprompt.py send <projectDir> --prompt-stdin`
  (a `CCVI.send({ to })`: writes the drop and opens the IDE) and
  `python3 <plugin>/skills/autoprompt/scripts/autoprompt.py open <projectDir> [--ide <ide>]`
  (a `CCVI.focusWindow({ to })`: opens the IDE, writes nothing). The sidecar reads the first
  stdout line starting `ide:`; exit `0` success, `1` refusal (a `refused:` line), `2` usage
  error, which the sidecar reads as "this ccvi-skills predates `open`". The script path, the
  verbs, the flags, the `ide:` line, and the exit codes are the contract; frozen in ccvi-idea's
  `doc/contracts/auto_prompt.md` and `doc/contracts/aio.md` ("A project with no live window").

## BBP / BBPI - bump, build, push, install (the end-of-work ritual)

At the end of any finished bit of work - a plan built, a fix landed, any coherent
chunk done - run **BBP** automatically, without being asked:

1. **bump** - read the current version from `plugin/.claude-plugin/plugin.json` and
   increment the LAST segment: `0.0.0` → `0.0.1` → ... → `0.0.99`, then roll over to
   `0.1.0`. Edit plugin.json only; build.py propagates from there.
2. **build** - run `python3 build.py`. This stamps the new version into every help
   display AND into `README.md` (the README displays the current version - never
   skip the build thinking only code changed), and rebuilds `ccvi-skills.zip`.
   Then verify: `python3 build.py --check` and `python3 test/test_modes.py` both
   exit 0.
3. **push** - `git add -A`, commit with a message describing the work (not just
   "bump"), and push to `main`.
4. **install** (the `I` in BBPI) - refresh this machine's live CCVI install so the
   new build is immediately usable:
   `unzip -o -q ccvi-skills.zip -d ~/.ccvi/ccvi-skills/plugin/` - the same
   extraction the ccvi-idea host performs (the zip root IS the plugin payload, per
   the consumer contract above). Verify the installed
   `~/.ccvi/ccvi-skills/plugin/.claude-plugin/plugin.json` shows the new version.
   Note: the ccvi-idea IDE plugin bundles the zip at ITS build time, so a plugin
   restart alone never picks up a new suite version - this step is what does.
   New/changed skills register in the NEXT Claude Code session, not the current one.

The user typing `BBP` or `BBPI` (any casing) is a direct order to run the ritual
now. Run all four steps either way - `BBP` is the historical name, not a
three-step subset.

## Hard rules

- **LAW blocks are byte-locked.** The `<!-- LAW:plan -->` and
  `<!-- LAW:agent-loop -->` blocks in `plugin/skills/modes/SKILL.md` must stay
  byte-identical to the copies `modes.py` emits; `test/test_modes.py` asserts this.
  Never edit inside a LAW block. Their bare code fences are intentional - do not tag
  them.
- **Run the harness after touching modes:** `python3 test/test_modes.py` must exit 0.
- **Tag every code fence** in every repo markdown file (the plans skill's rule 5):
  real language for source, `text` for reflowable prose/output, `diagram` for
  alignment-critical blocks. The two LAW fences are the only sanctioned bare fences.
- **Plan workflow:** author plans into `doc/` (`*.plan.md`), archive finished ones
  into `doc/archive/` (`/plans archive doc`).
- **The /plans lifecycle diagram lives in two places and must stay byte-identical:**
  the README's ` ```diagram ` block and the `/plans` help output in
  `plugin/skills/plans/SKILL.md`. Edit one, copy it to the other in the same commit -
  `build.py --check` fails on drift. The lifecycle it documents is
  collaborate → write → review → update → build → verify → [update → build if needed]
  → archive; note that `review` is the PRE-build gate and `verify` the POST-build
  audit. The `verbs:` frontmatter `order:` keys are a host MENU order (a logical verb
  catalog), deliberately NOT this execution order - do not "fix" one to match the
  other.
- **`../skills-anthropic` is a frozen quarry** - read-only reference; never write to
  it, and never re-import its multi-surface machinery.
- Commits and pushes happen through the **BBP** ritual (see above) at the end of a
  finished bit of work - not mid-work, and never with unrelated changes swept in
  unknowingly.

## Future direction (named so nobody re-invents it)

**Vendor conditionals**, not surface variants: if the suite ever targets a second
engine (e.g. Codex via the Agent Skills open standard), the plan is conditional
branches inside the single SKILL.md bodies - the agent-loop LAW's host-generic
degradation language is the substrate for this. It is deliberately unbuilt; do not
start it without the user's direction.
