# Content style

This file holds the rules for Markdown, starting with the writing in `content/`, the folder for the material a repository exists to hold: writing, notes, reference documents, and session notes. Its first two rules apply to every Markdown file in every repository, and CI enforces them on every tracked Markdown file except the few listed in `.unwrapignore`. [How content is organized](#how-content-is-organized) applies to `content/`, and [Markdown everywhere](#markdown-everywhere) to every Markdown file, including READMEs, the guides in `docs/`, and pull request descriptions. The rules about writing that apply everywhere, such as saying more than a name does and never claiming something that didn't happen, are in [STYLE.md](../../STYLE.md), and aren't repeated here.

**Where these rules come from.** Markdown here means [GitHub Flavored Markdown](https://github.github.com/gfm/), which is [CommonMark](https://commonmark.org/) plus tables, task lists, and a few other extensions, because GitHub is where these files are read. The rules follow those specifications, GitHub's own documentation on [basic writing and formatting syntax](https://docs.github.com/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax), and the conventions of [markdownlint](https://github.com/DavidAnson/markdownlint), the most widely used Markdown linter. The one deliberate departure from common practice is the first rule: paragraphs are never hard-wrapped.

## Paragraphs are one line

**Write each paragraph as one unwrapped line**, however long, including paragraphs inside list items and block quotes. Don't break prose at 80 columns or any other width.

The reason is how writing is reviewed. Changes to prose, above all in `content/`, are read with word-level diffs, such as `git diff --word-diff` or `git diff --color-words`, which show exactly which words changed within a paragraph. They work on wrapped text too, but they're far clearer when each paragraph is one line: in hard-wrapped text, a one-word edit rewraps the rest of the paragraph, and the diff shows every following line as changed. An unwrapped paragraph also displays at full width in every editor and on GitHub.

**CI checks every tracked Markdown file**, meaning every file Git tracks whose name ends in `.md`, in any letter case, wherever it is, using [unwrap-markdown](https://github.com/JJoeFowler/python-text-tools/tree/main/unwrap-markdown) from python-text-tools, which joins the lines of each paragraph and leaves code blocks, tables, lists, and every other structure alone. Its `--check` mode changes nothing and fails if any file has lines to join; `--write` fixes them. [CONTRIBUTING.md](../../CONTRIBUTING.md#running-the-checks) has the exact commands.

**What the check covers, in one place.** Every tracked Markdown file is checked, meaning every regular file Git tracks whose name ends in `.md`, in any letter case. Files listed in `.unwrapignore` are exempt from the unwrap and trailing-space checks, never from the link check; code blocks are exempt from the trailing-space check too. The link check covers the relative links and anchors its Markdown parser recognizes, and says which it can't. Symbolic links and submodules are reported, never read.

The exemption list is **`.unwrapignore`**, at the repository root. It's for files whose lines must never be joined, such as text copied verbatim from elsewhere, a generated file, or a test fixture whose exact bytes matter, never for a file that's simply inconvenient to fix. It uses `.gitignore`'s format, one pattern per line, and every pattern needs a comment above it saying why its files are exempt; CI refuses a pattern without one, and a pattern that no longer matches any file. The file's own header has an example.

## Lines that must stay separate end with a backslash

**If lines must stay separate, end each one except the last with a backslash (`\`).** This is the rule to remember, because the mistake it prevents is the most common one in Markdown written by AI assistants, and the check can't tell it apart from a hard-wrapped paragraph.

In Markdown, lines with no blank line between them are **one paragraph**. A plain line break inside a paragraph is only a "soft" break, which displays as a space. So a stack of lines like this one, which looks like four separate lines in the source:

```markdown
**Version:** 0.2.0
**Released:** 2026-12-17
**Supports:** Python 3.12 or newer
**Status:** beta
```

already displays on GitHub as one run-on line: "**Version:** 0.2.0 **Released:** 2026-12-17 **Supports:** Python 3.12 or newer **Status:** beta". unwrap-markdown doesn't cause that; it only makes the source match what readers already see, by joining the four lines into one, and CI fails until it's fixed. Either way, the lines have been lost.

A backslash at the end of a line is a **hard line break**: the next line starts on a new line, in the same paragraph. Put one at the end of every line except the last:

```markdown
**Version:** 0.2.0\
**Released:** 2026-12-17\
**Supports:** Python 3.12 or newer\
**Status:** beta
```

That displays as four lines, and unwrap-markdown leaves it exactly as it is. Two details matter:

- **The last line has no backslash.** A backslash at the end of a paragraph isn't a line break: there's no next line to break to, so it's displayed as a literal `\` character. The same goes for a line followed by a blank line or the end of the file. unwrap-markdown doesn't report this, so check for it when reviewing.
- **Never use two trailing spaces** for a line break, although Markdown allows it. The spaces are invisible, so a reader can't tell a break is there, and the repository's `.editorconfig` trims trailing whitespace, so most editors delete them on save without a word, and the lines silently run together again. A backslash is visible and survives every editor. CI enforces this: a line ending in spaces or tabs, outside a code block, fails the check.

When the lines are really something else, there's often a more fitting form. Each of these also passes the check unchanged:

- **A list**, when the lines are items of the same kind, which they often are. It's the conventional choice, and reads best:

  ```markdown
  - **Version:** 0.2.0
  - **Released:** 2026-12-17
  ```

- **Separate paragraphs**, with a blank line between them, when each line is a thought of its own.
- **A table**, when the items share columns, such as a name, a type, and a description for each.

The backslash is the right choice when the text itself is line by line, such as a block of labeled facts, a postal address, or verse.

## How content is organized

The main readers of `content/` include AI assistants being caught up on the work, so it's organized to be found and trusted:

- **[README.md](../../README.md) is the index.** It lists every file in `content/` with a short description of what it's about, grouped by folder, so a reader can decide what to open without opening everything. Every commit that adds, removes, renames, or changes what a file is about updates the index in the same commit.
- **Dated files are named so alphabetical order is chronological order**: `YYYY-MM-DD--HH-MM-SS--subject-with-dashes.md`, with the date and time when the item was written, in the repository's stated time zone, a double dash between the date, the time, and the subject, and the subject in lowercase with dashes for spaces and no punctuation. Other files use short lowercase names with dashes.
- **Session notes come first.** A working session's decisions are written down in `content/session-notes/`, as a dated file, at the end of the session. Summaries and reference documents are then updated from the note, in the same commit, and cite it. Nothing in a summary should rest on a conversation that isn't recorded here. A note records decisions and their reasons in its own words, not a transcript: nothing private, personal, or not meant to be public goes into the repository.
- **Decided and suggested are kept apart.** Notes label each item with who it came from: the maintainer's label for his own ideas and decisions, and the assistant's name, such as `CLAUDE` or `GPT`, for a suggestion that hasn't been adopted. A suggestion never becomes a decision by being repeated. [CONTRIBUTING.md](../../CONTRIBUTING.md#content) gives the repository's time zone and labels.
- **The latest adopted decision wins.** When two files disagree about something the maintainer decided, the later adoption wins unless it says otherwise, and the summaries say which source they follow. A suggestion doesn't override a decision just by being newer: it stays a suggestion until it's adopted. A contradiction someone finds is pointed out, not quietly resolved.
- **Write dates in full**, as in "December 17, 2026" in prose or `2026-12-17` in names and tables, never "yesterday" or "last week", because the file will be read long after it was written.

## Markdown everywhere

These rules apply to every Markdown file, in `content/` or not, alongside the one-line paragraphs and the backslash rule above.

### The baseline

- **Headings** use `#` marks, never underlines. Each file has exactly one top-level `#` heading, its title; heading levels go down one at a time, never skipping one. Headings use sentence case, with no trailing punctuation.
- **Lists** use `-` for bullets and `1.` for numbered steps. Put a blank line before and after a list. Indent the content of a list item, such as a code block or a second paragraph, to line up with the item's text.
- **Code** goes in fenced blocks with three backticks and a language name, such as `bash` or `python`, so it's highlighted; use `text` for output and anything that isn't code. Inline code, file names, commands, and identifiers use single backticks.
- **Emphasis** uses `**bold**` and `*italics*`. Bold is for the one phrase a skimming reader must not miss, not for decoration.
- **Tables** are for information that really has columns. Keep each cell short; a cell that needs a paragraph belongs in a list or a section instead.
- **Images** have alt text that says what the image shows, for readers who can't see it.
- **Files end with a single newline**, use UTF-8 and LF line endings, and have no trailing whitespace.

### Links that keep working

- **Link to other files in the repository with relative paths**, such as `[the commit guide](COMMIT_MESSAGE_GUIDE.md)`, never with a full GitHub URL. A relative link works on GitHub, in a fork, in a clone, and in an editor's preview; a full URL always points at the original repository's `main`.
- **Link to a section with its anchor**, such as `[Licenses](CONTRIBUTING.md#licenses)`. GitHub makes an anchor from a heading by lowercasing it, removing punctuation other than hyphens and underscores, and replacing spaces with hyphens. Renaming a heading breaks every link to it, so search for the old anchor before renaming one.
- **Link text says where the link goes**, such as "the [commit message guide](../../COMMIT_MESSAGE_GUIDE.md)", never "click [here](../../COMMIT_MESSAGE_GUIDE.md)".
- **CI checks relative links and anchors**, in every tracked Markdown file, with `tools/markdown/check_markdown.py`; files in `.unwrapignore` are exempt from unwrapping, not from working links. A link must lead to a file or folder Git tracks, so a link to a file that exists only on your machine fails. It reads Markdown as CommonMark does, so a link in a code block or an HTML comment isn't checked, and an anchor can be a heading's, as GitHub numbers repeated headings, or an `id` in HTML. Two kinds of link aren't checked: links written as raw HTML, and a reference-style link whose label is never defined, which Markdown treats as plain text. Links to other websites aren't checked automatically, because a website can be down for a moment without anything being wrong here; check them by hand when you add them.

### Pull request descriptions and release notes

Pull request descriptions, issue text, and release notes are Markdown too, so every rule here applies to them: one unwrapped line per paragraph, and a backslash where lines must stay separate. When a description is written to a file first, as with `gh pr create --body-file`, run unwrap-markdown on the file before using it. Commit messages are the exception: they're plain text, wrapped at about 80 columns, as the [commit message guide](../../COMMIT_MESSAGE_GUIDE.md#the-body) describes.

## What the checks catch, and what review catches

- **The checks catch**, in every tracked Markdown file: hard-wrapped paragraphs, including a stack of lines that should have ended in backslashes, which unwrap-markdown reports as lines to join; lines ending in spaces or tabs outside code blocks; and the relative links and anchors described above that don't resolve. The first two skip the files in `.unwrapignore`.
- **Review catches:** everything else in this file, including a backslash left at the end of a paragraph, Markdown that renders wrongly in a way none of the checks looks for, a stack that should have been a list or a table, a file missing from the index, a suggestion recorded as a decision, headings that skip a level, and link text that doesn't say where it goes. A passing check means the Markdown passed these specific checks, not that it renders correctly or is well written.
