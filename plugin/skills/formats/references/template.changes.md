---
kind: changes
subject: <what this log is about: a command, a tool, an app>
updated: <YYYY-MM-DD, set by whoever adds an entry>
---

# <Subject>: changes

<One or two lines: what this log covers (a file, a tool, an app, a release line) and anything a
reader needs to interpret it. Delete every line in angle brackets when you fill this in.>

<!--
THE .changes.md FORMAT

One file per subject, named <subject>.changes.md. It serves as release notes, a rule change
log, or any other record of what changed over time.

- Front matter: `kind: changes`, `subject` (what the log is about), and `updated` (the date
  of the newest entry; whoever adds an entry sets it). Nothing else is required.
- Newest entry first. An entry is never rewritten once written; a correction is a new entry.
- Entry heading: "## <label> - <YYYY-MM-DD>". The label is whatever names the change: a version
  (1.4.0), a tag (peers), or a ticket key. With no label the heading is the date alone:
  "## <YYYY-MM-DD>". Work not yet released goes under "## Unreleased".
- An optional one-line summary follows the heading.
- Changes are grouped under these headings, in this order, using only the ones that apply:
  Added, Changed, Fixed, Removed, Deprecated, Security.
- One bullet per change: what changed, in the reader's terms. Then, when they apply, on the
  same bullet: "Why:" the reason (an incident, a decision and who made it), and a link to the
  ticket or PR.
- Optional closing lines for an entry, each on its own line:
  "Before:" where the prior state lives (a backup path, a commit, a previous version).
  "Migration:" what a user or caller must do because of this entry.
-->

## Unreleased

### Added

- <What is new.> Why: <reason>. <[KEY-123](https://example.com/KEY-123)>

### Changed

- <What behaves differently, including renames and moves.> Why: <reason>.

### Fixed

- <What was wrong and is now right.> Why: <the incident or report that showed it>.

### Removed

- <What is gone.> Why: <reason>.

Before: <backup path, commit, or previous version>
Migration: <what a reader must do, if anything>

## <label> - <YYYY-MM-DD>

<Optional one-line summary of this entry.>

### Changed

- <...>

Before: <...>
