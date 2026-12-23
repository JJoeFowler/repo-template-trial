"""Tests for the Markdown checks CI runs on every tracked Markdown file.

The script decides which files unwrap-markdown reads, enforces the no-trailing-space
rule, and checks every relative link, so a mistake in it either lets broken Markdown
into the repository or fails good Markdown. These tests pin down what
``docs/style/content.md`` and ``.unwrapignore`` promise, and the cases an earlier,
regex-based version got wrong: a link with parentheses in its destination, a link
inside an HTML comment, GitHub's numbering of repeated headings, a file whose name
starts with a hyphen, and a file whose extension is in capitals.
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
TOOL_PATH = Path(__file__).resolve().parents[1] / "check_markdown.py"
_SPECIFICATION = importlib.util.spec_from_file_location("check_markdown", TOOL_PATH)
if _SPECIFICATION is None or _SPECIFICATION.loader is None:
    raise ImportError(name=TOOL_PATH.stem, path=str(TOOL_PATH))
check_markdown = importlib.util.module_from_spec(_SPECIFICATION)
sys.modules["check_markdown"] = check_markdown
_SPECIFICATION.loader.exec_module(check_markdown)


def make_repository(root: Path, files: dict[str, str]) -> Path:
    """Create a Git repository holding the given files, all staged.

    The script lists the index, which is all ``git ls-files --cached`` reads, so a
    commit would add nothing to the tests.

    Args:
        root: An empty folder to fill.
        files: Each file's path, relative to the root, and its contents.

    Returns:
        The repository's root, resolved.

    """
    for relative_path, text in files.items():
        file_path = root / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(text, encoding="utf-8", newline="")
    subprocess.run(["git", "init", "--quiet"], cwd=root, check=True)  # noqa: S607
    subprocess.run(["git", "add", "--all"], cwd=root, check=True)  # noqa: S607
    return root.resolve()


def problems_in(root: Path, path: str) -> list[str]:
    """Run the whitespace and link checks on one file, as the script does.

    Args:
        root: The repository's root.
        path: The file to check, relative to the root.

    Returns:
        Each problem as ``line: message``.

    """
    markdown_files, _ = check_markdown.list_tracked_markdown(root)
    parser = check_markdown.make_parser()
    tokens_of = {
        markdown_file: parser.parse((root / markdown_file).read_text(encoding="utf-8"))
        for markdown_file in markdown_files
    }
    anchors_of = {
        markdown_file: check_markdown.anchors_in(tokens)
        for markdown_file, tokens in tokens_of.items()
    }
    problems = check_markdown.trailing_whitespace_problems(
        path, (root / path).read_text(encoding="utf-8"), tokens_of[path]
    ) + check_markdown.link_problems(
        path,
        tokens_of[path],
        root,
        anchors_of,
        check_markdown.tracked_paths_and_folders(root),
    )
    return [f"{problem.line_number}: {problem.message}" for problem in problems]


def test_tracked_markdown_includes_odd_names_and_capital_extensions(
    tmp_path: Path,
) -> None:
    """Every tracked .md file is found, whatever its name looks like.

    Git's own ``*.md`` pathspec is case-sensitive, so it missed ``NOTES.MD``; and a
    name that starts with a hyphen or holds a space must come through intact.
    """
    # Arrange: tracked Markdown files with awkward names, and a file that isn't one.
    root = make_repository(
        tmp_path,
        {
            "-h.md": "# H\n",
            "NOTES.MD": "# Notes\n",
            "with space.md": "# Space\n",
            ".hidden/inside.md": "# Hidden\n",
            "script.py": "print()\n",
        },
    )

    # Act: list the tracked Markdown.
    markdown_files, skipped_files = check_markdown.list_tracked_markdown(root)

    # Assert: all four Markdown files, and nothing skipped.
    assert markdown_files == sorted(
        ["-h.md", "NOTES.MD", "with space.md", ".hidden/inside.md"]
    )
    assert skipped_files == []


@pytest.mark.parametrize(
    ("exclusion_text", "expected_exempt"),
    [
        pytest.param(
            "# Copied verbatim from upstream.\nlegacy/\n",
            ["legacy/kept.md", "legacy/old.md"],
            id="folder",
        ),
        pytest.param(
            "# The Contributor Covenant's own text.\nCODE_OF_CONDUCT.md\n",
            ["CODE_OF_CONDUCT.md"],
            id="single-file",
        ),
        pytest.param(
            "# Verbatim.\nlegacy/*.md\n!legacy/kept.md\n",
            ["legacy/old.md"],
            id="negation",
        ),
        pytest.param(
            "# Verbatim, with Windows line endings.\r\nCODE_OF_CONDUCT.md\r\n",
            ["CODE_OF_CONDUCT.md"],
            id="crlf",
        ),
    ],
)
def test_exclusion_patterns_exempt_exactly_what_they_name(
    tmp_path: Path, exclusion_text: str, expected_exempt: list[str]
) -> None:
    """Patterns mean what they'd mean in .gitignore; unlisted files are checked.

    The last case matters most: a file the list doesn't name is always checked.
    """
    # Arrange: a repository with an exclusion file.
    root = make_repository(
        tmp_path,
        {
            "README.md": "# Readme\n",
            "CODE_OF_CONDUCT.md": "# Code\n",
            "legacy/old.md": "# Old\n",
            "legacy/kept.md": "# Kept\n",
            ".unwrapignore": exclusion_text,
        },
    )
    markdown_files, _ = check_markdown.list_tracked_markdown(root)

    # Act: split the files.
    checked_files, exempt_files = check_markdown.exempt_markdown_files(
        root, markdown_files
    )

    # Assert: exactly the expected files are exempt, and everything else is checked.
    assert exempt_files == expected_exempt
    assert sorted(checked_files + exempt_files) == markdown_files
    assert "README.md" in checked_files


@pytest.mark.parametrize(
    ("exclusion_text", "expected_message"),
    [
        pytest.param("README.md\n", "has no comment above it", id="no-reason"),
        pytest.param("# Gone.\nmissing.md\n", "matches no tracked", id="stale"),
        pytest.param(
            "# Space.\n README.md\n", "starts or ends with whitespace", id="leading"
        ),
    ],
)
def test_bad_exclusion_entries_are_refused(
    tmp_path: Path, exclusion_text: str, expected_message: str
) -> None:
    """An entry without a reason, a stale one, or one padded with spaces is an error.

    A leading space is part of a Git pattern, so " README.md" once passed the stale
    check and then exempted nothing; it's now refused outright.
    """
    # Arrange: a repository whose exclusion file has the bad entry.
    root = make_repository(
        tmp_path, {"README.md": "# Readme\n", ".unwrapignore": exclusion_text}
    )
    markdown_files, _ = check_markdown.list_tracked_markdown(root)

    # Act and Assert: the split raises an error naming the problem.
    with pytest.raises(check_markdown.ExclusionFileError, match=expected_message):
        check_markdown.exempt_markdown_files(root, markdown_files)


def test_trailing_spaces_fail_outside_code_and_pass_inside(tmp_path: Path) -> None:
    """Two trailing spaces are a hidden line break the style bans; code keeps its own.

    A backslash is the allowed way to break a line, and a code block's contents are
    examples, so neither is reported.
    """
    # Arrange: a trailing-space break, a backslash break, and spaces inside a fence.
    root = make_repository(
        tmp_path,
        {
            "note.md": (
                "# Note\n\n"
                "**Version:** 1.0  \n"
                "**Status:** beta\\\n"
                "**Owner:** me\n\n"
                "```text\n"
                "spaces kept here  \n"
                "```\n"
            )
        },
    )

    # Act: check the file.
    problems = problems_in(root, "note.md")

    # Assert: only line 3, the two-space break, is reported.
    assert problems == [
        "3: ends in whitespace; for a line break, end the line with a backslash"
    ]


def test_links_follow_commonmark_and_github_anchor_numbering(tmp_path: Path) -> None:
    """The cases the regex-based checker got wrong now come out right.

    A destination with balanced parentheses is read whole, so a missing file named
    that way is reported; a link inside an HTML comment isn't a link; and the third
    "Foo" heading's anchor is "foo-2", because "foo-1" is taken by the heading "Foo-1".
    """
    # Arrange: GitHub's numbering case, a commented-out link, a broken link with
    # parentheses, and an HTML anchor.
    root = make_repository(
        tmp_path,
        {
            "page.md": (
                "# Foo\n\n# Foo-1\n\n# Foo\n\n"
                "[third](#foo-2) and [custom](#custom-place)\n\n"
                '<a id="custom-place"></a>\n\n'
                "<!-- [example](missing.md) -->\n\n"
                "[bad](missing(foo).md)\n"
            )
        },
    )

    # Act: check the file.
    problems = problems_in(root, "page.md")

    # Assert: only the parenthesized destination is reported.
    assert problems == ["13: missing(foo).md: no such tracked file or folder"]


@pytest.mark.parametrize(
    ("link", "expected_problem"),
    [
        pytest.param("[ok](other.md#section-two)", None, id="file-and-anchor"),
        pytest.param("[ok](<folder/with space.md>)", None, id="angle-brackets"),
        pytest.param("[ok](code.py#L10)", None, id="anchor-into-code"),
        pytest.param("[ok](other.md?plain=1#section-two)", None, id="query-string"),
        pytest.param("[ok](folder/)", None, id="folder"),
        pytest.param("[ok](other.md#Section-Two)", None, id="heading-any-case"),
        pytest.param(
            "[bad](untracked.md)",
            "3: untracked.md: no such tracked file or folder",
            id="exists-but-untracked",
        ),
        pytest.param("[ok](https://example.com/missing)", None, id="website"),
        pytest.param(
            "[bad](other.md#nowhere)",
            "3: other.md#nowhere: no heading or anchor named that",
            id="bad-anchor",
        ),
        pytest.param(
            "[bad](../outside.md)",
            "3: ../outside.md: outside the repository",
            id="outside",
        ),
        pytest.param(
            "![bad](images/none.png)",
            "3: images/none.png: no such tracked file or folder",
            id="missing-image",
        ),
    ],
)
def test_each_kind_of_link_is_checked_correctly(
    tmp_path: Path, link: str, expected_problem: str | None
) -> None:
    """Paths, anchors, images, and websites are each handled as the docs say.

    A file that exists on disk but isn't tracked is broken: it would pass on the
    author's machine and fail in CI's clean checkout.
    """
    # Arrange: a page with one link, the tracked files it may point at, and one
    # file left untracked.
    root = make_repository(
        tmp_path / "repository",
        {
            "page.md": f"# Page\n\n{link}\n",
            "other.md": "# Other\n\n## Section *two*\n",
            "folder/with space.md": "# Spaced\n",
            "code.py": "x = 1\n",
        },
    )

    (root / "untracked.md").write_text("# Not added to Git\n", encoding="utf-8")

    # Act: check the page.
    problems = problems_in(root, "page.md")

    # Assert: no problem, or exactly the expected one.
    assert problems == ([] if expected_problem is None else [expected_problem])


def test_html_anchors_stay_out_of_heading_numbering_and_comments_define_none(
    tmp_path: Path,
) -> None:
    """Custom anchors and heading anchors are separate, as on GitHub.

    An ``<a name="foo">`` before a "Foo" heading doesn't make the heading "foo-1";
    an anchor inside an HTML comment, or a ``data-id`` attribute, defines nothing;
    and a custom anchor must match exactly, while a heading matches in any case.
    """
    # Arrange: a custom anchor named like the heading after it, a commented-out
    # anchor inside an HTML block, a data-id attribute, and links to each.
    root = make_repository(
        tmp_path,
        {
            "page.md": (
                '<a name="foo"></a>\n\n'
                "# Foo\n\n"
                '<div data-id="data">\n<!-- <a id="phantom"></a> -->\n</div>\n\n'
                '<span id="Exact"></span>\n\n'
                "[heading](#foo) [custom](#Exact)\n\n"
                "[numbered](#foo-1)\n\n"
                "[commented](#phantom)\n\n"
                "[data](#data)\n\n"
                "[wrong case](#exact)\n"
            )
        },
    )

    # Act: check the file.
    problems = problems_in(root, "page.md")

    # Assert: the heading and the exact custom anchor resolve; the other four don't.
    assert problems == [
        "13: #foo-1: no heading or anchor named that",
        "15: #phantom: no heading or anchor named that",
        "17: #data: no heading or anchor named that",
        "19: #exact: no heading or anchor named that",
    ]


@pytest.mark.parametrize(
    ("batch_statuses", "expected_status"),
    [
        pytest.param([0, 0], 0, id="all-pass"),
        pytest.param([3, 0], 3, id="lines-to-join"),
        pytest.param([3, 1], 1, id="tool-failure-wins"),
    ],
)
def test_unwrap_tool_failure_takes_priority_over_formatting(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    batch_statuses: list[int],
    expected_status: int,
) -> None:
    """A crash in a later batch isn't reported as "lines to join" from an earlier one.

    Status 3 means a file needs unwrapping; any other failure means the tool didn't
    run properly, which the caller reports differently.
    """
    # Arrange: two batches of files, and a stand-in for subprocess that returns the
    # given statuses in turn.
    monkeypatch.setattr(check_markdown, "UNWRAP_BATCH_SIZE", 1)
    remaining_statuses = list(batch_statuses)

    def return_next_status(
        command: list[str], **_: Any
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, remaining_statuses.pop(0))

    monkeypatch.setattr(check_markdown.subprocess, "run", return_next_status)

    # Act: run unwrap-markdown on two files, one per batch.
    exit_status = check_markdown.run_unwrap_markdown(
        tmp_path, Path("unwrap_markdown.py"), ["a.md", "b.md"]
    )

    # Assert: the expected overall status.
    assert exit_status == expected_status


def test_unwrap_markdown_gets_every_checked_file_after_double_dash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file named ``-h.md`` reaches unwrap-markdown as a file, not an option.

    Without ``--``, argparse read it as ``-h``, printed help, and exited 0, so the
    file was never checked and the check passed.
    """
    # Arrange: a repository with a hyphen-named file, and a stand-in for subprocess
    # that records the command instead of running unwrap-markdown.
    root = make_repository(tmp_path, {"-h.md": "# H\n", "README.md": "# R\n"})
    recorded_commands: list[list[str]] = []

    def record_command(
        command: list[str], **_: Any
    ) -> subprocess.CompletedProcess[str]:
        recorded_commands.append(command)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(check_markdown.subprocess, "run", record_command)

    # Act: run unwrap-markdown on both files.
    exit_status = check_markdown.run_unwrap_markdown(
        root, Path("unwrap_markdown.py"), ["-h.md", "README.md"]
    )

    # Assert: one run, whose arguments end with "--check", "--", and both files.
    assert exit_status == 0
    assert len(recorded_commands) == 1
    assert recorded_commands[0][-4:] == ["--check", "--", "-h.md", "README.md"]


def test_repository_with_every_file_exempt_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """With nothing to unwrap-check, the script succeeds without running the tool.

    A repository may exempt all its Markdown; that's a choice, not an error, and the
    links are still checked.
    """
    # Arrange: a repository whose only Markdown file is exempt.
    root = make_repository(
        tmp_path,
        {
            "README.md": "# Readme\n\nLine one\nline two\n",
            ".unwrapignore": "# Kept as written.\nREADME.md\n",
        },
    )

    # Act: run the script, naming an unwrap-markdown that doesn't exist, which would
    # fail if it were run.
    exit_status = check_markdown.main(
        ["--root", str(root), "--unwrap-markdown", str(root / "absent.py")]
    )

    # Assert: success, and the report says the file is exempt.
    assert exit_status == 0
    assert "exempt from the unwrap and whitespace checks: README.md" in (
        capsys.readouterr().out
    )
