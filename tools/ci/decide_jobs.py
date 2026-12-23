r"""Decide which CI language jobs run, and refuse a repository that breaks its contract.

CI's first job runs this script. A language job that doesn't run counts as skipped, and
the ``all checks`` gate passes skipped jobs, so a wrong "skip" here would turn a broken
repository green. The script therefore fails, rather than skips, whenever the repository
contradicts its template answers, or changes them in a way an update must not.

**The answers.** ``.copier-answers.yml`` records the repository's kind, license, and
languages. The workflow was rendered from those answers and passes them on the command
line, and the two must agree, so a workflow left behind by a half-applied update fails.

**The transition.** When the run has a base revision (a pull request's base commit, or
the commit before a push), the answers there are compared with the answers now:

- every language the base had must still be there: languages can only be added;
- the kind and the license must be unchanged; and
- a language whose folder held a project at the base must still hold one, so deleting a
  whole project can't pass as "no project yet".

When the base's answers file is missing or can't be parsed, the newest earlier commit
on the base's first-parent line with usable answers stands in for it, and every
language runs, so a change can't escape these rules by breaking the file first. A base
whose history never had the file is a repository adopting the template, which has
nothing to compare. A manual run, or the first push of a new repository (a push whose
base is all zeros), has no base, so only the checks of the current files apply. Any
other run without a usable base stops the script, rather than passing as a first
push.

**The layout.** Whatever the history:

- a language folder that isn't one of the repository's languages must hold no files;
- a code repository must have no ``content/`` folder;
- a language folder holding more than its placeholder ``README.md`` must hold a complete
  project, so deleting or renaming a manifest fails instead of skipping the checks;
- the repository tools' project must exist; and
- the license can be ``content-reserved`` only in a documentation repository; and
- ``LICENSE`` must be in the format the license answer calls for, because an update
  never rewrites it while the other documents describe the answer: the MIT License's
  whole grant, conditions, and disclaimer under either answer, and the template's
  reservation of ``content/`` exactly when the answer is ``content-reserved``.

What a complete project needs:

- ``python``: ``python/pyproject.toml`` and ``python/uv.lock``.
- ``typescript``: ``typescript/package.json`` and ``typescript/package-lock.json``.
- ``csharp``: ``csharp/global.json``, exactly one solution file (``.sln`` or ``.slnx``)
  directly in ``csharp/``, named with letters, digits, dots, hyphens, and underscores
  only, which every ``dotnet`` command is given, and at least one
  ``packages.lock.json``.
- ``powershell``: ``powershell/PSScriptAnalyzerSettings.psd1`` and at least one Pester
  test, a file ending in ``.Tests.ps1`` under ``powershell/tests/``.

**Which jobs run.** A language's job runs when its project exists and the change touches
a file in its own folder or a shared file: any file outside the language folders that
isn't Markdown. Shared files run every language, because the script can't know which
one reads them. This relies on one rule of the layout, stated in CONTRIBUTING.md: a
project never reads another language's folder, and never reads Markdown outside its own
folder. When the changed files can't be listed (a manual run, or no base), every
language with a project runs.

**What this can't do.** On a pull request, CI runs the pull request's own copy of this
script and of the workflow. The rules above catch mistakes, such as an update run with a
wrong answer; they can't stop a change that edits the script itself. Review covers
that: the maintainer reads every change to ``tools/ci/`` and ``.github/workflows/``.

Only tracked files count, as ``git ls-files`` lists them. The answers file is read with
PyYAML's safe loader; everything else is the standard library and Git.

Usage, from the repository root, as the workflow runs it::

    uv run --locked --no-dev --project tools python tools/ci/decide_jobs.py \
        --kind code --license mit --languages python typescript \
        --event pull_request --base-revision <commit>

The exit status is 0 when the repository is sound, 1 when it breaks a rule above, and 2
when the script can't run: the base revision is missing, malformed, or not in the
checkout, or the checked-out merge commit isn't built on it.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

ALL_LANGUAGES = ("python", "typescript", "csharp", "powershell")
KINDS = ("code", "documentation")
LICENSES = ("mit", "content-reserved")
ANSWERS_FILE = ".copier-answers.yml"
LICENSE_FILE = "LICENSE"
# The MIT License's grant, conditions, and disclaimer, which LICENSE must hold whole
# under either answer. Compared with case and line breaks normalized, so a file wrapped
# differently still matches; a single phrase from it doesn't.
MIT_LICENSE_BODY = (
    "Permission is hereby granted, free of charge, to any person obtaining a copy of "
    'this software and associated documentation files (the "Software"), to deal in '
    "the Software without restriction, including without limitation the rights to "
    "use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of "
    "the Software, and to permit persons to whom the Software is furnished to do so, "
    "subject to the following conditions: The above copyright notice and this "
    "permission notice shall be included in all copies or substantial portions of the "
    'Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS '
    "OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, "
    "FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE "
    "AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, "
    "WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN "
    "CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE."
)
# The sentences that make the template's content-reserved format: content/ is
# reserved, and the MIT License doesn't reach it. A file under the mit answer must
# hold neither; one under content-reserved must hold both. A copyright line saying
# "All rights reserved" on its own is ordinary in an MIT file and says nothing either
# way.
RESERVED_SCOPE_SENTENCES = (
    "no license is granted to copy, modify, publish, or distribute the material in "
    "content/",
    "the mit license below does not apply to it",
)
# The files a language folder may hold before its project exists.
PLACEHOLDER_FILE_NAMES = frozenset({"README.md", ".gitkeep"})
TOOLS_PROJECT_FILES = ("tools/pyproject.toml", "tools/uv.lock")
# A solution file name that is safe on every system and can't be read as an option.
PORTABLE_SOLUTION_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*\Z")
# Git writes a missing commit, such as the one "before" a first push, as all zeros.
# A commit SHA as GitHub sends it: SHA-1, or SHA-256 in a repository that uses it.
FULL_SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
# What GitHub sends as a push's "before" when the branch didn't exist: a first push.
ALL_ZEROS = re.compile(r"(?:0{40}|0{64})\Z")
# "git rev-list --parents" prints a merge commit as itself and its two parents.
MERGE_COMMIT_LINE_WORDS = 3
EXIT_CONTRACT_BROKEN = 1
EXIT_CANNOT_RUN = 2


class AnswersError(Exception):
    """The answers file can't be read as the template's answers."""


@dataclass(frozen=True)
class Answers:
    """The template answers this script checks.

    Attributes:
        kind: ``code`` or ``documentation``.
        license: ``mit`` or ``content-reserved``.
        languages: The repository's languages, in the order recorded.

    """

    kind: str
    license: str
    languages: tuple[str, ...]


@dataclass(frozen=True)
class Decision:
    """What CI should run, and every problem found in the layout.

    Attributes:
        jobs_to_run: For each language in ``ALL_LANGUAGES``, whether its job runs.
        csharp_solution: The C# solution's file name, when the C# project exists;
            otherwise an empty string.
        errors: One message per problem, each saying what's wrong and how to fix it.

    """

    jobs_to_run: dict[str, bool]
    csharp_solution: str
    errors: list[str]


class UniqueKeyLoader(yaml.SafeLoader):
    """PyYAML's safe loader, refusing a mapping that repeats a key.

    Copier never writes a key twice. A repeated one means a hand edit, and plain YAML
    would silently keep the last value, so it's refused instead.
    """

    def construct_mapping(
        self, node: yaml.MappingNode, deep: bool = False
    ) -> dict[Any, Any]:
        """Build a mapping, refusing a key that appears twice.

        Args:
            node: The mapping node.
            deep: Whether to build nested values at once, as PyYAML's own does.

        Returns:
            The mapping.

        Raises:
            yaml.constructor.ConstructorError: If a key appears twice.

        """
        seen_keys: set[Any] = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in seen_keys:
                message = f"the key {key!r} appears twice"
                raise yaml.constructor.ConstructorError(
                    None, None, message, key_node.start_mark
                )
            seen_keys.add(key)
        return super().construct_mapping(node, deep=deep)


def parse_answers(answers_text: str) -> Answers:
    """Read the kind, license, and languages from an answers file's text.

    Args:
        answers_text: The contents of ``.copier-answers.yml``.

    Returns:
        The three answers this script checks.

    Raises:
        AnswersError: If the text isn't a YAML mapping, repeats a key, an answer is
            missing or isn't one of the template's choices, a language is listed
            twice, or the license can't go with the kind.

    """
    try:
        loaded = yaml.load(answers_text, Loader=UniqueKeyLoader)  # noqa: S506
    except yaml.YAMLError as yaml_error:
        message = f"it isn't valid YAML: {yaml_error}"
        raise AnswersError(message) from yaml_error
    if not isinstance(loaded, dict):
        message = "it doesn't hold the template's answers"
        raise AnswersError(message)
    kind = loaded.get("repo_kind")
    license_answer = loaded.get("license")
    languages = loaded.get("languages")
    if kind not in KINDS:
        message = f"repo_kind is {kind!r}, not one of {', '.join(KINDS)}"
        raise AnswersError(message)
    if license_answer not in LICENSES:
        message = f"license is {license_answer!r}, not one of {', '.join(LICENSES)}"
        raise AnswersError(message)
    if not isinstance(languages, list) or not all(
        language in ALL_LANGUAGES for language in languages
    ):
        message = (
            f"languages is {languages!r}, not a list drawn from "
            f"{', '.join(ALL_LANGUAGES)}"
        )
        raise AnswersError(message)
    if len(set(languages)) != len(languages):
        message = f"languages is {languages!r}, which names a language twice"
        raise AnswersError(message)
    if license_answer == "content-reserved" and kind != "documentation":
        message = (
            "license is content-reserved, which only a documentation repository can "
            f"choose, but repo_kind is {kind}"
        )
        raise AnswersError(message)
    return Answers(kind, license_answer, tuple(languages))


def workflow_mismatch_errors(answers: Answers, workflow: Answers) -> list[str]:
    """Compare the recorded answers with the ones the workflow was rendered from.

    Args:
        answers: The answers in ``.copier-answers.yml``.
        workflow: The answers the workflow passed on the command line.

    Returns:
        One error per answer that differs; languages are compared as sets.

    """
    errors: list[str] = []
    advice = (
        "the workflow and the answers file must come from the same copier update; "
        "run the update again and commit everything it changes."
    )
    if answers.kind != workflow.kind:
        errors.append(
            f"{ANSWERS_FILE} says the kind is {answers.kind}, but ci.yml was rendered "
            f"for {workflow.kind}: {advice}"
        )
    if answers.license != workflow.license:
        errors.append(
            f"{ANSWERS_FILE} says the license is {answers.license}, but ci.yml was "
            f"rendered for {workflow.license}: {advice}"
        )
    if set(answers.languages) != set(workflow.languages):
        errors.append(
            f"{ANSWERS_FILE} lists the languages {list(answers.languages)}, but "
            f"ci.yml was rendered for {list(workflow.languages)}: {advice}"
        )
    return errors


def files_under(tracked_files: Iterable[str], folder: str) -> list[str]:
    """Return the tracked files inside a top-level folder, at any depth.

    Args:
        tracked_files: Tracked paths relative to the repository root.
        folder: A top-level folder name, such as ``python``.

    Returns:
        The paths that start with ``folder/``.

    """
    prefix = f"{folder}/"
    return [path for path in tracked_files if path.startswith(prefix)]


def is_placeholder(path: str, folder: str) -> bool:
    """Say whether a path is one a folder may hold before its project exists.

    Only a placeholder directly in the folder counts: a README deeper down is part of
    a project.

    Args:
        path: A tracked path inside ``folder``.
        folder: The top-level folder.

    Returns:
        True for ``folder/README.md`` or ``folder/.gitkeep``.

    """
    posix_path = PurePosixPath(path)
    return posix_path.parent == PurePosixPath(folder) and (
        posix_path.name in PLACEHOLDER_FILE_NAMES
    )


def project_files(tracked_files: Iterable[str], language: str) -> list[str]:
    """Return a language folder's files other than its placeholders.

    Args:
        tracked_files: Tracked paths relative to the repository root.
        language: One of ``ALL_LANGUAGES``.

    Returns:
        The files that make the folder a project; empty for a placeholder-only folder.

    """
    return [
        path
        for path in files_under(tracked_files, language)
        if not is_placeholder(path, language)
    ]


def transition_errors(
    base_answers: Answers,
    answers: Answers,
    base_files: Sequence[str],
    tracked_files: Sequence[str],
) -> list[str]:
    """Check that the change from the base revision is one an update may make.

    Args:
        base_answers: The answers at the base revision.
        answers: The answers now.
        base_files: Every tracked path at the base revision.
        tracked_files: Every tracked path now.

    Returns:
        One error for each removed language, a changed kind, a changed license, and
        each language whose whole project was removed.

    """
    errors: list[str] = []
    migration = (
        "That's a migration to plan with the maintainer, not an ordinary update "
        "(see CONTRIBUTING.md, Adding a language)."
    )
    removed_languages = [
        language
        for language in base_answers.languages
        if language not in answers.languages
    ]
    if removed_languages:
        errors.append(
            f"{ANSWERS_FILE} no longer lists {', '.join(removed_languages)}. Languages "
            f"can only be added: put every earlier language back in the answer. "
            f"{migration}"
        )
    if answers.kind != base_answers.kind:
        errors.append(
            f"The kind changed from {base_answers.kind} to {answers.kind}. A "
            f"repository's kind is fixed when it's made. {migration}"
        )
    if answers.license != base_answers.license:
        errors.append(
            f"The license answer changed from {base_answers.license} to "
            f"{answers.license}. A license is never changed by an update: LICENSE and "
            "the README would no longer match the answer, and rights already granted "
            f"can't be taken back. {migration}"
        )
    errors.extend(
        f"{language}/ held a project before this change and holds none now, so its "
        "checks would be skipped. Removing a whole project is a migration to plan "
        "with the maintainer."
        for language in base_answers.languages
        if project_files(base_files, language)
        and not project_files(tracked_files, language)
    )
    return errors


def missing_project_files(
    language: str, language_files: Sequence[str]
) -> tuple[list[str], str]:
    """Find what a language's project lacks, once its folder holds real files.

    Args:
        language: One of ``ALL_LANGUAGES``.
        language_files: Every tracked file in the language's folder.

    Returns:
        The descriptions of what's missing, empty when the project is complete; and,
        for C#, the solution's file name when there's exactly one, well named,
        otherwise an empty string.

    """
    present = set(language_files)
    missing: list[str] = []
    solution = ""
    if language == "python":
        missing = [
            path
            for path in ("python/pyproject.toml", "python/uv.lock")
            if path not in present
        ]
    elif language == "typescript":
        missing = [
            path
            for path in ("typescript/package.json", "typescript/package-lock.json")
            if path not in present
        ]
    elif language == "csharp":
        if "csharp/global.json" not in present:
            missing.append("csharp/global.json")
        root_solutions = [
            PurePosixPath(path).name
            for path in language_files
            if PurePosixPath(path).parent == PurePosixPath("csharp")
            and PurePosixPath(path).suffix in {".sln", ".slnx"}
        ]
        if not root_solutions:
            missing.append("one solution file (.sln or .slnx) directly in csharp/")
        elif len(root_solutions) > 1:
            missing.append(
                "exactly one solution file directly in csharp/ (found "
                + ", ".join(sorted(root_solutions))
                + ")"
            )
        elif not PORTABLE_SOLUTION_NAME.match(root_solutions[0]):
            missing.append(
                "a solution file named with letters, digits, dots, hyphens, and "
                f"underscores only (found {root_solutions[0]!r})"
            )
        else:
            solution = root_solutions[0]
        if not any(
            PurePosixPath(path).name == "packages.lock.json" for path in language_files
        ):
            missing.append("a packages.lock.json (set RestorePackagesWithLockFile)")
    elif language == "powershell":
        if "powershell/PSScriptAnalyzerSettings.psd1" not in present:
            missing.append("powershell/PSScriptAnalyzerSettings.psd1")
        if not any(
            path.startswith("powershell/tests/") and path.endswith(".Tests.ps1")
            for path in language_files
        ):
            missing.append("a Pester test file, powershell/tests/**/*.Tests.ps1")
    return missing, solution


def is_shared(path: str) -> bool:
    """Say whether a changed file could affect every language's checks.

    Args:
        path: A changed path relative to the repository root.

    Returns:
        True for a file outside every language folder that isn't Markdown, such as
        shared test data, ``.gitattributes``, or a file in ``docs/`` or ``content/``
        that code might read.

    """
    posix_path = PurePosixPath(path)
    if posix_path.parts[0] in ALL_LANGUAGES:
        return False
    return posix_path.suffix.lower() != ".md"


def decide(
    tracked_files: Sequence[str],
    repository_kind: str,
    languages: Sequence[str],
    changed_files: Sequence[str] | None,
) -> Decision:
    """Check the layout against the answers, and decide which language jobs run.

    Args:
        tracked_files: Every tracked path, relative to the repository root.
        repository_kind: ``code`` or ``documentation``, from the template answers.
        languages: The repository's languages, from the template answers.
        changed_files: The paths the change touched, or None when they can't be
            listed, which runs every language whose project exists.

    Returns:
        The jobs to run, the C# solution, and every layout error found.

    """
    errors: list[str] = []
    jobs_to_run = dict.fromkeys(ALL_LANGUAGES, False)
    csharp_solution = ""
    errors.extend(
        f"{path} is missing: the repository tools are needed by every repository."
        for path in TOOLS_PROJECT_FILES
        if path not in tracked_files
    )
    if repository_kind == "code" and files_under(tracked_files, "content"):
        errors.append(
            "content/ holds files, but this is a code repository. A repository's "
            "kind is fixed when it's made; move the files, or ask the maintainer."
        )
    for language in ALL_LANGUAGES:
        language_files = files_under(tracked_files, language)
        if language not in languages:
            if language_files:
                errors.append(
                    f"{language}/ holds files, but {language} isn't one of this "
                    f"repository's languages in {ANSWERS_FILE}, so nothing checks "
                    "them. Languages can only be added: run copier update with "
                    f"{language} included (see CONTRIBUTING.md, Adding a language)."
                )
            continue
        if not project_files(tracked_files, language):
            continue
        missing, solution = missing_project_files(language, language_files)
        if missing:
            errors.append(
                f"{language}/ holds a project, but it's missing "
                + "; ".join(missing)
                + f". docs/style/{language}.md says what a project needs."
            )
            continue
        if language == "csharp":
            csharp_solution = solution
        jobs_to_run[language] = changed_files is None or any(
            path.startswith(f"{language}/") or is_shared(path) for path in changed_files
        )
    return Decision(jobs_to_run, csharp_solution, errors)


def normalized(text: str) -> str:
    """Lowercase a text and collapse every run of whitespace to one space.

    Args:
        text: Any text.

    Returns:
        The text, ready to compare without regard to case or line wrapping.

    """
    return " ".join(text.lower().split())


def license_errors(answers: Answers, license_text: str | None) -> list[str]:
    """Check that ``LICENSE`` is in the format the license answer calls for.

    An update never rewrites ``LICENSE``, and adopting the template keeps the one a
    repository already has, while CONTRIBUTING.md and the README describe the answer.
    This catches the two drifting apart, in either direction. It recognizes the two
    formats the template writes; it's a consistency check, not a reading of the terms,
    which the maintainer still reviews on adoption and on any change.

    Args:
        answers: The answers now.
        license_text: The contents of ``LICENSE``, or None when it isn't tracked.

    Returns:
        An error when ``LICENSE`` is missing; when it lacks the MIT License's whole
        grant, conditions, and disclaimer, which both formats carry; when the answer
        is ``mit`` and the file reserves ``content/``; or when the answer is
        ``content-reserved`` and the file doesn't. Otherwise nothing.

    """
    if license_text is None:
        return [
            f"{LICENSE_FILE} is missing. Restore it: the README and CONTRIBUTING.md "
            "point to it, and it must agree with the license answer."
        ]
    text = normalized(license_text)
    errors: list[str] = []
    if normalized(MIT_LICENSE_BODY) not in text:
        errors.append(
            f"{LICENSE_FILE} doesn't hold the MIT License's whole grant, conditions, "
            f"and disclaimer, which the license answer, {answers.license}, puts "
            + (
                "everything outside content/"
                if answers.license == "content-reserved"
                else "the repository's own material"
            )
            + " under. The maintainer must make the two agree."
        )
    scope_sentences_present = [
        sentence for sentence in RESERVED_SCOPE_SENTENCES if sentence in text
    ]
    if answers.license == "mit" and scope_sentences_present:
        errors.append(
            f"{LICENSE_FILE} reserves the writing in content/, but the license answer "
            "is mit, so CONTRIBUTING.md and the README tell contributors everything is "
            "under the MIT License. The maintainer must make the two agree; an answer "
            "is never changed by an update."
        )
    if answers.license == "content-reserved" and len(scope_sentences_present) < len(
        RESERVED_SCOPE_SENTENCES
    ):
        errors.append(
            f"{LICENSE_FILE} doesn't reserve the writing in content/ and exclude it "
            "from the MIT License, as the license answer, content-reserved, says it "
            "does. The maintainer must make the two agree."
        )
    return errors


def run_git(
    repository_root: Path, *arguments: str
) -> subprocess.CompletedProcess[bytes]:
    """Run a Git command and capture its output, without raising on failure.

    Args:
        repository_root: The repository's top-level folder.
        *arguments: The Git subcommand and its arguments, as a fixed list, never a
            shell string, so nothing in a path can be run as a command.

    Returns:
        The finished process.

    """
    return subprocess.run(  # noqa: S603
        ["git", *arguments],  # noqa: S607
        cwd=repository_root,
        capture_output=True,
        check=False,
    )


def git_paths(repository_root: Path, *arguments: str) -> list[str]:
    """Run a Git command that prints NUL-separated paths, and return them.

    Args:
        repository_root: The repository's top-level folder.
        *arguments: The Git subcommand and its arguments.

    Returns:
        The paths, relative to the repository root.

    Raises:
        subprocess.CalledProcessError: If Git fails.

    """
    completed_process = run_git(repository_root, *arguments)
    completed_process.check_returncode()
    return [
        path.decode("utf-8") for path in completed_process.stdout.split(b"\0") if path
    ]


class RevisionReadError(Exception):
    """A file exists at a revision, but Git couldn't read it."""


def file_at_revision(repository_root: Path, revision: str, path: str) -> str | None:
    """Read a file's text as it was at a revision.

    Args:
        repository_root: The repository's top-level folder.
        revision: A commit.
        path: The file's path, relative to the repository root.

    Returns:
        The text, or None when the revision's tree has no such file.

    Raises:
        RevisionReadError: If the tree has the file but Git can't read it, so its
            absence can't be assumed.

    """
    listing = run_git(repository_root, "ls-tree", "--name-only", revision, "--", path)
    if listing.returncode != 0:
        message = f"Git couldn't list {path} at {revision}"
        raise RevisionReadError(message)
    if not listing.stdout.strip():
        return None
    completed_process = run_git(repository_root, "show", f"{revision}:{path}")
    if completed_process.returncode != 0:
        message = f"Git couldn't read {path} at {revision}"
        raise RevisionReadError(message)
    return completed_process.stdout.decode("utf-8")


def last_usable_answers(
    repository_root: Path, base_revision: str
) -> tuple[str, Answers] | None:
    """Find the newest commit on the base's first-parent line with usable answers.

    Used only when the base's own answers file is missing or can't be parsed, so a
    change can't escape the comparison by damaging or deleting the file first.

    Args:
        repository_root: The repository's top-level folder.
        base_revision: The base commit.

    Returns:
        That commit and its answers, or None when no commit before the base ever had
        an answers file, which makes this change an adoption.

    Raises:
        AnswersError: If earlier commits had an answers file, but none can be parsed.

    """
    history = run_git(
        repository_root,
        "log",
        "--first-parent",
        "--format=%H",
        base_revision,
        "--",
        ANSWERS_FILE,
    )
    history.check_returncode()
    commits = history.stdout.decode("utf-8").split()
    for commit in commits:
        answers_text = file_at_revision(repository_root, commit, ANSWERS_FILE)
        if answers_text is None:
            continue
        try:
            return commit, parse_answers(answers_text)
        except AnswersError:
            continue
    if commits:
        message = (
            f"no commit before this change has a usable {ANSWERS_FILE}, so there's "
            "nothing to check this change against"
        )
        raise AnswersError(message)
    return None


def base_comparison_errors(
    repository_root: Path,
    base_revision: str,
    answers: Answers | None,
    tracked_files: Sequence[str],
) -> tuple[list[str], bool]:
    """Compare the answers and projects now with the base's, or the last usable ones.

    The base's own answers are used when they can be. When the base's file is missing
    or damaged, the newest earlier commit on its first-parent line with usable answers
    is the baseline instead, so a change can't escape the rules by breaking the file
    first. A base whose history never had the file is an adoption, with nothing to
    compare.

    Args:
        repository_root: The repository's top-level folder.
        base_revision: The base commit.
        answers: The answers now, or None when they can't be read (already an error).
        tracked_files: Every tracked path now.

    Returns:
        The transition errors, or one error when there's history but no usable
        baseline in it; and whether an earlier commit stood in for the base, in which
        case every language should run.

    """
    if answers is None:
        return [], False
    baseline_revision = base_revision
    base_answers_text = file_at_revision(repository_root, base_revision, ANSWERS_FILE)
    base_answers: Answers | None = None
    if base_answers_text is not None:
        try:
            base_answers = parse_answers(base_answers_text)
        except AnswersError:
            base_answers = None
    if base_answers is None:
        try:
            found = last_usable_answers(repository_root, base_revision)
        except AnswersError as answers_error:
            return [
                f"There's no usable baseline to check this change against: "
                f"{answers_error}. The maintainer must plan a reviewed recovery."
            ], True
        if found is None:
            print(f"The base's history has no {ANSWERS_FILE}: adopting the template.")
            return [], False
        baseline_revision, base_answers = found
        print(f"Using the answers at {baseline_revision} as the baseline.")
    base_files = git_paths(
        repository_root, "ls-tree", "-r", "--name-only", "-z", baseline_revision
    )
    return (
        transition_errors(base_answers, answers, base_files, tracked_files),
        baseline_revision != base_revision,
    )


def build_argument_parser() -> argparse.ArgumentParser:
    """Describe the command line.

    Returns:
        The parser for the answers the workflow was rendered from, the event, and the
        base revision.

    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--kind", required=True, choices=KINDS)
    parser.add_argument("--license", required=True, choices=LICENSES)
    parser.add_argument(
        "--languages",
        nargs="*",
        default=[],
        choices=ALL_LANGUAGES,
        help="the languages the workflow was rendered for",
    )
    parser.add_argument(
        "--event",
        required=True,
        choices=["pull_request", "push", "workflow_dispatch"],
        help="what started the run; a workflow_dispatch run has no base to compare",
    )
    parser.add_argument(
        "--base-revision",
        default="",
        help=(
            "the commit to compare with: a pull request's base, or the commit before "
            "a push; empty or all zeros when there is none"
        ),
    )
    return parser


def main(argument_list: Sequence[str] | None = None) -> int:
    """Run every check and the decision, and write the result for GitHub Actions.

    Prints each decision and each error. When the ``GITHUB_OUTPUT`` environment
    variable names a file, as it does in a workflow step, appends ``<language>=true``
    or ``false`` for every language and ``csharp_solution=<name>`` to it.

    Args:
        argument_list: The arguments, or None to read ``sys.argv``.

    Returns:
        0 when the repository is sound, 1 when it breaks a rule, 2 when the script
        can't run.

    """
    arguments = build_argument_parser().parse_args(argument_list)
    repository_root = Path.cwd()
    workflow = Answers(arguments.kind, arguments.license, tuple(arguments.languages))
    tracked_files = git_paths(repository_root, "ls-files", "-z", "--cached")
    errors: list[str] = []

    answers: Answers | None = None
    if ANSWERS_FILE not in tracked_files:
        errors.append(
            f"{ANSWERS_FILE} is missing: it records the template version and answers, "
            "and must be committed."
        )
    else:
        answers_text = (repository_root / ANSWERS_FILE).read_text(encoding="utf-8")
        try:
            answers = parse_answers(answers_text)
        except AnswersError as answers_error:
            errors.append(f"{ANSWERS_FILE} can't be used: {answers_error}.")
    if answers is not None:
        errors.extend(workflow_mismatch_errors(answers, workflow))
        license_text = (
            (repository_root / LICENSE_FILE).read_text(encoding="utf-8")
            if LICENSE_FILE in tracked_files
            else None
        )
        errors.extend(license_errors(answers, license_text))

    changed_files: list[str] | None = None
    base_revision = arguments.base_revision
    if arguments.event == "workflow_dispatch":
        print("A manual run: every language with a project runs; no base to compare.")
    elif arguments.event == "push" and ALL_ZEROS.match(base_revision):
        print("A first push: every language with a project runs; no base to compare.")
    elif not FULL_SHA.match(base_revision):
        print(
            f"::error::A {arguments.event} run needs the base commit's full SHA, but "
            f"got {base_revision!r}. Only a first push has no base. Check how the "
            "workflow passes --base-revision."
        )
        return EXIT_CANNOT_RUN
    else:
        if (
            run_git(
                repository_root, "cat-file", "-e", base_revision + "^{commit}"
            ).returncode
            != 0
        ):
            print(
                f"::error::The base commit {base_revision} isn't available in this "
                "checkout, though it fetches the full history. That happens after a "
                "history rewrite, such as a force push, which the main branch's "
                "ruleset should prevent. Don't treat this as a first push: ask the "
                "maintainer, who can restore the commit or plan a reviewed recovery."
            )
            return EXIT_CANNOT_RUN
        head_and_parents = (
            run_git(repository_root, "rev-list", "--parents", "-n1", "HEAD")
            .stdout.decode("utf-8")
            .split()
        )
        if (
            arguments.event == "pull_request"
            and len(head_and_parents) == MERGE_COMMIT_LINE_WORDS
            and head_and_parents[1] != base_revision
        ):
            print(
                "::error::The checked-out merge commit isn't built on this run's base "
                f"commit, {base_revision}, so the comparison would be wrong. Start a "
                "new pull request run, by pushing to the branch or closing and "
                "reopening the pull request; re-running this one reuses the old "
                "commits."
            )
            return EXIT_CANNOT_RUN
        changed_files = git_paths(
            repository_root,
            "diff",
            "--cached",
            "--name-only",
            "--no-renames",
            "-z",
            base_revision,
        )
        print(f"Compared with {base_revision}: {len(changed_files)} file(s) changed.")
        try:
            comparison_errors, recovering = base_comparison_errors(
                repository_root, base_revision, answers, tracked_files
            )
        except RevisionReadError as read_error:
            print(f"::error::{read_error}, so the change can't be checked.")
            return EXIT_CANNOT_RUN
        errors.extend(comparison_errors)
        if recovering:
            print(
                f"::warning::The base's {ANSWERS_FILE} is missing or damaged, so this "
                "change was compared with the last usable one before it, and every "
                "language with a project runs."
            )
            changed_files = None

    decision = decide(
        tracked_files, workflow.kind, list(workflow.languages), changed_files
    )
    errors.extend(decision.errors)
    for language in workflow.languages:
        language_files = files_under(tracked_files, language)
        if decision.jobs_to_run[language]:
            print(f"{language}: runs")
        elif not project_files(tracked_files, language):
            print(f"{language}: skipped, because {language}/ holds no project yet")
        elif missing_project_files(language, language_files)[0]:
            print(f"{language}: not run, because its project is incomplete")
        else:
            print(f"{language}: skipped, because this change doesn't affect it")
    for error in errors:
        print(f"::error::{error}")
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with Path(output_path).open("a", encoding="utf-8") as output_file:
            for language, runs in decision.jobs_to_run.items():
                output_file.write(f"{language}={'true' if runs else 'false'}\n")
            output_file.write(f"csharp_solution={decision.csharp_solution}\n")
    return EXIT_CONTRACT_BROKEN if errors else 0


if __name__ == "__main__":
    sys.exit(main())
