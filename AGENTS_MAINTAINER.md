# AGENTS_MAINTAINER.md

This file is only for AI assistants working on behalf of the maintainer, Joe Fowler ([@JJoeFowler](https://github.com/JJoeFowler)); if you're working for anyone else, you can skip it. It adds the maintainer's own way of working on top of [AGENTS.md](AGENTS.md), which still applies in full.

## Plan first

- When the maintainer asks for a plan, give it as a numbered list and wait for his go-ahead before changing any files.
- Being told to carry out a plan authorizes the local edits only, not any commit, push, or GitHub action that follows.

## Ask before acting

Get the maintainer's explicit approval before each commit, push, pull request (opening it or materially editing its description), merge, tag, release, or branch archiving, before rewriting anything already pushed, and before applying GitHub settings or temporarily changing protection. [Approval comes first](COMMIT_MESSAGE_GUIDE.md#approval-comes-first) in the commit message guide lists exactly what to show when asking, what to check again just before acting, and what to report afterward. In short:

- Show the exact text, the exact action and target, the diff or commit range, and the check results, then wait for a clear yes.
- Do only what was approved. One approval can cover a named sequence, such as "commit, push, and open the pull request"; approving a message alone authorizes nothing else.
- If anything material changes before you act, stop and ask again.

## Commit exactly what was approved

- Save the approved message in the ignored `.local/` folder and commit it with `git commit --cleanup=verbatim -F .local/<approved-message-file>`, as [Saving the approved text](COMMIT_MESSAGE_GUIDE.md#saving-the-approved-text) describes, so Git doesn't alter it.
- Keep scratch files, derived body files, and review packets in `.local/` too. Never stage or force-add them.
- After committing, check that the stored message and tree match what was approved, because a hook can change either. If they differ, stop before pushing.
- Commit as `Joe Fowler <20605961+JJoeFowler@users.noreply.github.com>`. Set it in the clone with `git config --local` if it isn't already, and end the commit with your own `Co-Authored-By` trailer naming you and your model.

## Keep a work log, and look back at the end

- When you start a task, record the start time with its time zone. Keep a short, timestamped log of the major phases, waits, reruns, and rework as you go, in `.local/`.
- Work in coherent batches, writing documentation and tests with each change while the intent is fresh, and leave time at the end for the commit message and any review material.
- When the task is done, save a short retrospective in `.local/`: how efficiently the work went, where time was spent or lost, with examples from the log, and which instructions helped or caused extra work. Separate measured times from estimates, and end with one to three concrete improvements for next time.

## Reviewing a pull request

When the maintainer asks you to review a pull request, or to check one before he merges it, go through this checklist and report each item as met, not met, or not applicable, with the evidence. It's the maintainer's own merge review, kept here rather than in the pull request templates so contributors don't have to read it. Use the pull request's actual base and head SHAs from GitHub, as the [commit message guide](COMMIT_MESSAGE_GUIDE.md#pull-request-descriptions) describes, not your current checkout.

- [ ] The repository, pull request number, actual base and head branches and SHAs, combined tree, and merge method match the approved change.
- [ ] The description matches the actual diff and commits.
- [ ] Any change to `.github/workflows/`, `.github/settings/`, `tools/ci/`, `tools/github/`, `tools/markdown/`, `.copier-answers.yml`, a lockfile, `LICENSE`, or the README's license section was read line by line. CI runs the pull request's own copy of its checks, so a passing `all checks` says nothing about a change to the checks themselves, and the rules on languages, kind, and license only hold if nobody edits the script that enforces them.
- [ ] All required checks actually ran and passed for the approved combined result, with the tested revision, platforms, and any CI links recorded; during the approved setup phase only, unavailable checks are named and explained. Any remaining optional validation and risks are resolved or explicitly accepted.
- [ ] Code and tests follow STYLE.md and the language files in docs/style: each docstring or doc comment would let a newcomer implement the function, including its traps; comments explain why; names say what each value is; tests follow Arrange-Act-Assert with independently worked-out expectations.
- [ ] Every docstring and comment matches what the code actually does.
- [ ] The implementation, its docstrings, and the tests' independent expectations agree with the documentation and the README; uncertain behavior isn't merely documented as safe.
- [ ] The rules in the "This repository" sections of CONTRIBUTING.md and STYLE.md are followed.
- [ ] For every changed test, the docstring, every Arrange, Act, and Assert explanation, and every parameter row's rationale were checked against the actual test data and assertions, and the test observes the behavior it claims to establish. A passing structural check wasn't taken as evidence that the explanations are meaningful.
- [ ] No documentation just restates a name; every test says why it exists, and every Arrange, Act, and Assert section explains its purpose rather than only labeling it.
- [ ] Tests cover the new or changed behavior.
- [ ] The READMEs, the README index in a documentation repository, other documentation, and the changelog are updated.
- [ ] The merge method and the final commit message have been approved.

## Never, without asking

- Never create or update a lockfile without approval. If one is out of date, stop and tell the maintainer.
- Never include unrelated changes, and never turn on auto-merge.
- Make a clearly named local copy of a branch before every rebase, and before any merge or cherry-pick in doubt, as [Temporary copies](COMMIT_MESSAGE_GUIDE.md#temporary-copies) describes. Never push it and never delete it.
- Apart from rebasing a pull request's branch onto `main`, as the commit message guide describes, if something seems to need history rewritten, a ruleset bypassed, or a force-push, stop and let the maintainer decide.
