---
name: formats
description: list•show•new - the `.<kind>.md` document formats this plugin defines - `.plan.md` build plan, `.review.md` pre-build plan review, `.verify.md` post-build check, `.prompt.md` hand-off prompt to another session, `.conventions.md` naming and comment rules, `.naming.proposal.md` rename dry run, `.changes.md` change log or release notes. Use via /formats [verb] when writing or reading one of these files, starting a change log or release notes, or asked what document formats exist.
argument-hint: "[verb] [kind] [subject] [pathAndFileName]"
# Machine-readable verb schema (host-facing). The prose below remains authoritative
# for the model; this block MIRRORS it for a host that renders a verb menu and
# generates each verb's dialog from `params`. Every fact here MUST also be stated in
# the prose - the skill stays fully usable in vanilla Claude Code.
verbs:
  list: { order: 1, params: [] }
  show: { order: 2, params: [ { name: kind, type: string, required: true } ] }
  new:  { order: 3, params: [ { name: kind,            type: string, required: true },
                              { name: subject,         type: string, required: true },
                              { name: pathAndFileName, type: string, required: false } ] }
---

# formats

The `.<kind>.md` files are a small family of typed markdown documents. The part of the file
name before `.md` says what the file is, so a file is recognizable and findable by glob without
being opened. This skill is the family's front door: it says which formats exist and who owns
each, and it scaffolds the one format no other skill owns.

**This skill defines nothing that another skill owns.** Each format's syntax has exactly one
definition, in its owner. Read the owner; never restate or guess a format from memory.

## Invocation

| Directive | Action |
|---|---|
| `/formats list` | List every format: what it is for and which skill owns it |
| `/formats show {kind}` | Say what one format looks like, from its owner's definition |
| `/formats new {kind} {subject} [pathAndFileName]` | Create a new file of an ownerless format from its template |
| `/formats` (no args) | Print the help cheat-sheet (see **Help output**) |

`kind` is the part between the dots, with or without them: `changes`, `.changes.md`, and
`changes.md` all mean the same. Natural language maps the obvious way: "what document formats
do we have" means `list`, "what does a review file look like" means `show review`, and "start a
change log for the importer" means `new changes importer`.

## The two reference files

Both sit in this skill's `references/` folder. Substitute `{SKILL_DIR}` with the "Base
directory for this skill" path. Read one only when a verb below says to.

- `{SKILL_DIR}/references/formats_index.md` - the index: every format, its purpose, its owner,
  and where its syntax is defined. Its paths are relative to the plugin root, which is
  `{SKILL_DIR}/../..`.
- `{SKILL_DIR}/references/template.changes.md` - the `.changes.md` format: a fill-in template
  whose comment block is the format's definition.

## `/formats list`

Read `formats_index.md` and reply with its Formats table, trimmed to format, purpose, and owner.
Add nothing from memory.

## `/formats show {kind}`

1. Read `formats_index.md` and find the row for `kind`. No row: say the format is not in the
   index, list the kinds that are, and stop.
2. If `references/template.<kind>.md` exists, read it and describe the format from it: the
   front matter, the heading and section rules, and the optional lines.
3. Otherwise the format has an owning skill. Read the file its "Syntax defined in" column names
   and describe the format from that definition: where the file goes, its front matter, and
   its body. Name the owner's verb that writes it (`/plans write`, `/plans review`,
   `/cleancode conventions export`, and so on), because that verb is how such a file gets made.

## `/formats new {kind} {subject} [pathAndFileName]`

1. Look for `references/template.<kind>.md`. If there is none, the format has an owner:
   say which verb writes it (from the index) and stop. `new` never hand-writes a format another
   skill owns.
2. Resolve the destination. `pathAndFileName` wins when given. Otherwise the file is
   `<subjectSlug>.<kind>.md` in the project's doc directory: the `<ccvi-doc-dir>` value when the
   host supplies one, else `doc/` or `docs/` if one exists, else the project root.
   `subjectSlug` is `subject` lowercased with every run of non-alphanumerics folded to `_`.
3. If the destination exists, do not overwrite it. Say so, and offer to add an entry to it
   instead.
4. Write the file from the template: fill `subject`, set `updated` to today, write the title
   and the one or two intro lines, and remove every `<angle bracket>` placeholder and the
   template's comment block. Keep only the entry headings and group headings that have real
   content; an empty `## Unreleased` is the right starting point when there is nothing to
   record yet.
5. Report the path written.

**Adding an entry to an existing `.changes.md`** follows the same template: read
`template.changes.md` for the rules (newest first, entries never rewritten, the fixed group
order, `Why:`, `Before:`, `Migration:`), add the entry, and set `updated` to today.

## Help output

When the user runs `/formats` with no arguments (or asks what it can do), reply with exactly
this - no preamble, no postscript:

```text
/formats · v0.0.59 - the .<kind>.md document formats:
• list                                    - every format, what it is for, and its owner
• show {kind}                             - what one format looks like, from its owner
• new {kind} {subject} [pathAndFileName]  - scaffold an ownerless format (today: changes)

.plan.md .review.md .verify.md (/plans) · .prompt.md (/seedprompt, /autoprompt) · .conventions.md .naming.proposal.md (/cleancode) · .changes.md (/formats)
```
