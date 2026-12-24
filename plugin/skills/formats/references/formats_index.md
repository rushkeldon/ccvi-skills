# Formats index - the `.<kind>.md` files

The index of the `.<kind>.md` formats this plugin writes: what each is for, which skill owns its
syntax, and where that syntax is defined. The owner's definition is the only one; this file
points at it and never restates it. This folder holds a full template only for a format that no
other skill owns.

Paths in this file are relative to the plugin root (installed at `~/.ccvi/ccvi-skills/plugin/`).
This file is `skills/formats/references/formats_index.md`.

## Formats

| Format | For | Owner | Syntax defined in | Front matter |
|---|---|---|---|---|
| `.plan.md` | a build plan with todos, Cursor-compatible | `/plans` | `skills/plans/SKILL.md` | `name`, `overview`, `todos`, `isProject`, `version`, and `updates` once revised |
| `.review.md` | a pre-build review of a plan | `/plans review` | `skills/plans/SKILL.md` | `plan`, `model` |
| `.verify.md` | a post-build check of the work against its plan | `/plans verify` | `skills/plans/SKILL.md` | `plan`, `model` |
| `.prompt.md` | a prompt handed to another session: a seed prompt or an autoprompt | `/seedprompt`, `/autoprompt` | `skills/seedprompt/SKILL.md`, `skills/autoprompt/SKILL.md` | optional host directives such as `session`, `modes`, `yolo`, `label`; the owner has the full list |
| `.conventions.md` | a project's naming and comment conventions, exported for editing and import | `/cleancode conventions` | `skills/cleancode/SKILL.md` | `topic`, `exported-at`, a baseline marker; generate adds `strategy`, `generated-from`, `sampled` |
| `.naming.proposal.md` | a dry-run rename proposal | `/cleancode naming propose` | `skills/cleancode/SKILL.md` | none specified by the owner |
| `.changes.md` | a change log or release notes for one subject | `/formats` | `skills/formats/references/template.changes.md` | `kind`, `subject`, `updated` |

The front matter column is a sketch for recognition. The owner's definition is the contract, and
it wins wherever the two differ.

Notes on single rows:

- `.review.md` and `.verify.md` files written before the report contract carry no front matter.
- `.prompt.md` front matter is an envelope the host EXECUTES and discards. A key there is an
  instruction, never a description, so the common keys below must not be added to it.
- `.conventions.md` has topic-scoped variants: `*.naming.conventions.md`,
  `*.comments.conventions.md`, and the plain `.conventions.md` for both. The glob
  `*.conventions.md` matches all three.
- `.naming.proposal.md` files on disk carry `topic`, `scope`, `tier`, and `verdict` (sampled
  2026-12-23), though the owner specifies none.

## Common front matter

Three keys mean the same thing in every format that has no owning skill. Today that is
`.changes.md`. A fourth, `version`, is optional and means the same thing wherever it appears.

| Key | Meaning |
|---|---|
| `kind` | the format: `changes`, and so on. Matches the file name's `.<kind>.md`. |
| `subject` | what the file is about: a command, a tool, an app, a ticket key. |
| `updated` | `YYYY-MM-DD` of the last change, set by whatever writes the file, never by hand later. |
| `version` | optional: the revision of THIS DOCUMENT, a quoted `"MAJOR.MINOR"` starting at `"1.0"`, as `.plan.md` defines it. Never the version of the subject, and never the format's schema version. A format carries it only when something reads it. |

No schema version, author, status, or tags: add a key on the day something reads it.

`version` is carried today by `.plan.md` alone, where `/plans` bumps it on every change of scope
and the plan editor shows it. `.changes.md` does not carry it: `updated` and the entry headings
already say what a revision counter would, and a subject's release number belongs in an entry
heading.

The skill-owned formats do not carry these keys. Each already has a key of its own doing the
same job, which its skill reads: `name` and `version` in a plan, `plan` in a review or verify, `topic` and
`exported-at` in a conventions file.

## Adding a format

Add a row here first, and add the format to the `formats` skill's description, which is how an
agent learns the format exists. If a skill owns the format, its syntax lives in that skill's
SKILL.md and this table points at it. If nothing owns it, write `template.<kind>.md` in this
folder, carrying the three common keys; `/formats new` then scaffolds it.
