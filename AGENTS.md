# AGENTS.md

This file tells AI coding assistants, such as Claude Code and Codex, how to work in this repository; people will find the same rules, explained more fully, in [CONTRIBUTING.md](CONTRIBUTING.md).

If you're working on behalf of the maintainer, also follow [AGENTS_MAINTAINER.md](AGENTS_MAINTAINER.md). If you're working for anyone else, you can skip it.

## Project overview

Throwaway trial of the repo-template settings. Safe to delete.

> **This repository:** add a few lines on what the project is for and what each part holds, and which files to read before changing a part, then delete this note.

Read [README.md](README.md) first: it's the index of every file in `content/`, and says what each one is about.

The repository follows the template's layout, with each kind of content in its own top-level folder:

- `content/`: the material the repository exists to hold, such as writing, notes, and session notes; here, that's most of the repository.
- `docs/`: the repository's own documentation, and the shared style guides in `docs/style/`.
- Only the languages this repository uses have folders, guides, and CI jobs. Adding another one is a template update, not a new folder made by hand: [CONTRIBUTING.md](CONTRIBUTING.md#adding-a-language) says how, and it needs the maintainer's approval. Never remove a language from `.copier-answers.yml`, or change the kind or the license there: CI fails on each.
- `tools/`: the repository's own development tools.
- The governance files, such as this one, stay at the root.

## Setup and checks

Run the checks for every part your change touches before proposing a commit; [CONTRIBUTING.md](CONTRIBUTING.md#running-the-checks) has the full list. These are the commands CI runs, the same as in CONTRIBUTING.md. Each language's block applies once its project is in place; until then, report its checks as not yet available, with the reason.

```bash
# Markdown, from the repository root, with python-text-tools checked out beside
# this repository at the commit CI uses (CONTRIBUTING.md shows how); only tracked
# files are checked
uv run --locked --no-dev --project tools python tools/markdown/check_markdown.py --unwrap-markdown ../python-text-tools/unwrap-markdown/src/unwrap_markdown.py

# The repository's tools, starting from the repository root
cd tools
uv sync --locked
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy .
uv run --locked pytest
cd ..
```

- Report exactly what ran and what passed. Never invent a test result, and never call a check that couldn't run a pass.
- Never create or update a lock file (`uv.lock`, `package-lock.json`, `packages.lock.json`) without approval. If one is out of date, stop and tell the maintainer.
- When asked to use a tool, such as unwrap-markdown, run it as its documentation says. If it fails, report the exact error and stop; don't do its job some other way, which would lose the checks the tool exists for.

## Writing Markdown

- **Every paragraph is one unwrapped line.** Never wrap Markdown at 80 columns or any other width. CI checks every tracked Markdown file with unwrap-markdown, except those listed in `.unwrapignore`, and the same rule applies to pull request descriptions. Never add a file to `.unwrapignore` to make the check pass; fix the file, and ask the maintainer if you think it truly must not be unwrapped.
- **If lines must stay separate, end each one except the last with a backslash (`\`).** A stack of lines such as `**Term:** phrase`, one per line, is one paragraph in Markdown: GitHub already shows it as one run-on line, and unwrap-markdown joins it. Assistants write this pattern constantly; use a backslash, or a list when the lines are items, and never two trailing spaces. [Content style](docs/style/content.md) has the details.
- Commit message bodies are plain text wrapped at about 80 columns, not Markdown.

## Working with the content

- **Update the index.** Every commit that adds, removes, renames, or changes what a file in `content/` is about updates its entry in [README.md](README.md) in the same commit.
- **Record before summarizing.** Write the session note in `content/session-notes/` first, named `YYYY-MM-DD--HH-MM-SS--subject-with-dashes.md` in UTC; then update the summaries from it, citing it. Nothing in a summary rests on a conversation that isn't recorded here.
- **Label who decided.** `JOE` marks the maintainer's ideas and decisions; your own suggestions carry your name, such as `CLAUDE` or `GPT`, until the maintainer adopts them. Never present a suggestion as a decision.
- **The latest adopted decision wins**, unless it says otherwise; a suggestion stays a suggestion until the maintainer adopts it, however recent. When you find two files disagreeing, point it out and say which you followed, rather than quietly picking one.
- **Record decisions, not conversations.** A session note keeps what was decided and why, in your own words; never paste private conversations, personal details, or anything not meant to be public into the repository.

[Content style](docs/style/content.md#how-content-is-organized) explains these rules.

## Code style and tests

Follow [STYLE.md](STYLE.md), and the file for your language in [docs/style/](docs/style/): with [Content](docs/style/content.md) for Markdown. In short:

- Every docstring or doc comment is a specification written from the intended behavior, detailed enough to implement the function from, including its traps. Documentation always says more than the name.
- Comments explain why, not what. Names are full words that say exactly what a value is: ask "the result of what?" before writing `result`. Types are complete, in strict mode.
- Tests are named for what they check, the condition, and the expected result, in the form the language's guide gives; have documentation saying why they exist; follow Arrange-Act-Assert with an explaining comment on every section, never a bare label; and check expected values worked out independently of the code.
- Fix bugs test first: write the test, see it fail, then fix the code and see it pass. Never delete, skip, or weaken a test to make it pass.
- Fix every warning at its source; a suppression is narrow, names the rule, and says why.
- New dependencies must be well established and meet the [license rules](CONTRIBUTING.md#licenses): permissive licenses for anything published or installed with what's published, dependencies of dependencies included (Apache 2.0 accepted; any other license needs approval; never the GPL family or source-available licenses), and any OSI-approved license for development-only tools. A source-available build-time analyzer, or a proprietary tool used only during development, needs the maintainer's approval, and no required check may need a paid tool.
- Never reformat test fixtures or data files whose exact bytes matter.

## Rules specific to this repository

> **This repository:** list the rules an assistant must follow here that the general documents don't cover, such as which outputs are generated and must never be edited by hand, which parts must stay in step, and what must be treated as untrusted input. Link each one to where CONTRIBUTING.md explains it. Delete this note once the list is written.

## Commits and pull requests

Before writing a commit message or pull request description, gather the evidence as the commit message guide describes: the diff, and enough of `git log -p` to know what led to the change, the whole branch for a pull request.

When you write a commit message or pull request description for someone, use the full format in the [commit message guide](COMMIT_MESSAGE_GUIDE.md): a Conventional Commits subject, a plain-text body wrapped at about 80 columns that explains why the change was made and how it works, in the guide's sections, and a pull request description that fills in the detailed template, `.github/PULL_REQUEST_TEMPLATE/detailed.md`. The maintainer's own substantial work follows it too. **A person writing up their own small contribution doesn't**, even if you helped with the change: they can use the short template and a clear subject, as CONTRIBUTING.md's [Making a small fix](CONTRIBUTING.md#making-a-small-fix) says. Don't impose the detailed handoff on them; just make sure your help is credited, in the pull request or with the trailer below.

- Work on a feature branch from the latest `main`, named like `fix/short-description`, and bring it into `main` only through a pull request. Nothing is merged, tagged, or released without the maintainer's approval, and `main` is protected.
- End every commit you make with a trailer naming you and your model, such as `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`, and nothing that links to a private session.
- **Pushing a `v*` tag starts a release, which may publish packages and can't be undone.** Never create or push one unless the maintainer has approved that release.
- Never delete a branch, merged ones included. The one exception is archiving, when the maintainer approves it, as the commit message guide describes. That includes the temporary copies you make before a rebase: they stay, on this computer only.
- Before a pull request merges, its branch is rebased onto `main`, as the commit message guide's [Rebasing onto `main`](COMMIT_MESSAGE_GUIDE.md#rebasing-onto-main) describes: make a clearly named local copy first, check that it holds everything already on GitHub, compare the commits afterward, and push only that branch, naming the exact commit you push and, in the lease, the exact commit being replaced. Never use a bare `--force`, or `--force-with-lease` without that commit. In the maintainer's repository this needs the maintainer's approval; in a contributor's own fork it's up to the contributor. Otherwise don't amend or rebase published commits, force-push, or change branch protection unless the maintainer explicitly approves it for that case. If history seems to need rewriting, stop and ask.
- Never edit `.copier-answers.yml` by hand. Template updates arrive through `copier update`, as the commit message guide's [Updating from the template](COMMIT_MESSAGE_GUIDE.md#updating-from-the-template) describes.

## Security and privacy

- Report security problems privately, as [SECURITY.md](SECURITY.md) describes.
- Never put personal email addresses, credentials, private paths, session links, or conversation IDs in files, commits, trailers, or pull requests. Everything in this repository is public.

If anything here conflicts with the documents it links to, those documents win; point out the conflict to the maintainer.
