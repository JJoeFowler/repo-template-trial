# repo-template-trial

Throwaway trial of the repo-template settings. Safe to delete.

This repository is written mainly for the AI assistants the maintainer works with, so they can be caught up from it instead of from scratch, and for anyone else following the work. Everything it holds is in [content/](content/), and this README is the index: it lists every file there, with what it's about.

> **Fill this README in**, then delete this note: replace the line above with what the work is, keep the index below current with every commit, and add a short "Where things stand" section if readers need one.

## How to use this repository (for AI sessions)

1. **Read this README first.** It lists every file in `content/` and what it's about, so you can decide what to open.
2. **The latest adopted decision wins.** Ideas get revised and replaced, so when two files disagree about a decision the maintainer adopted, the later adoption wins unless it says otherwise. A suggestion stays a suggestion until it's adopted, however recent it is. When you find a contradiction, point it out rather than quietly picking a side. Dated files sort chronologically.
3. **Decided and suggested are different.** Notes label each item `JOE` (the maintainer's idea or decision) or with an assistant's name, such as `CLAUDE` or `GPT` (a suggestion not yet adopted). Never treat a suggestion as settled.
4. **Every change needs evidence in the repository.** A session's decisions are written down in `content/session-notes/` first; then the summaries are updated from the note, in the same commit, citing it.
5. **Before committing anything, read the [commit message guide](COMMIT_MESSAGE_GUIDE.md)** and [AGENTS.md](AGENTS.md). Every commit that adds, removes, renames, or changes what a file is about updates this index in the same commit.
6. **Markdown is one line per paragraph**, and lines that must stay separate end with a backslash. CI checks every Markdown file with unwrap-markdown; [Content style](docs/style/content.md) has the rules.

## Naming convention

Dated files, such as session notes, are named:

```text
YYYY-MM-DD--HH-MM-SS--subject-with-dashes.md
```

- The date and time are when the item was written, in UTC.
- A double dash separates the date, the time, and the subject.
- The subject is lowercase, with dashes for spaces and punctuation removed.

Other files use short lowercase names with dashes.

## Layout

| Path | What it holds |
|------|---------------|
| [content/](content/) | Everything the repository exists to hold. |
| [content/session-notes/](content/session-notes/) | The record of each working session, written at its end. |
| [docs/style/](docs/style/) | The style guides every one of the maintainer's repositories shares. [Content style](docs/style/content.md) is the one that matters most here. |
| `tools/` | The repository's own development tools, used by CI. |

The governance files are at the root: [CONTRIBUTING.md](CONTRIBUTING.md), [AGENTS.md](AGENTS.md), the [commit message guide](COMMIT_MESSAGE_GUIDE.md), [STYLE.md](STYLE.md), [SECURITY.md](SECURITY.md), [SUPPORT.md](SUPPORT.md), the [Code of Conduct](CODE_OF_CONDUCT.md), and the [changelog](CHANGELOG.md).

## Index

### Session notes

*None yet.* Each note gets an entry here: its path as a link, then the date and time of the session, who wrote it, and what it covers.

## License

[MIT](LICENSE). Copyright (c) 2026 Joe Fowler. Material from other sources keeps its own terms, stated with it: the [Code of Conduct](CODE_OF_CONDUCT.md) is adapted from the Contributor Covenant, under its Creative Commons license.

This repository is a trial.
