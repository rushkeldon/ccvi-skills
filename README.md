# ccvi-skills

The skill suite for the **CCVI family** of products (Claude Code via IDE): ten
tightly-coupled Claude Code skills - `modes`, `plans`, `seedprompt`, `cleancode`,
`repos`, `autoprompt`, `aio`, `gemini`, `findAnyFile`, and `formats` - shipped as **one plugin with
one version**.

> If you are not using the CCVI family of products, these are probably not the skills
> you want. The suite assumes the CCVI host machinery is present (the modes loader and
> enforcement hook, the `<ccvi-modes>` sentinel, the Plan Editor, the auto-prompt and
> seedprompt consumers, the aio page server, and the toast host), and each skill assumes
> its siblings are installed.

Every script in the suite is stdlib Python and assumes `python3` (3.9 or newer), which the
CCVI host guarantees. `gemini` and `findAnyFile` are macOS-only, and `findAnyFile` also
needs the Find Any File app installed.

The host supplies three more sentinels. `<ccvi-aio epoch="N">` tells the `aio` skill where
the workspace lives: the global and project scopes, the project's hash-command prefix, the
window's page-server URL, and, on a Mac with the toast host installed, the toast script's
path. The other two are optional and serve the agent-loop autonomy log. A
`<ccvi-autonomy-log epoch="N">path</ccvi-autonomy-log>` block is rung 1 of the resolution
ladder; without it the ladder falls through to a `CLAUDE.md` `Autonomy logs:` line, then
to wherever existing `autonomy_log_*` files already live, then to
`<docDir>/logs/autonomy/`. A `<ccvi-doc-dir epoch="N">notes</ccvi-doc-dir>` block names
the project's plan directory, which is what `<docDir>` resolves to - it is an input to
that term, never a rung of its own. In both cases the **tag is the contract**; the
settings keys behind them are host-local.

Current version: ccvi-skills · v0.0.56

## The skills

| Skill | Invocation | What it does |
|---|---|---|
| modes | `/modes [verb] [param]` | Persistent response modes - binding per-session contracts, enforced by a fast-path script and a PreToolUse hook.<br>verbs<ul><li><code>plan</code> - markdown-only authoring stance; mutex with agent/agent-loop<ul><li><code>dir</code> - default dir for new <code>*.plan.md</code> (default <code>./</code>)</li></ul></li><li><code>agent</code> - full agency; the default stance</li><li><code>agent-loop</code> - autonomous keep-moving loop; clears all modes on entry<ul><li><code>pct</code> - context-usage % for session hand-off (20-99)</li><li><code>timerDuration=N</code> - fallback wakeup length in minutes (20-60, default 20)</li><li><code>subagents=...</code> - <code>peer</code> (default) \| <code>economy</code>, plus <code>required</code> (default) \| <code>optional</code></li></ul></li><li><code>one-word</code> - single-word responses</li><li><code>sbs</code> - step-by-step; one step then wait</li><li><code>exclude</code> - block writes matching globs<ul><li><code>patterns</code> - comma-separated globs</li></ul></li><li><code>include</code> - only allow writes matching globs<ul><li><code>patterns</code> - comma-separated globs</li></ul></li><li><code>exit</code> - exit one mode<ul><li><code>mode</code> - the mode to exit</li></ul></li><li><code>list</code> - echo the active modes</li><li><code>clear</code> - exit every mode</li></ul> |
| plans | `/plans [verb] [args]` | Lifecycle verbs for Cursor-compatible `*.plan.md` files, with a bundled frontmatter validator.<br>verbs<ul><li><code>write</code> - author the discussed plan<ul><li><code>name</code> - plan file stem</li></ul></li><li><code>review</code> - vet the plan's quality → report card<ul><li><code>plan</code> - the plan file</li><li><code>out</code> - report dir (default: beside the plan)</li><li><code>model</code> - delegate to a model, or inline</li></ul></li><li><code>verify</code> - audit todo status vs reality → report card<ul><li><code>plan</code> - the plan file</li><li><code>out</code> - report dir (default: beside the plan)</li><li><code>model</code> - delegate to a model, or inline</li></ul></li><li><code>update</code> - apply a report back into the plan<ul><li><code>plan</code> - the plan file</li><li><code>report</code> - the review/verify report</li></ul></li><li><code>build</code> - execute in place, flipping todos live<ul><li><code>plan</code> - the plan file</li><li><code>model</code> - delegate to a model, or inline</li></ul></li><li><code>archive</code> - sweep finished plans + their reports<ul><li><code>dir</code> - scan dir (top level)</li><li><code>archiveDir</code> - default <code>&lt;dir&gt;/archive</code></li><li><code>lenient</code> - count cancelled as terminal</li></ul></li></ul> |
| seedprompt | `/seedprompt [verb]` | One-use AI-to-AI session hand-offs at the well-known path the CCVI sidecar consumes and injects into the next session.<br>verbs<ul><li><code>write</code> - author the pending seed (overwrites)<ul><li><code>body</code> - seed body; composed from context if omitted</li></ul></li><li><code>read</code> - consume the pending seed: print + adopt it, then delete (one-use)</li><li><code>show</code> - print the pending seed's path + contents</li><li><code>clear</code> - delete the pending seed</li></ul> |
| cleancode | `/cleancode [noun] [verb] [args]` | Post-stabilization code consolidation - run once a version is done, tested, and green; every destructive stage verdict-gated, one git commit per stage.<br>verbs<ul><li><code>comments escrow</code> - copy every comment verbatim into the escrow + census report<ul><li><code>path</code> - target scope</li><li><code>escrowDir</code> - default <code>./comment_escrow/</code></li></ul></li><li><code>comments strip</code> - delete non-protected comments; refuses without a fresh escrow<ul><li><code>path</code> - target scope</li><li><code>escrowDir</code> - default <code>./comment_escrow/</code></li></ul></li><li><code>comments annotate</code> - write the ideal comment set for the finished code<ul><li><code>path</code> - target scope</li><li><code>escrowDir</code> - default <code>./comment_escrow/</code></li></ul></li><li><code>naming refactor</code> - single-symbol rename atom, full reference sweep<ul><li><code>symbol</code> - current name</li><li><code>newName</code> - replacement</li><li><code>path</code> - sweep scope</li><li><code>tier</code> - <code>local</code> \| <code>internal</code> \| <code>public</code> (default <code>internal</code>)</li></ul></li><li><code>naming propose</code> - dry run → <code>*.naming.proposal.md</code>, touches nothing<ul><li><code>path</code> - target scope</li><li><code>tier</code> - blast radius</li></ul></li><li><code>naming apply</code> - execute renames through naming refactor<ul><li><code>path</code> - target scope</li><li><code>tier</code> - blast radius</li><li><code>proposals</code> - edited proposal file</li></ul></li><li><code>conventions export</code> - render effective conventions as one editable file<ul><li><code>topic</code> - <code>naming</code> \| <code>comments</code> \| <code>all</code> (default <code>all</code>)</li><li><code>pathAndFileName</code> - output override</li></ul></li><li><code>conventions import</code> - codify in-scope divergences into the managed CLAUDE.md section<ul><li><code>pathAndFileName</code> - the edited conventions file</li></ul></li><li><code>conventions generate</code> - census actual practice into an import-ready conventions file<ul><li><code>strategy</code> - <code>majority</code> \| <code>recent</code></li><li><code>pathAndFileName</code> - output override</li></ul></li><li><code>run</code> - escrow → strip → rename → annotate, one commit per stage<ul><li><code>path</code> - target scope</li><li><code>verdict</code> - explicit verdict command</li><li><code>escrowDir</code> - default <code>./comment_escrow/</code></li><li><code>tier</code> - rename blast radius</li></ul></li></ul> |
| repos | `/repos [verb] [args]` | Local-forge PR pipeline - iterate a PR to polish privately on a local Forgejo, then export the refined result (branch, description verbatim, and only the root comments of UNRESOLVED threads) to the origin as a PENDING GitHub review a human submits.<br>verbs<ul><li><code>init</code> - one-time forge install + configure (idempotent re-run = verify & repair)</li><li><code>config</code> - per-repo config entry<ul><li><code>kind</code> - <code>template</code> \| <code>directions</code> \| <code>base</code></li><li><code>origin</code> - origin URL (default: the current repo's)</li><li><code>value</code> - set when present, show when absent</li></ul></li><li><code>sync</code> - push the base and current branch to the forge; no drafting, no PR<ul><li><code>force</code> - allow a non-fast-forward branch push via <code>--force-with-lease</code></li></ul></li><li><code>open</code> - push branch to the forge, open/refresh the local PR<ul><li><code>branch</code> - default: current branch</li><li><code>base</code> - default: entry's base, else origin default</li></ul></li><li><code>review</code> - Claude review → durable inline forge comments<ul><li><code>pr</code> - default: current branch's open forge PR</li></ul></li><li><code>status</code> - thread counts, export preview, base drift, preflight warnings<ul><li><code>pr</code> - default: current branch's open forge PR</li></ul></li><li><code>export</code> - stage the pending review on origin<ul><li><code>pr</code> - required (the outward-facing guard)</li><li><code>dryRun</code> - print the full payload, touch nothing</li><li><code>originPr</code> - attach the pending review to this EXISTING origin PR instead of creating one</li></ul></li><li><code>prune</code> - wipe the ephemeral forge: exported PRs + branches any time, unexported ones once 14+ days stale; the base branch never<ul><li><code>dryRun</code> - print what it would delete, touch nothing</li></ul></li></ul> |
| aio | `/aio [noun] [verb] [args]` | The CCVI aio workspace at two scopes (project first, then global): hash commands - <code>#name payload</code> turns the sidecar expands, with a per-project prefix so project names never shadow globals - and html, the pages, sites, and apps the sidecar serves at <code>/aio/&lt;name&gt;/</code> (global at <code>/aio/ccvi/&lt;name&gt;/</code>) on each window's loopback port, with live JSON data push and a file-backed store via the injected <code>/ccvi.js</code>, display as a macOS toast, and controls that send <code>#commands</code> back as ordinary turns.<br>verbs<ul><li><code>hashcmd write</code> - author or overwrite a command file<ul><li><code>name</code> - the command name (project names get the prefix)</li><li><code>scope</code> - <code>project</code> (default) \| <code>global</code></li></ul></li><li><code>hashcmd list</code> - what resolves now, collisions marked<ul><li><code>scope</code> - limit to one scope</li></ul></li><li><code>hashcmd show</code> - the winning file and its path<ul><li><code>name</code> - the command name</li></ul></li><li><code>hashcmd move</code> - promote to global or demote to project<ul><li><code>name</code> - the command name</li><li><code>scope</code> - destination</li></ul></li><li><code>hashcmd archive</code> - move into <code>hash_cmds/archive/</code>; never deletes<ul><li><code>name</code> - the command name</li></ul></li><li><code>html write</code> - scaffold <code>html/&lt;name&gt;/index.html</code> + <code>data/</code><ul><li><code>name</code> - the entry (folder and URL segment; not <code>ccvi</code>, <code>archive</code>, <code>index</code>, <code>themes</code>, or <code>clear</code>)</li><li><code>scope</code> - <code>project</code> (default) \| <code>global</code></li></ul></li><li><code>html list</code> - the entries that exist, with labels and URLs<ul><li><code>scope</code> - limit to one scope</li></ul></li><li><code>html url</code> - the URL of an entry<ul><li><code>name</code> - the entry</li></ul></li><li><code>html archive</code> - move into <code>html/archive/</code>; never deletes<ul><li><code>name</code> - the entry</li></ul></li><li><code>html toast</code> - display an entry as a macOS toast via the toast script on the sentinel's <code>toast:</code> line<ul><li><code>name</code> - the entry, or <code>clear</code> to dismiss every toast</li><li><code>scope</code> - <code>project</code> \| <code>global</code> (default: project first, then global)</li></ul></li></ul> |
| autoprompt | `/autoprompt [verb] [args]` | Send a prompt to the agent in another project: writes a CCVI auto-prompt dead drop into that project's per-worktree git dir and, when no live window is open there, opens it in the right IDE (a named one, else the IDE it last ran in, else Android Studio for Android, else a preference).<br>verbs<ul><li><code>send</code> - write the next drop; open the IDE if no live window<ul><li><code>projectDir</code> - a name under <code>workingDir</code>, or a path</li><li><code>prompt</code> - text, or a path to a <code>.md</code> file; the agent writes it if omitted</li><li><code>shouldStartIDE</code> - default true</li><li><code>ide</code> - <code>as</code> \| <code>idea</code> \| <code>vscode</code> \| <code>cursor</code></li></ul></li><li><code>open</code> - open the project in its IDE; send nothing<ul><li><code>projectDir</code> - the project</li><li><code>ide</code> - <code>as</code> \| <code>idea</code> \| <code>vscode</code> \| <code>cursor</code></li></ul></li><li><code>show</code> - what send would do + waiting drops; no arg shows the config<ul><li><code>projectDir</code> - the target project</li></ul></li><li><code>clear</code> - move waiting drops to the Trash<ul><li><code>projectDir</code> - the target project</li></ul></li><li><code>config</code> - show or set a config key<ul><li><code>key</code> - <code>workingDir</code> \| <code>idePreferred</code></li><li><code>value</code> - set when present, show when absent</li></ul></li></ul> |
| gemini | `/gemini [verb] [args]` | Google-grounded web search and page reading through the Gemini API, for any session: a web search in its own right, usable alongside or instead of any other search tool; key in the macOS Keychain.<br>verbs<ul><li><code>search</code> - grounded answer + sources (real URLs, one-line notes)<ul><li><code>query</code> - the brief</li></ul></li><li><code>read</code> - Gemini fetches 1-5 pages and answers from them<ul><li><code>urls</code> - 1-5 http(s) URLs</li><li><code>question</code> - default: summarize each page</li></ul></li><li><code>configure</code> - verify the key and pick a live model; Terminal key entry when there is no key<ul><li><code>force</code> - re-enter the key</li></ul></li></ul> |
| findAnyFile | `/findAnyFile [verb] [args]` | Complete whole-volume file search by name through the Find Any File app's `searchfs` tool: sees what Spotlight skips, about 45 s per search; fails loudly when the app is not installed.<br>verbs<ul><li><code>find</code> - one whole-volume search, filtered and capped<ul><li><code>name</code> - file-name fragment(s); all must match</li><li><code>ext</code> - the extension</li><li><code>in</code> - <code>startup</code> (default) \| <code>home</code> \| a folder path</li><li><code>kind</code> - <code>file</code> \| <code>dir</code> \| <code>any</code> (default <code>any</code>)</li><li><code>path</code> - text in the folder path</li><li><code>isExact</code> - match the whole name</li><li><code>isCaseSensitive</code> - match in exact case</li><li><code>shouldIncludePackages</code> - show items inside packages</li><li><code>shouldIncludeInvisible</code> - show invisible items</li><li><code>shouldIncludeTrash</code> - show items in the Trash</li><li><code>depthMax</code> - levels below <code>in</code></li><li><code>dateModifiedAfter</code> - lower bound on the modified date</li><li><code>dateModifiedBefore</code> - upper bound on the modified date</li><li><code>sizeMin</code> - bytes, or <code>K</code>/<code>M</code>/<code>G</code></li><li><code>sizeMax</code> - bytes, or <code>K</code>/<code>M</code>/<code>G</code></li><li><code>limit</code> - paths to print (default 200)</li></ul></li><li><code>status</code> - the app's version and path, the <code>searchfs</code> path, and which volumes can be searched</li></ul> |
| formats | `/formats [verb] [args]` | The `.<kind>.md` document formats the suite defines, named in the skill's description so every agent knows them: `.plan.md`, `.review.md`, `.verify.md`, `.prompt.md`, `.conventions.md`, `.naming.proposal.md`, and `.changes.md`. Each format's syntax stays with its owning skill; this one indexes them and scaffolds the ownerless ones.<br>verbs<ul><li><code>list</code> - every format, what it is for, and its owner</li><li><code>show</code> - what one format looks like, from its owner<ul><li><code>kind</code> - the format, such as <code>review</code></li></ul></li><li><code>new</code> - scaffold an ownerless format (today: <code>changes</code>)<ul><li><code>kind</code> - the format</li><li><code>subject</code> - what the file is about</li><li><code>pathAndFileName</code> - default: <code>&lt;subjectSlug&gt;.&lt;kind&gt;.md</code> in the doc dir</li></ul></li></ul> |

Inside Claude Code each skill is listed under the plugin prefix (`ccvi-skills:modes`, `ccvi-skills:plans`,
`ccvi-skills:seedprompt`, `ccvi-skills:cleancode`, `ccvi-skills:repos`,
`ccvi-skills:autoprompt`, `ccvi-skills:aio`, `ccvi-skills:gemini`,
`ccvi-skills:findAnyFile`, `ccvi-skills:formats`); the slash invocations above work as written.

## The /plans lifecycle

Phase 0 is **collaborate** - the unofficial one: no verb, no dialog. You and the agent
talk the work through (typically in `/modes plan`, which fences writes to markdown)
until the shape is agreed. Every phase after it is an explicit verb, and the verbs are
**independent atoms**: nothing auto-runs the next one, so you compose the loop and can
re-enter any phase at any time.

Note where the two graders sit: **`review` is the pre-build gate** (is this plan
buildable as written?) while **`verify` is the post-build audit** (did it actually
land?). `verify` only has something to say once `build` has flipped statuses - before
that every todo is `pending` and there is nothing to audit. Steps 6 and 7 are the
remediation loop: when a verify finds gaps, `update` records the truth and `build`
finishes the work, then verify again. `archive` waits until every todo is terminal.

```diagram
  0. COLLABORATE - the unofficial phase: no verb, no dialog
     talk the work through (typically inside /modes plan, which
     fences writes to markdown): research, resolve every decision,
     agree the shape. Nothing is authored yet.
        │
        ▼
  1. /plans write [name]
     author the agreed plan  ->  *.plan.md
        │
        ▼
  2. /plans review {plan} [out] [model]
     the plan's QUALITY as written: rails, stale refs, risk,
     hygiene, lint  ->  <plan>.review.md
        │
        ▼
  3. /plans update {plan} {report}
     broad latitude - restructure the plan freely
        │
        ▼
  4. /plans build [plan] [model]  ◀────────────────┐
     execute IN PLACE, flipping todos live:        │
     pending -> in_progress -> completed           │
     reality != plan?  STOP and surface            │
        │                                          │
        ▼                                          │
  5. /plans verify {plan} [out] [model]            │
     status vs. REALITY: is each "completed"       │
     todo ACTUALLY done? -> <plan>.verify.md       │
        │                                          │
        ├───────────────┐                          │
        │               ▼                          │
        │             6. [/plans update] if needed │
        │                narrow - status flips only│
        │               │                          │
        │               ▼                          │
        │             7. [/plans build]  if needed │
        │                finish the gaps ──────────┘
        │
        │  every todo terminal and true
        ▼
  8. /plans archive [dir] [archiveDir] [lenient]
     sweep the finished plan + its sibling reports into archiveDir
     (copy-verify-delete, never a bare move)
```

Reading the loop in one line: **collaborate → write → review → update → build →
verify → [update → build if needed] → archive when terminal**. `review` and `verify`
are the only producers of a report card and `update` is its only consumer, so each
grading pass costs one `update` to apply.

## Install

End users do not install this by hand - **CCVI installs the plugin automatically**.
The standard flow below is the development workflow:

```sh
claude plugin marketplace add /path/to/ccvi-skills   # this repo is its own marketplace
claude plugin install ccvi-skills
```

The plugin payload is everything under [plugin/](plugin/): the manifest (which also
registers the modes enforcement hook), the ten skills with their scripts and tools,
and the hook script.
`ccvi-skills.zip` at the repo root is the same tree, packaged reproducibly by
[build.py](build.py). [manifest.json](manifest.json) - emitted beside the zip and
into its root - is the machine-readable signatures contract for hosts: the suite
version plus each skill's verbs with ordered, typed param lists.

## Development

- One version governs the whole suite. It lives only in
  `plugin/.claude-plugin/plugin.json`; `python3 build.py` stamps it into every help
  display and this README, and packages `ccvi-skills.zip`. `python3 build.py --check`
  verifies nothing has drifted.
- `python3 test/test_modes.py` is the golden harness for the modes contract - it
  byte-locks the two LAW blocks and the echo contract between `SKILL.md` and
  `modes.py`.
- `python3 test/test_autoprompt.py`, `python3 test/test_gemini.py`, and
  `python3 test/test_find_any_file.py` run the real `autoprompt.py`, `gemini.py`, and
  `find_any_file.py` as subprocesses against a throwaway HOME and fakes (a fake Gemini
  server, a stub `searchfs`), so none of them touches the network, the Keychain, or a
  real volume search. The tests live outside `plugin/` and are never packaged.
- See [CLAUDE.md](CLAUDE.md) for the repo doctrine, versioning scheme, and release
  procedure.

## Provenance

`modes`, `plans`, and `seedprompt` were ported from the multi-surface
[skills-anthropic](../skills-anthropic) repo (modes 4.6.0, plans 3.2.0,
seedprompt 1.1.0) and tightened for the single-surface reality: non-Claude-Code
branches removed, sibling-skill and host hedges made plain statements. The other seven
(`cleancode`, `repos`, `autoprompt`, `aio`, `gemini`, `findAnyFile`, and `formats`) are native to
this repo, not ports.

## License

MIT - see [LICENSE](LICENSE).
