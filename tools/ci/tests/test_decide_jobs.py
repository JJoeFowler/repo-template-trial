"""Tests for CI's decision of which language jobs run, and its contract checks.

A language job that doesn't run is skipped, and the ``all checks`` gate passes skipped
jobs, so every way this script can wrongly say "skip" is a way for a broken repository
to go green. These tests pin down the cases the template promises. For the layout: a
placeholder folder skips, a real project runs when its files or a shared file change,
a project missing its manifest or lockfile fails, a dropped language's leftover files
fail, a code repository with ``content/`` fails, and a missing tools project fails.
For the answers: they must match the workflow, and against a base revision a language
can't be removed, the kind and license can't change, and a whole project can't vanish,
including the cases no check of the final layout alone can see.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

# The tool is a standalone script, not an installed package, so the tests load it from
# its file, the same way it runs.
TOOL_PATH = Path(__file__).resolve().parents[1] / "decide_jobs.py"
_SPECIFICATION = importlib.util.spec_from_file_location("decide_jobs", TOOL_PATH)
if _SPECIFICATION is None or _SPECIFICATION.loader is None:
    raise ImportError(name=TOOL_PATH.stem, path=str(TOOL_PATH))
decide_jobs = importlib.util.module_from_spec(_SPECIFICATION)
sys.modules["decide_jobs"] = decide_jobs
_SPECIFICATION.loader.exec_module(decide_jobs)

# Every repository has its tools project; the cases below add to this.
TOOLS = ["tools/pyproject.toml", "tools/uv.lock"]
PYTHON_PROJECT = [
    "python/README.md",
    "python/pyproject.toml",
    "python/uv.lock",
    "python/src/example/__init__.py",
]
CSHARP_PROJECT = [
    "csharp/README.md",
    "csharp/global.json",
    "csharp/Example.slnx",
    "csharp/src/Example/Example.csproj",
    "csharp/src/Example/packages.lock.json",
]
POWERSHELL_PROJECT = [
    "powershell/README.md",
    "powershell/PSScriptAnalyzerSettings.psd1",
    "powershell/src/Example.psm1",
    "powershell/tests/Example.Tests.ps1",
]


def test_placeholder_folder_skips_its_job_without_error() -> None:
    """A chosen language whose folder holds only its README has no project yet.

    This is every new repository's state, so it must pass, not fail, and its job
    must not run, since there is nothing to check.
    """
    # Arrange: a Python repository whose folder holds only the placeholder.
    tracked_files = [*TOOLS, "python/README.md"]

    # Act: decide for a change to the README.
    decision = decide_jobs.decide(
        tracked_files, "code", ["python"], ["python/README.md"]
    )

    # Assert: no error, and the Python job is skipped.
    assert decision.errors == []
    assert decision.jobs_to_run["python"] is False


@pytest.mark.parametrize(
    ("changed_path", "expected_to_run"),
    [
        pytest.param("python/src/example/__init__.py", True, id="own-folder"),
        pytest.param("cases/shared-data.json", True, id="shared-data"),
        pytest.param(".gitattributes", True, id="repository-setting"),
        pytest.param("docs/examples/data.json", True, id="docs-data"),
        pytest.param("content/maps/world.png", True, id="content-asset"),
        pytest.param("python/README.md", True, id="own-readme"),
        pytest.param("README.md", False, id="root-markdown"),
        pytest.param("docs/style/python.md", False, id="docs-markdown"),
        pytest.param("typescript/src/index.ts", False, id="other-language"),
    ],
)
def test_real_project_runs_for_its_own_and_shared_changes_only(
    changed_path: str, expected_to_run: bool
) -> None:
    """A project's job runs for changes that could affect it, and only those.

    Any file outside the language folders that isn't Markdown, such as test data two
    packages read or a data file in docs/, runs every language, because the script
    can't tell which one reads it. Markdown outside the language folders is prose,
    and another language's folder isn't this one's: the layout rule in
    CONTRIBUTING.md says a project never reads either.
    """
    # Arrange: a complete Python project beside a TypeScript placeholder.
    tracked_files = [*TOOLS, *PYTHON_PROJECT, "typescript/README.md"]

    # Act: decide for a change to one path.
    decision = decide_jobs.decide(
        tracked_files, "code", ["python", "typescript"], [changed_path]
    )

    # Assert: no error, and Python runs exactly when the path could affect it.
    assert decision.errors == []
    assert decision.jobs_to_run["python"] is expected_to_run


def test_manual_run_runs_every_language_with_a_project() -> None:
    """A manual run has no list of changes, so it checks every existing project.

    The Actions tab's "Run workflow" button is how the maintainer reruns everything;
    a placeholder still has nothing to run.
    """
    # Arrange: a C# project and a PowerShell placeholder.
    tracked_files = [*TOOLS, *CSHARP_PROJECT, "powershell/README.md"]

    # Act: decide with no changed-file list, as for a manual run.
    decision = decide_jobs.decide(tracked_files, "code", ["csharp", "powershell"], None)

    # Assert: C# runs on its one solution, and PowerShell, with no project, doesn't.
    assert decision.errors == []
    assert decision.jobs_to_run == {
        "python": False,
        "typescript": False,
        "csharp": True,
        "powershell": False,
    }
    assert decision.csharp_solution == "Example.slnx"


@pytest.mark.parametrize(
    ("language", "tracked_project", "deleted_path", "expected_message"),
    [
        pytest.param(
            "python",
            PYTHON_PROJECT,
            "python/pyproject.toml",
            "python/pyproject.toml",
            id="python-manifest",
        ),
        pytest.param(
            "python",
            PYTHON_PROJECT,
            "python/uv.lock",
            "python/uv.lock",
            id="python-lock",
        ),
        pytest.param(
            "csharp",
            CSHARP_PROJECT,
            "csharp/Example.slnx",
            "one solution file",
            id="csharp-solution",
        ),
        pytest.param(
            "csharp",
            CSHARP_PROJECT,
            "csharp/src/Example/packages.lock.json",
            "packages.lock.json",
            id="csharp-lock",
        ),
        pytest.param(
            "powershell",
            POWERSHELL_PROJECT,
            "powershell/tests/Example.Tests.ps1",
            "Pester test",
            id="powershell-tests",
        ),
    ],
)
def test_project_missing_a_required_file_fails_instead_of_skipping(
    language: str,
    tracked_project: list[str],
    deleted_path: str,
    expected_message: str,
) -> None:
    """Deleting or renaming a project's manifest, lockfile, or tests is an error.

    Before this rule, a missing manifest meant "no project", the job was skipped,
    and the gate went green with the code untested.
    """
    # Arrange: a complete project with one required file removed.
    tracked_files = [
        *TOOLS,
        *(path for path in tracked_project if path != deleted_path),
    ]

    # Act: decide for a change inside the language's folder.
    decision = decide_jobs.decide(
        tracked_files, "code", [language], [f"{language}/anything"]
    )

    # Assert: one error naming what's missing, and the job doesn't run.
    assert len(decision.errors) == 1
    assert expected_message in decision.errors[0]
    assert decision.jobs_to_run[language] is False


def test_two_solutions_in_csharp_folder_fail() -> None:
    """Every dotnet command is given the one solution, so two is ambiguous."""
    # Arrange: a C# project with a second root solution.
    tracked_files = [*TOOLS, *CSHARP_PROJECT, "csharp/Other.sln"]

    # Act: decide for a C# change.
    decision = decide_jobs.decide(tracked_files, "code", ["csharp"], ["csharp/x.cs"])

    # Assert: one error that names both solutions.
    assert len(decision.errors) == 1
    assert "Example.slnx" in decision.errors[0]
    assert "Other.sln" in decision.errors[0]


def test_files_of_a_language_dropped_from_the_answers_fail() -> None:
    """Languages can only be added: a dropped language's code would go unchecked.

    An update with a shorter languages answer removes the language's CI job but
    leaves its code, so the files' presence without the answer must fail.
    """
    # Arrange: a C# project in a repository whose answers list only Python.
    tracked_files = [*TOOLS, "python/README.md", *CSHARP_PROJECT]

    # Act: decide for any change.
    decision = decide_jobs.decide(tracked_files, "code", ["python"], ["README.md"])

    # Assert: one error, naming the language and how to add it back.
    assert len(decision.errors) == 1
    assert "csharp/ holds files" in decision.errors[0]
    assert "Adding a language" in decision.errors[0]


def test_content_folder_in_a_code_repository_fails() -> None:
    """A repository's kind is fixed, so content/ in a code repository is a mistake."""
    # Arrange: a code repository holding content/.
    tracked_files = [*TOOLS, "content/notes.md"]

    # Act: decide for any change.
    decision = decide_jobs.decide(tracked_files, "code", [], ["content/notes.md"])

    # Assert: one error about the kind.
    assert len(decision.errors) == 1
    assert "content/ holds files" in decision.errors[0]


def test_missing_tools_project_fails() -> None:
    """The repository tools are never optional, so their project must exist."""
    # Arrange: a repository whose tools lockfile is gone.
    tracked_files = ["tools/pyproject.toml"]

    # Act: decide for a documentation repository with no languages.
    decision = decide_jobs.decide(tracked_files, "documentation", [], [])

    # Assert: one error naming the lockfile.
    assert decision.errors == [
        "tools/uv.lock is missing: the repository tools are needed by every repository."
    ]


def test_solution_with_an_unsafe_name_fails() -> None:
    """The solution's name is passed to dotnet and written to the step's outputs.

    A name starting with a hyphen would be read as an option, and one with a line
    break would corrupt the outputs file, so only plain names are accepted.
    """
    # Arrange: a C# project whose only root solution starts with a hyphen.
    tracked_files = [
        *TOOLS,
        *(path for path in CSHARP_PROJECT if path != "csharp/Example.slnx"),
        "csharp/-Example.slnx",
    ]

    # Act: decide for a C# change.
    decision = decide_jobs.decide(tracked_files, "code", ["csharp"], ["csharp/x.cs"])

    # Assert: one error naming the file, and no solution passed on.
    assert len(decision.errors) == 1
    assert "'-Example.slnx'" in decision.errors[0]
    assert decision.csharp_solution == ""


def answers_text(kind: str, license_answer: str, languages: list[str]) -> str:
    """Write an answers file as Copier does, for the tests.

    Args:
        kind: The ``repo_kind`` answer.
        license_answer: The ``license`` answer.
        languages: The ``languages`` answer.

    Returns:
        The file's text, with a comment and the template's version lines.

    """
    language_lines = "".join(f"- {language}\n" for language in languages)
    return (
        "# Written by Copier.\n_commit: v0.1.0\n_src_path: gh:example/template\n"
        f"languages:{' []' if not languages else ''}\n{language_lines}"
        f"license: {license_answer}\nrepo_kind: {kind}\n"
    )


def test_answers_are_read_from_the_file_copier_writes() -> None:
    """The three answers come out of an answers file in Copier's own layout."""
    # Act: parse a file with a comment, version lines, and a list.
    answers = decide_jobs.parse_answers(
        answers_text("documentation", "content-reserved", ["python"])
    )

    # Assert: exactly the recorded answers.
    assert answers == decide_jobs.Answers(
        "documentation", "content-reserved", ("python",)
    )


@pytest.mark.parametrize(
    ("bad_text", "expected_message"),
    [
        pytest.param("languages: [python", "isn't valid YAML", id="not-yaml"),
        pytest.param("- just\n- a list\n", "doesn't hold", id="not-a-mapping"),
        pytest.param(
            "repo_kind: library\nlicense: mit\nlanguages: []\n",
            "repo_kind is 'library'",
            id="unknown-kind",
        ),
        pytest.param(
            "repo_kind: code\nlicense: mit\nlanguages: [rust]\n",
            "languages is ['rust']",
            id="unknown-language",
        ),
        pytest.param(
            "repo_kind: code\nlanguages: []\n", "license is None", id="no-license"
        ),
        pytest.param(
            "repo_kind: code\nlicense: content-reserved\nlanguages: []\n",
            "only a documentation repository",
            id="reserved-code-repository",
        ),
        pytest.param(
            "repo_kind: code\nlicense: mit\nlanguages: [python, python]\n",
            "names a language twice",
            id="repeated-language",
        ),
        pytest.param(
            "repo_kind: code\nlicense: mit\nlanguages: []\nlicense: mit\n",
            "appears twice",
            id="repeated-key",
        ),
    ],
)
def test_unusable_answers_are_refused(bad_text: str, expected_message: str) -> None:
    """A malformed answers file is an error, never treated as "no answers"."""
    # Act and Assert: parsing fails, naming what's wrong.
    with pytest.raises(decide_jobs.AnswersError) as error_information:
        decide_jobs.parse_answers(bad_text)
    assert expected_message in str(error_information.value)


def test_workflow_rendered_for_other_answers_fails() -> None:
    """A workflow left behind by a half-applied update doesn't match the answers.

    The workflow's jobs come from the answers it was rendered with; if the answers
    file moved on without it, a language could have no job.
    """
    # Arrange: answers that list C#, and a workflow rendered before C# was added.
    answers = decide_jobs.Answers("code", "mit", ("python", "csharp"))
    workflow = decide_jobs.Answers("code", "mit", ("python",))

    # Act: compare them.
    errors = decide_jobs.workflow_mismatch_errors(answers, workflow)

    # Assert: one error, about the languages.
    assert len(errors) == 1
    assert "['python', 'csharp']" in errors[0]


@pytest.mark.parametrize(
    ("base", "now", "base_files", "files_now", "expected_messages"),
    [
        pytest.param(
            decide_jobs.Answers("code", "mit", ("python",)),
            decide_jobs.Answers("code", "mit", ("python", "csharp")),
            [*TOOLS, "python/README.md"],
            [*TOOLS, "python/README.md", "csharp/README.md"],
            [],
            id="language-added",
        ),
        pytest.param(
            decide_jobs.Answers("code", "mit", ("python",)),
            decide_jobs.Answers("code", "mit", ()),
            [*TOOLS, "python/README.md"],
            [*TOOLS],
            ["no longer lists python"],
            id="empty-language-removed",
        ),
        pytest.param(
            decide_jobs.Answers("code", "mit", ("python", "typescript")),
            decide_jobs.Answers("documentation", "mit", ("python", "typescript")),
            [*TOOLS, *PYTHON_PROJECT],
            [*TOOLS, *PYTHON_PROJECT],
            ["kind changed from code to documentation"],
            id="kind-changed-with-valid-layout",
        ),
        pytest.param(
            decide_jobs.Answers("documentation", "content-reserved", ()),
            decide_jobs.Answers("documentation", "mit", ()),
            [*TOOLS],
            [*TOOLS],
            ["license answer changed from content-reserved to mit"],
            id="license-changed",
        ),
        pytest.param(
            decide_jobs.Answers("code", "mit", ("python",)),
            decide_jobs.Answers("code", "mit", ("python",)),
            [*TOOLS, *PYTHON_PROJECT],
            [*TOOLS, "python/README.md"],
            ["python/ held a project before this change"],
            id="project-deleted-to-placeholder",
        ),
    ],
)
def test_transition_from_the_base_allows_only_additions(
    base: Any,
    now: Any,
    base_files: list[str],
    files_now: list[str],
    expected_messages: list[str],
) -> None:
    """Against the base revision, answers may gain a language and nothing else.

    Three of these cases leave a layout that is valid on its own, which is why the
    check needs the base: a repository that dropped an empty language looks like a
    new one, a changed kind can keep every file, and a deleted project looks like a
    placeholder that never had one.
    """
    # Act: check the transition.
    errors = decide_jobs.transition_errors(base, now, base_files, files_now)

    # Assert: one error per expected message, in order, and no others.
    assert len(errors) == len(expected_messages)
    for error, expected_message in zip(errors, expected_messages, strict=True):
        assert expected_message in error


# The MIT License's text after its copyright line, as the template writes it, typed
# out here rather than taken from the script, so the tests check the script against
# the real license.
MIT_BODY = """\
Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""
MIT_LICENSE = "MIT License\n\nCopyright (c) 2026 A. Maintainer\n\n" + MIT_BODY
# The template's content-reserved format, as LICENSE.jinja renders it.
RESERVED_LICENSE = (
    "This repository is in two parts, under different terms.\n\n"
    "1. The writing and other original material in the content/ folder\n\n"
    "Copyright (c) 2026 A. Maintainer. All rights reserved.\n\n"
    "No license is granted to copy, modify, publish, or distribute the material in\n"
    "content/, in whole or in part, except as copyright law allows without one. The\n"
    "MIT License below does not apply to it.\n\n"
    "2. The repository's own material outside content/\n\n" + MIT_LICENSE
)


@pytest.mark.parametrize(
    ("license_answer", "license_text", "expected_messages"),
    [
        pytest.param("mit", MIT_LICENSE, [], id="mit"),
        pytest.param(
            "mit",
            MIT_LICENSE.replace("A. Maintainer", "A. Maintainer. All rights reserved."),
            [],
            id="mit-with-a-reserved-copyright-line",
        ),
        pytest.param(
            "mit",
            MIT_LICENSE.replace("\n", "\r\n").replace("copy\r\nof", "copy of"),
            [],
            id="mit-wrapped-differently-with-crlf",
        ),
        pytest.param(
            "content-reserved", RESERVED_LICENSE, [], id="reserved-and-says-so"
        ),
        pytest.param(
            "mit",
            RESERVED_LICENSE,
            ["reserves the writing in content/, but the license answer is mit"],
            id="mit-answer-but-reserved-file",
        ),
        pytest.param(
            "content-reserved",
            MIT_LICENSE,
            ["doesn't reserve the writing in content/"],
            id="reserved-answer-but-mit-file",
        ),
        pytest.param(
            "mit",
            "MIT License\n\nPermission is hereby granted, free of charge.\n",
            ["doesn't hold the MIT License's whole grant"],
            id="mit-grant-phrase-only",
        ),
        pytest.param(
            "content-reserved",
            RESERVED_LICENSE.replace("NONINFRINGEMENT", "TITLE"),
            ["doesn't hold the MIT License's whole grant"],
            id="reserved-with-an-altered-disclaimer",
        ),
        pytest.param(
            "content-reserved",
            "Some other terms.\n",
            [
                "doesn't hold the MIT License's whole grant",
                "doesn't reserve the writing in content/",
            ],
            id="reserved-but-neither",
        ),
        pytest.param("mit", None, ["is missing"], id="mit-no-file"),
        pytest.param("content-reserved", None, ["is missing"], id="reserved-no-file"),
    ],
)
def test_license_file_must_agree_with_the_license_answer(
    license_answer: str, license_text: str | None, expected_messages: list[str]
) -> None:
    """LICENSE must be in the format its answer calls for, in either direction.

    LICENSE is written once and never updated, so an adopted repository, or a hand
    edit, could leave it saying something other than what CONTRIBUTING.md and the
    README tell contributors. Both of the template's formats carry the whole MIT
    License, so the check can't rest on the MIT text alone: what tells them apart is
    the reservation of content/. A copyright line saying "All rights reserved" is
    ordinary in an MIT file and must not count as that reservation, and a phrase from
    the MIT License isn't the license.
    """
    # Arrange: a documentation repository's answers with this license.
    answers = decide_jobs.Answers("documentation", license_answer, ())

    # Act: check the license file's text against the answer.
    errors = decide_jobs.license_errors(answers, license_text)

    # Assert: one error per expected message, in order, and no others.
    assert len(errors) == len(expected_messages)
    for error, expected_message in zip(errors, expected_messages, strict=True):
        assert expected_message in error


GIT_IDENTITY = ["-c", "user.name=Tests", "-c", "user.email=tests@example.com"]


def commit_files(repository: Path, files: dict[str, str | None], message: str) -> str:
    """Write or delete files in a Git repository, commit, and return the commit.

    Args:
        repository: The repository's root; initialized on first use.
        files: Each path and its new text, or None to delete it.
        message: The commit message.

    Returns:
        The new commit's SHA.

    """
    if not (repository / ".git").exists():
        subprocess.run(["git", "init", "--quiet"], cwd=repository, check=True)  # noqa: S607
    for relative_path, text in files.items():
        file_path = repository / relative_path
        if text is None:
            file_path.unlink()
        else:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.write_text(text, encoding="utf-8")
    subprocess.run(["git", "add", "--all"], cwd=repository, check=True)  # noqa: S607
    subprocess.run(  # noqa: S603
        ["git", *GIT_IDENTITY, "commit", "--quiet", "-m", message],  # noqa: S607
        cwd=repository,
        check=True,
    )
    completed_process = subprocess.run(
        ["git", "rev-parse", "HEAD"],  # noqa: S607
        cwd=repository,
        capture_output=True,
        text=True,
        check=True,
    )
    return completed_process.stdout.strip()


def run_command_line(
    repository: Path,
    monkeypatch: pytest.MonkeyPatch,
    languages: list[str],
    event: str,
    base_revision: str,
) -> tuple[int, list[str]]:
    """Run the command line in a repository, as the workflow's step does.

    Args:
        repository: The repository's root.
        monkeypatch: Used to set the working directory and the outputs file.
        languages: The languages the workflow was rendered for.
        event: The event name to pass.
        base_revision: The base revision to pass.

    Returns:
        The exit status, and the lines written to the outputs file.

    """
    output_path = repository / ".git" / "github-output"
    output_path.unlink(missing_ok=True)
    monkeypatch.setenv("GITHUB_OUTPUT", str(output_path))
    monkeypatch.chdir(repository)
    exit_status = decide_jobs.main(
        [
            "--kind",
            "code",
            "--license",
            "mit",
            "--languages",
            *languages,
            "--event",
            event,
            "--base-revision",
            base_revision,
        ]
    )
    outputs = (
        output_path.read_text(encoding="utf-8").splitlines()
        if output_path.exists()
        else []
    )
    return exit_status, outputs


PYTHON_REPOSITORY: dict[str, str | None] = {
    ".copier-answers.yml": answers_text("code", "mit", ["python"]),
    **dict.fromkeys([*TOOLS, *PYTHON_PROJECT], "x\n"),
    "LICENSE": MIT_LICENSE,
}


def test_command_line_runs_a_changed_project_and_writes_outputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pull request that changes Python code runs the Python job.

    The workflow reads ``<language>=true|false`` and ``csharp_solution`` from the
    file named by ``GITHUB_OUTPUT``; the changed files come from Git, compared with
    the base revision.
    """
    # Arrange: a Python repository at the base, then a commit changing its code.
    base_revision = commit_files(tmp_path, PYTHON_REPOSITORY, "base")
    commit_files(tmp_path, {"python/src/example/__init__.py": "y\n"}, "change")

    # Act: run as for a pull request against the base.
    exit_status, outputs = run_command_line(
        tmp_path, monkeypatch, ["python"], "pull_request", base_revision
    )

    # Assert: success, and Python runs.
    assert exit_status == 0
    assert "python=true" in outputs
    assert "csharp=false" in outputs
    assert "csharp_solution=" in outputs


def test_command_line_skips_languages_for_a_prose_only_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A change to root Markdown alone runs no language job."""
    # Arrange: a Python repository, then a commit changing only the root README.
    base_revision = commit_files(tmp_path, PYTHON_REPOSITORY, "base")
    commit_files(tmp_path, {"README.md": "# Readme\n"}, "docs")

    # Act: run as for a push after the base.
    exit_status, outputs = run_command_line(
        tmp_path, monkeypatch, ["python"], "push", base_revision
    )

    # Assert: success, and Python is skipped.
    assert exit_status == 0
    assert "python=false" in outputs


@pytest.mark.parametrize(
    ("event", "base_revision"),
    [
        pytest.param("workflow_dispatch", "", id="manual"),
        pytest.param("push", "0" * 40, id="first-push"),
    ],
)
def test_command_line_runs_every_project_when_there_is_no_base(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, event: str, base_revision: str
) -> None:
    """With no change to list, every project runs, rather than none.

    A missing list must never be read as "nothing changed".
    """
    # Arrange: a Python repository with one commit.
    commit_files(tmp_path, PYTHON_REPOSITORY, "setup")

    # Act: run with no base.
    exit_status, outputs = run_command_line(
        tmp_path, monkeypatch, ["python"], event, base_revision
    )

    # Assert: success, and Python runs.
    assert exit_status == 0
    assert "python=true" in outputs


def test_command_line_fails_when_an_update_drops_a_language(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Dropping an empty language leaves a valid layout, and still fails.

    After the update, the answers, the workflow, and the files all agree with each
    other; only the comparison with the base shows a language was removed.
    """
    # Arrange: a repository with Python and an empty C#, then a commit that removes
    # C# from the answers and deletes its placeholder, as a copier update would.
    base_revision = commit_files(
        tmp_path,
        {
            **PYTHON_REPOSITORY,
            ".copier-answers.yml": answers_text("code", "mit", ["python", "csharp"]),
            "csharp/README.md": "x\n",
        },
        "base",
    )
    commit_files(
        tmp_path,
        {
            ".copier-answers.yml": answers_text("code", "mit", ["python"]),
            "csharp/README.md": None,
        },
        "drop csharp",
    )

    # Act: run as for a pull request, with the workflow rendered for Python alone.
    exit_status, _ = run_command_line(
        tmp_path, monkeypatch, ["python"], "pull_request", base_revision
    )

    # Assert: the contract is broken.
    assert exit_status == 1


def test_command_line_fails_when_answers_and_workflow_disagree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Answers changed without the workflow fail, even on a manual run."""
    # Arrange: answers listing Python and TypeScript, in a committed repository.
    commit_files(
        tmp_path,
        {
            **PYTHON_REPOSITORY,
            ".copier-answers.yml": answers_text(
                "code", "mit", ["python", "typescript"]
            ),
            "typescript/README.md": "x\n",
        },
        "setup",
    )

    # Act: run manually with a workflow rendered for Python alone.
    exit_status, _ = run_command_line(
        tmp_path, monkeypatch, ["python"], "workflow_dispatch", ""
    )

    # Assert: the contract is broken.
    assert exit_status == 1


def test_command_line_cannot_run_without_the_base_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A base revision that isn't in the checkout stops the run with status 2.

    Carrying on without it would silently skip the transition checks.
    """
    # Arrange: a committed repository, and a base revision that doesn't exist.
    commit_files(tmp_path, PYTHON_REPOSITORY, "setup")

    # Act: run as for a pull request against the unknown commit.
    exit_status, _ = run_command_line(
        tmp_path, monkeypatch, ["python"], "pull_request", "1" * 40
    )

    # Assert: the script couldn't run.
    assert exit_status == 2


def test_command_line_accepts_a_repository_adopting_the_template(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A base with no answers file is an adoption, with nothing to compare."""
    # Arrange: a repository with only a README, then the template's files added.
    base_revision = commit_files(tmp_path, {"README.md": "# Old\n"}, "before")
    commit_files(tmp_path, PYTHON_REPOSITORY, "adopt the template")

    # Act: run as for the adoption pull request.
    exit_status, outputs = run_command_line(
        tmp_path, monkeypatch, ["python"], "pull_request", base_revision
    )

    # Assert: success, and Python runs, since its project was added.
    assert exit_status == 0
    assert "python=true" in outputs


@pytest.mark.parametrize(
    ("event", "base_revision"),
    [
        pytest.param("pull_request", "", id="pull-request-empty"),
        pytest.param("pull_request", "0" * 40, id="pull-request-zeros"),
        pytest.param("push", "", id="push-empty"),
        pytest.param("push", "abc123", id="push-short-sha"),
    ],
)
def test_command_line_refuses_a_missing_base_except_on_a_first_push(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, event: str, base_revision: str
) -> None:
    """Only a push whose base is all zeros is a first push; nothing else is.

    A pull request always has a base, so an empty or zero one means the workflow is
    wired wrong, and treating it as a first push would skip every transition check.
    """
    # Arrange: a Python repository with one commit.
    commit_files(tmp_path, PYTHON_REPOSITORY, "setup")

    # Act: run with a base that isn't a usable commit.
    exit_status, outputs = run_command_line(
        tmp_path, monkeypatch, ["python"], event, base_revision
    )

    # Assert: the script can't run, and writes no decision.
    assert exit_status == decide_jobs.EXIT_CANNOT_RUN
    assert outputs == []


DOCUMENTATION_ANSWERS = answers_text("documentation", "content-reserved", [])


@pytest.mark.parametrize(
    ("final_answers", "final_files", "expected_status"),
    [
        pytest.param(
            answers_text("code", "mit", ["python"]),
            {},
            0,
            id="answers-restored",
        ),
        pytest.param(
            DOCUMENTATION_ANSWERS,
            {
                "LICENSE": RESERVED_LICENSE,
                "content/notes.md": "# Notes\n",
                **dict.fromkeys(["python/pyproject.toml", "python/uv.lock"]),
                "python/src/example/__init__.py": None,
            },
            1,
            id="answers-replaced",
        ),
    ],
)
def test_command_line_compares_with_the_last_usable_answers_after_damage(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    final_answers: str,
    final_files: dict[str, str | None],
    expected_status: int,
) -> None:
    """Damaging the answers file can't be used to slip past the rules.

    A valid Python repository's answers file is broken in one commit, and a later
    change compares with that broken base. Restoring the same answers is a repair and
    passes; replacing them with another kind, license, and no languages, while
    deleting the Python project, must fail as it would have from the valid base.
    """
    # Arrange: valid, then damaged, then the final change, compared with the damage.
    commit_files(tmp_path, PYTHON_REPOSITORY, "setup")
    damaged_revision = commit_files(
        tmp_path, {".copier-answers.yml": "repo_kind: [broken\n"}, "damage"
    )
    final_languages = decide_jobs.parse_answers(final_answers).languages
    commit_files(
        tmp_path, {".copier-answers.yml": final_answers, **final_files}, "change"
    )

    # Act: run the workflow as the final answers would render it.
    monkeypatch.chdir(tmp_path)
    answers = decide_jobs.parse_answers(final_answers)
    exit_status = decide_jobs.main(
        [
            "--kind",
            answers.kind,
            "--license",
            answers.license,
            "--languages",
            *final_languages,
            "--event",
            "pull_request",
            "--base-revision",
            damaged_revision,
        ]
    )

    # Assert: the repair passes and the replacement fails.
    assert exit_status == expected_status


def test_command_line_compares_with_the_answers_before_they_were_deleted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A base whose answers file was deleted isn't an adoption when history had one.

    Only a repository whose history never had the answers file is adopting the
    template; one that lost it compares with the last answers it had.
    """
    # Arrange: a Python and TypeScript repository, then its answers file deleted,
    # then the answers back without TypeScript.
    commit_files(
        tmp_path,
        {
            **PYTHON_REPOSITORY,
            ".copier-answers.yml": answers_text(
                "code", "mit", ["python", "typescript"]
            ),
        },
        "setup",
    )
    deleted_revision = commit_files(
        tmp_path, {".copier-answers.yml": None}, "answers deleted"
    )
    commit_files(
        tmp_path,
        {".copier-answers.yml": answers_text("code", "mit", ["python"])},
        "answers back, one language short",
    )

    # Act: run as a pull request based on the commit without the file.
    exit_status, _ = run_command_line(
        tmp_path, monkeypatch, ["python"], "pull_request", deleted_revision
    )

    # Assert: the dropped language is caught.
    assert exit_status == decide_jobs.EXIT_CONTRACT_BROKEN


def test_command_line_refuses_a_merge_commit_built_on_another_base(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pull request run must compare with the base its merge commit is built on.

    GitHub checks out a merge commit whose first parent is the base. If the run's
    base and that parent differ, the comparison would describe a different change, so
    the script stops and asks for a new run.
    """
    # Arrange: a base, a branch, and a merge commit built on an older base commit.
    older_base = commit_files(tmp_path, PYTHON_REPOSITORY, "setup")
    newer_base = commit_files(tmp_path, {"README.md": "# Readme\n"}, "main moves")
    subprocess.run(  # noqa: S603
        ["git", "switch", "--quiet", "-c", "topic", older_base],  # noqa: S607
        cwd=tmp_path,
        check=True,
    )
    commit_files(tmp_path, {"python/src/example/__init__.py": "y\n"}, "topic")
    subprocess.run(  # noqa: S603
        ["git", "switch", "--quiet", "--detach", older_base],  # noqa: S607
        cwd=tmp_path,
        check=True,
    )
    subprocess.run(  # noqa: S603
        [  # noqa: S607
            "git",
            *GIT_IDENTITY,
            "merge",
            "--quiet",
            "--no-ff",
            "-m",
            "merge",
            "topic",
        ],
        cwd=tmp_path,
        check=True,
    )

    # Act: run with the newer base, which the merge commit isn't built on.
    exit_status, outputs = run_command_line(
        tmp_path, monkeypatch, ["python"], "pull_request", newer_base
    )

    # Assert: the script can't run, and writes no decision.
    assert exit_status == decide_jobs.EXIT_CANNOT_RUN
    assert outputs == []
