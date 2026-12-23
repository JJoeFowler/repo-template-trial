<!--
This is the detailed template, for substantial changes and for every pull request an AI assistant prepares. For a small change, the shorter default template is enough. How to fill this in: each section below says what it's for and shows a short example, in comments like this one. Comments don't show once the pull request is posted, so you can leave them or delete them.

The description is a handoff to someone who hasn't seen your work: a reviewer now, or an AI assistant months from now. From it alone, they should understand what changed, why, how it works, and what still needs checking.

Before writing, read the whole branch: `git log -p --reverse origin/main..HEAD` and `git diff origin/main...HEAD`, after `git fetch origin` (`upstream` in a fork). The commit message guide's "Gather the evidence for a pull request" says more.

These rules apply to every section:
- Write each paragraph as one long line, never wrapped. Lists, code blocks, and tables keep their structure.
- Fill in every section. If one doesn't apply, write "Not applicable" and why in a few words; that's normal for sections a change doesn't touch. If something is still open, write "TBD", what's missing, and who will resolve it.
- Tick the type, part, and platform boxes for whatever applies, and leave the rest; they need no explanation. Tick an acceptance, testing, safety, or author box only when it's actually true for the revision you describe, and say briefly why any of those is left unticked.
-->

# 🚀 Pull Request

## 📋 Summary

<!--
What this pull request does and why it matters, in two to four sentences, for someone deciding whether to read the rest. Describe the effect, not the files.

Example: Adds the notes from the December 17 working session and updates the world summary from them. The session settled who founded the river city: refugees, not traders. That changes the summary's history section and two character notes.
-->

## 🧩 Related Work

- **Issue(s):** <!-- "Closes #12" for an issue this pull request resolves (GitHub closes it on merge), "Related to #12" for one it only touches, or "None". -->
- **Related pull requests:** <!-- Earlier or follow-up pull requests this one depends on or leads to, or "None". -->

## 🔍 Details

<!-- Tick every type that applies, and every part of the repository the change touches. -->

- **Type of change:**
  - [ ] `feat`: new capability
  - [ ] `fix`: bug fix
  - [ ] `test`: tests only
  - [ ] `docs`: documentation
  - [ ] `style`: formatting only, no change in meaning
  - [ ] `refactor`: restructuring with no change in behavior
  - [ ] `perf`: speed or memory
  - [ ] `build` / `ci` / `chore`: environment, automation, housekeeping
  - [ ] `revert`: undoes an earlier change (name the commit under Why)
  - [ ] `notes`: session notes or imported material
  - [ ] ⚠️ **Breaking change** (explain under Additional Notes)

- **Parts affected:**
  - [ ] `content/`: the writing and notes
  - [ ] `docs/`: the repository's documentation and style guides
  - [ ] `tools/`: the repository's development tools
  - [ ] CI, release, or repository configuration, including `.editorconfig`

## ❓ Why

<!--
The problem or need behind the change, with the context a reader needs to understand it. For a bug fix, the root cause: what went wrong, under what conditions, and why. For a new feature, who needs it and what they can't do without it. Don't describe the code yet; the next two sections do that.

Example: The world summary said traders founded the river city, but the character notes written since assume refugees did. The December 17 session decided on refugees. Until the summary says so, anyone catching up from it gets the old story.
-->

## 🛠️ What Changed

<!--
What is different after this pull request, one bullet per file or behavior, saying what that part now does. A reviewer uses this as a map of the diff, so describe results here and leave the mechanics for How It Works.

Example:
- content/session-notes/2026-12-17--21-15-00--river-city-founding.md (new): the record of the session, with the decision and the ideas turned down.
- content/world-summary.md: the founding story rewritten to match, citing the session note.
- content/characters/ferryman.md and content/characters/magistrate.md: their backstories now mention the refugee founding.
- README.md: index entries for the new note and the changed files.
-->

## ⚙️ How It Works

<!--
How the change does what it does, in enough detail for a reviewer to check it against the diff: the approach, the key functions or steps, and how edge cases are handled. Someone who reads this first should be able to predict what the code looks like.

Example: The session note records the discussion and the decision, each labeled with who made it. The summary states only the outcome and links to the note for the reasoning, so the reasoning lives in one place. The character notes change only the sentences that mentioned the founding.
-->

## 🤔 Why This Approach

<!--
The decisions behind the design: what else you considered, why it lost, and what you deliberately left out. This is what stops a later reader from "fixing" a choice that was made on purpose.

Example: Kept the trader version in the session note as an idea turned down, rather than deleting it, so a later session can see why it lost. Left the timeline page alone: it doesn't mention the founding, and reworking it is a separate job.
-->

## 📁 Files Changed

<!--
Every file this pull request adds, changes, deletes, or renames, one per line, with Git's status letter: A added, M modified, D deleted, R renamed. `git diff --name-status origin/main...HEAD` prints this list, after `git fetch origin` (working in a fork, where `origin` is your fork, use `upstream` for the main repository in both commands); for a rename it prints a similarity score and the two paths separated by a tab, such as "R100", which you can write as "R  old/path -> new/path". Keep the list in the code block below so the letters and paths line up, replacing the placeholder line.

Example:
A  content/session-notes/2026-12-17--21-15-00--river-city-founding.md
M  content/world-summary.md
M  content/characters/ferryman.md
M  content/characters/magistrate.md
M  README.md
-->

```text
Replace this line with the list of files.
```

## ✅ Acceptance Criteria

<!--
The conditions that must all be true for this work to be finished, each specific enough that someone else could check it. "It works" isn't a criterion; "to_fixed(0.125, 2) returns "0.13"" is. Tick each one only when it's met.

Example:
- [ ] The summary and every character note agree on who founded the river city.
- [ ] The new session note has an entry in the README index.
-->

- [ ] <!-- Replace with your first criterion, and add one line per criterion. -->

## 🧪 Testing

<!--
Which exact code you tested, so a reviewer knows your results apply to what they're reading:
- Reviewed head SHA: the last commit on your branch (`git rev-parse HEAD`).
- Reviewed base SHA: the commit main points to now, which the pull request merges into: after `git fetch origin`, `git rev-parse origin/main` (`upstream` in place of `origin` when working in a fork), or the base commit GitHub shows for the pull request. (Where your branch started, `git merge-base origin/main HEAD`, is a different commit once main has moved.)
- Tested commit or combined tree SHA: what you ran the checks on, and which kind it is. Usually that's the head commit. If you tested your branch combined with the latest main, give that merge commit's SHA, or its tree's (`git rev-parse HEAD^{tree}` on the merge), and say which. GitHub's own CI runs on a merge it makes itself, so its link covers that.
- CI run link(s): the Actions run for this pull request, once it has run. Don't tick "all checks passed" before it has.
-->

- **Reviewed head SHA:**
- **Reviewed base SHA:**
- **Tested commit or combined tree SHA:**
- **CI run link(s), if any:**

**Checks** (tick only after the command actually ran and passed on the revision identified above; leave a part's checks unticked, and say so, if the change doesn't affect it; during the approved setup phase, name each check that can't run yet and say why; CONTRIBUTING.md, "Running the checks", has the exact commands):

- [ ] `all checks` passed in CI
- [ ] Markdown: `tools/markdown/check_markdown.py` passes, so every tracked Markdown file is unwrapped, has no trailing spaces, and has no broken relative link
- [ ] Repository tools, in `tools/`: Ruff, mypy, and pytest

**Test cases performed:**

<!--
What you actually tested beyond the checks above, how, and what happened, including failures you fixed and tests you skipped. Never list a test that didn't happen.

Example:
- Searched content/ for "traders" to find every mention of the old story: none left outside the session note.
- Read the summary's history section through from the start to check it still flows.
-->

- [ ] <!-- Replace with your first test case, and add one line per case. -->

**Platforms tested:**

- [ ] Windows
- [ ] Linux
- [ ] macOS
- **Language and runtime version(s):** <!-- e.g. Python 3.12.13 and 3.14.2, or "Not applicable" for a change to Markdown only -->

**Validation still needed:**

<!-- What hasn't been tested yet, and why, such as a platform you don't have or a case that needs real data. Write "None" only if that's truly the case. Example: Not run on macOS; CI covers Linux and Windows only. -->

## 🔐 Security and Safety

<!-- Tick each box only after checking it for this revision. If one can't apply, leave it unticked and say why under Additional Notes. -->

- [ ] Every outgoing commit's file changes (including content added and later removed), author, committer, message, and trailers, and this description and its attachments, were checked for secrets, private data, personal email addresses, and private paths.
- [ ] No new runtime dependency, network access, or file access, or it's documented and the maintainer has approved it.
- [ ] No new development dependency, or each one is named with its reason and license, meets the license rules in CONTRIBUTING.md, and its lockfile change was approved.
- [ ] The change keeps every promise in SECURITY.md, and comes with tests showing that misuse is refused where it adds a way to reach something. If it can't affect them, leave this unticked and say so.
- [ ] Workflows keep actions pinned to commit SHAs and permissions read-only unless a job needs more. If no workflow changed, leave this unticked and say so.

## ⚠️ Risks

<!-- What could go wrong after this is merged, how likely it is, and how someone would notice. Write "None known" if so. Example: Low. A chart whose labels relied on the old rounding will show some values one higher in the last digit; that's the intended change, and the changelog says so. -->

## 📎 Additional Notes

<!-- Anything else a reviewer should know: for a breaking change, what users must do; follow-up work; open questions for the maintainer; and why any box above is left unticked. Example: Follow-up: issue #31, large numbers in exponent form. -->

## ✍️ Author Checklist

<!-- Tick each item once you've done it for the revision under review; explain anything left unticked. CONTRIBUTING.md, "Working through a change", says why each matters. -->

- [ ] I read my own diff from top to bottom once, fixed what I found, and then went through this checklist.
- [ ] Every changed file agrees with the decisions it depends on, suggestions are labeled as suggestions, and the README index is up to date.
- [ ] If I changed code or tools:
  - [ ] Every new or changed module, type, function, test, fixture, and helper is documented to STYLE.md's standard, and every docstring still matches its code.
  - [ ] Names say what each value is, constants sit at the right scope, and no existing helper already did what I wrote.
  - [ ] Each new or changed test explains its Arrange, Act, and Assert, and checks expected values worked out independently of the code.
  - [ ] No test was deleted, skipped, or weakened to make it pass.
- [ ] Every check for each part I touched ran on this revision, with no warnings left; any suppression is narrow and explained.
- [ ] Markdown I wrote has one line per paragraph, and lines that must stay separate end with a backslash (`\`), never two spaces, with none on the last line, so unwrap-markdown `--check` makes no unintended joins.
- [ ] The Testing section above reports what actually ran, including failures I fixed and anything I couldn't run.

