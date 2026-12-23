r"""Check the repository's Markdown: unwrapped paragraphs, no trailing spaces, links.

CI's Markdown job runs this script, and so does anyone checking locally, with the same
command on every system. It checks every tracked Markdown file, meaning every file Git
tracks whose name ends in ``.md`` in any letter case, in three ways:

1. **Paragraphs are unwrapped.** It runs python-text-tools' unwrap-markdown with
   ``--check`` on every such file except those listed in ``.unwrapignore``, the list of
   Markdown files exempt from the unwrap check. unwrap-markdown fails a file whose
   paragraphs are hard-wrapped, which a stack of lines such as ``**Term:** phrase``
   also is, since Markdown joins those lines.
2. **No line ends in spaces or tabs**, outside code blocks, in the same files. Two
   trailing spaces are a valid Markdown line break, but they're invisible, editors
   trim them, and unwrap-markdown leaves them alone, so this is the check that
   enforces the backslash rule in ``docs/style/content.md``.
3. **Every relative link resolves**, in every tracked Markdown file, exempt or not:
   ``.unwrapignore`` exempts a file from unwrapping, not from working links. A link to
   a file or folder must point at something the repository tracks, so a file that
   exists only on your machine doesn't pass here and then fail in CI; an anchor into
   a Markdown file must match one of its headings, as GitHub generates their
   anchors, or an ``id`` attribute, or an ``<a name>``, in its HTML. Links to
   websites aren't checked: a site being down for a moment says nothing about this
   change.

The links are found with markdown-it-py, a CommonMark parser, so what counts as a link
is what a CommonMark renderer shows as one: a link inside a code block or an HTML
comment is skipped, and a destination with balanced parentheses is read whole. Links
written as raw HTML, such as ``<a href>``, aren't checked, and a reference link to a
label that isn't defined isn't a link at all, so it isn't reported. A broken link is
reported at the first line of the paragraph, list item, or table that holds it.

``.unwrapignore`` uses ``.gitignore``'s format, and Git applies it, with ``git ls-files
--ignored --exclude-from``, so a pattern means exactly what it would mean in
``.gitignore``, including Git's rule that a file can't be re-included when a folder
above it is excluded. The script enforces three more rules: every pattern has a comment
above it saying why its files are exempt; every pattern without ``!`` matches at least
one tracked Markdown file on its own, so stale entries are caught; and no pattern
starts or ends with whitespace, which Git would treat as part of the name.

Only tracked files are read, so a new file is checked once it's been added with ``git
add``. Symbolic links and submodules are listed as skipped, never followed. File lists
are passed to unwrap-markdown after ``--``, in batches, so a name starting with ``-``
is read as a file and a long list fits on every system's command line.

Usage, from the repository root, with python-text-tools checked out beside it::

    uv run --locked --project tools python tools/markdown/check_markdown.py \
        --unwrap-markdown ../python-text-tools/unwrap-markdown/src/unwrap_markdown.py

unwrap-markdown runs under Python 3.14 or newer through ``uv run --no-project``, which
fetches that Python if needed. ``--skip-unwrap`` runs only the other two checks. The
exit status is 0 when everything passes, 1 when a check finds a problem, and 2 when
``.unwrapignore`` breaks a rule or Git or unwrap-markdown can't run.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from markdown_it import MarkdownIt
from markdown_it.token import Token

EXCLUSION_FILE_NAME = ".unwrapignore"
MARKDOWN_SUFFIX = ".md"
# Git's file modes for an ordinary file and an executable one; a symbolic link
# (120000) or a submodule (160000) is never read.
REGULAR_FILE_MODES = frozenset({"100644", "100755"})
# The Python unwrap-markdown needs, and how many files go to one run of it.
UNWRAP_PYTHON_VERSION = "3.14"
UNWRAP_BATCH_SIZE = 100
# A URL scheme, such as https: or mailto:, marks a link outside the repository.
URL_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
EXIT_PROBLEMS_FOUND = 1
EXIT_CANNOT_RUN = 2


class ExclusionFileError(Exception):
    """``.unwrapignore`` breaks one of the rules this script enforces."""


@dataclass(frozen=True)
class ExclusionPattern:
    """One pattern from the exclusion file, with the reason given for it.

    Attributes:
        pattern: The pattern exactly as written, including a leading ``!``.
        line_number: Its 1-based line number in the exclusion file.
        reason: The comment lines of its group, joined with spaces, without ``#``.

    """

    pattern: str
    line_number: int
    reason: str


@dataclass(frozen=True)
class Problem:
    """One thing wrong with one Markdown file.

    Attributes:
        path: The file, relative to the repository root, with ``/`` separators.
        line_number: The 1-based line the problem is on, or starts on.
        message: What's wrong, in a sentence fragment.

    """

    path: str
    line_number: int
    message: str


@dataclass(frozen=True)
class Anchors:
    """The anchors one Markdown file defines.

    Attributes:
        headings: The anchors GitHub generates for the file's headings, in lowercase,
            which GitHub matches without regard to case.
        custom: The ``id`` attributes, and ``<a name>`` values, in the file's HTML,
            which must be matched exactly.

    """

    headings: frozenset[str]
    custom: frozenset[str]


class AnchorCollector(HTMLParser):
    """Collects the anchors that raw HTML defines.

    An ``id`` on any element is an anchor, and so is ``name`` on an ``<a>``. The
    parser reads real attributes only, so an anchor inside an HTML comment, or a
    ``data-id`` attribute, defines nothing.

    Attributes:
        anchors: The anchors found so far.

    """

    def __init__(self) -> None:
        """Start with no anchors."""
        super().__init__()
        self.anchors: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Record an element's ``id``, and an ``<a>`` element's ``name``.

        Args:
            tag: The element's name, in lowercase.
            attrs: Its attributes, as name and value pairs.

        """
        for attribute_name, attribute_value in attrs:
            if attribute_value and (
                attribute_name == "id" or (attribute_name == "name" and tag == "a")
            ):
                self.anchors.add(attribute_value)


def make_parser() -> MarkdownIt:
    """Create the parser: CommonMark plus GitHub's tables and strikethrough.

    Returns:
        A markdown-it parser with the same block structure GitHub renders.

    """
    return MarkdownIt("commonmark").enable(["table", "strikethrough"])


def list_tracked_markdown(repository_root: Path) -> tuple[list[str], list[str]]:
    """List the tracked Markdown files, and those skipped because they aren't files.

    Args:
        repository_root: The repository's root folder.

    Returns:
        The tracked ordinary files whose names end in ``.md`` in any case, and the
        tracked symbolic links and submodules with such names, each sorted.

    Raises:
        subprocess.CalledProcessError: If Git fails, for example outside a repository.

    """
    completed_process = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--stage"],  # noqa: S607
        cwd=repository_root,
        capture_output=True,
        check=True,
    )
    markdown_files: list[str] = []
    skipped_files: list[str] = []
    for entry in completed_process.stdout.decode("utf-8").split("\0"):
        if not entry:
            continue
        # Each entry is "<mode> <object> <stage>\t<path>".
        metadata, _, path = entry.partition("\t")
        if PurePosixPath(path).suffix.lower() != MARKDOWN_SUFFIX:
            continue
        if metadata.split(" ", 1)[0] in REGULAR_FILE_MODES:
            markdown_files.append(path)
        else:
            skipped_files.append(path)
    return sorted(set(markdown_files)), sorted(set(skipped_files))


def parse_exclusion_file(exclusion_text: str) -> list[ExclusionPattern]:
    """Read the patterns from an exclusion file, requiring a reason for each.

    A group is a run of non-blank lines: comment lines first, then patterns. Every
    pattern takes the comments at the top of its group as its reason, and a comment
    after a pattern in the same group starts a new reason for the patterns after it.
    A pattern is kept exactly as written, apart from a Windows line ending, because
    Git treats spaces as part of a pattern.

    Args:
        exclusion_text: The whole exclusion file.

    Returns:
        The patterns in file order.

    Raises:
        ExclusionFileError: If a pattern has no comment above it in its group, or
            starts or ends with whitespace, naming the line.

    """
    patterns: list[ExclusionPattern] = []
    reason_lines: list[str] = []
    previous_line_was_pattern = False
    for line_number, raw_line in enumerate(exclusion_text.splitlines(), start=1):
        line = raw_line.removesuffix("\r")
        if not line.strip():
            reason_lines = []
            previous_line_was_pattern = False
            continue
        if line.startswith("#"):
            if previous_line_was_pattern:
                reason_lines = []
            reason_lines.append(line.lstrip("#").strip())
            previous_line_was_pattern = False
            continue
        if line != line.strip():
            message = (
                f"line {line_number}: {line!r} starts or ends with whitespace, which "
                "Git would treat as part of the file name; remove it"
            )
            raise ExclusionFileError(message)
        if not any(reason_lines):
            message = (
                f"line {line_number}: '{line}' has no comment above it saying why "
                "its files are exempt"
            )
            raise ExclusionFileError(message)
        patterns.append(ExclusionPattern(line, line_number, " ".join(reason_lines)))
        previous_line_was_pattern = True
    return patterns


def files_ignored_by(
    repository_root: Path, exclusion_path: Path, markdown_files: Iterable[str]
) -> set[str]:
    """Return the Markdown files a .gitignore-format file excludes, as Git decides.

    Args:
        repository_root: The repository's root folder.
        exclusion_path: A file of patterns in ``.gitignore``'s format.
        markdown_files: The tracked Markdown files to consider.

    Returns:
        The given files that Git reports as excluded.

    Raises:
        subprocess.CalledProcessError: If Git fails.

    """
    completed_process = subprocess.run(  # noqa: S603
        [  # noqa: S607
            "git",
            "ls-files",
            "-z",
            "--cached",
            "--ignored",
            f"--exclude-from={exclusion_path.resolve()}",
        ],
        cwd=repository_root,
        capture_output=True,
        check=True,
    )
    ignored = set(completed_process.stdout.decode("utf-8").split("\0"))
    return ignored & set(markdown_files)


def exempt_markdown_files(
    repository_root: Path, markdown_files: Sequence[str]
) -> tuple[list[str], list[str]]:
    """Split the Markdown files into those the unwrap check reads and those exempt.

    Each pattern without ``!`` is first tried on its own, through the same Git
    mechanism, and must match at least one file. Then Git applies the whole file at
    once, so later patterns, including negations, override earlier ones.

    Args:
        repository_root: The repository's root folder.
        markdown_files: The tracked Markdown files.

    Returns:
        The files to check and the exempt files, each sorted.

    Raises:
        ExclusionFileError: If a pattern has no reason, has surrounding whitespace, or
            matches nothing.
        subprocess.CalledProcessError: If Git fails.

    """
    exclusion_path = repository_root / EXCLUSION_FILE_NAME
    if not exclusion_path.exists():
        return sorted(markdown_files), []
    patterns = parse_exclusion_file(exclusion_path.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as scratch_folder:
        single_pattern_path = Path(scratch_folder) / "pattern"
        for exclusion_pattern in patterns:
            if exclusion_pattern.pattern.startswith("!"):
                continue
            single_pattern_path.write_text(
                exclusion_pattern.pattern + "\n", encoding="utf-8"
            )
            if not files_ignored_by(
                repository_root, single_pattern_path, markdown_files
            ):
                message = (
                    f"line {exclusion_pattern.line_number}: "
                    f"'{exclusion_pattern.pattern}' matches no tracked Markdown file; "
                    "remove it, or fix it after a rename"
                )
                raise ExclusionFileError(message)
    exempt_files = files_ignored_by(repository_root, exclusion_path, markdown_files)
    checked_files = [path for path in markdown_files if path not in exempt_files]
    return sorted(checked_files), sorted(exempt_files)


def code_block_lines(tokens: Sequence[Token]) -> set[int]:
    """Return the 0-based line numbers inside fenced and indented code blocks.

    Args:
        tokens: The block tokens of a parsed file.

    Returns:
        Every line a code block covers, its fence lines included.

    """
    lines: set[int] = set()
    for token in tokens:
        if token.type in {"fence", "code_block"} and token.map is not None:
            lines.update(range(token.map[0], token.map[1]))
    return lines


def trailing_whitespace_problems(
    path: str, markdown_text: str, tokens: Sequence[Token]
) -> list[Problem]:
    """Find the lines that end in a space or tab, outside code blocks.

    Args:
        path: The file's path, for the report.
        markdown_text: The file's contents.
        tokens: The file's parsed block tokens.

    Returns:
        One problem per such line.

    """
    skipped_lines = code_block_lines(tokens)
    return [
        Problem(
            path,
            line_index + 1,
            "ends in whitespace; for a line break, end the line with a backslash",
        )
        for line_index, line in enumerate(markdown_text.splitlines())
        if line_index not in skipped_lines and line != line.rstrip(" \t")
    ]


def github_slug(heading_text: str) -> str:
    """Turn a heading's text into the anchor GitHub gives it, before deduplication.

    GitHub lowercases the text, removes every character that isn't a letter, a
    number, a combining mark, an underscore or other connector, a hyphen, or a space,
    and turns each space into a hyphen. Nothing is trimmed or collapsed, so "A -- B"
    becomes "a----b".

    Args:
        heading_text: The heading's text as rendered, without Markdown syntax.

    Returns:
        The anchor, without ``#``.

    """
    kept_characters = [
        character
        for character in heading_text.lower()
        if character in {"-", " "}
        or unicodedata.category(character)[0] in {"L", "N", "M"}
        or unicodedata.category(character) == "Pc"
    ]
    return "".join(kept_characters).replace(" ", "-")


def inline_text(inline_token: Token) -> str:
    """Return the text a heading renders, from its inline token.

    Args:
        inline_token: An ``inline`` token, holding the heading's content.

    Returns:
        The text of its words, code spans, and image descriptions, without markup.

    """
    parts: list[str] = []
    for child in inline_token.children or []:
        if child.type in {"text", "code_inline"}:
            parts.append(child.content)
        elif child.type == "image":
            parts.append(child.content)
    return "".join(parts)


def anchors_in(tokens: Sequence[Token]) -> Anchors:
    """Return every anchor a parsed Markdown file defines.

    Headings get GitHub's anchors in document order, each made unique the way
    GitHub's own slugger does: a heading whose anchor is taken gets ``-1``, ``-2``,
    and so on, skipping any already taken, so "Foo", "Foo-1", "Foo" gives "foo",
    "foo-1", "foo-2". Only headings take part in that numbering: an HTML anchor named
    "foo" doesn't turn a later "Foo" heading into "foo-1".

    Args:
        tokens: The file's parsed block tokens.

    Returns:
        The heading anchors and the HTML anchors, without ``#``.

    """
    occurrences: dict[str, int] = {}
    collector = AnchorCollector()
    for index, token in enumerate(tokens):
        if token.type == "heading_open" and index + 1 < len(tokens):
            base_slug = github_slug(inline_text(tokens[index + 1]))
            slug = base_slug
            while slug in occurrences:
                occurrences[base_slug] += 1
                slug = f"{base_slug}-{occurrences[base_slug]}"
            occurrences[slug] = 0
        if token.type == "html_block":
            collector.feed(token.content)
        for child in token.children or []:
            if child.type == "html_inline":
                collector.feed(child.content)
    collector.close()
    return Anchors(frozenset(occurrences), frozenset(collector.anchors))


def link_targets(tokens: Sequence[Token]) -> list[tuple[int, str]]:
    """Return every link and image destination, with the line its block starts on.

    Args:
        tokens: The file's parsed block tokens.

    Returns:
        ``(1-based line, destination)`` pairs, in document order. The destination is
        as the parser normalized it, so spaces are percent-encoded.

    """
    targets: list[tuple[int, str]] = []
    for token in tokens:
        if token.type != "inline" or token.map is None:
            continue
        for child in token.children or []:
            if child.type == "link_open":
                destination = child.attrGet("href")
            elif child.type == "image":
                destination = child.attrGet("src")
            else:
                continue
            if isinstance(destination, str):
                targets.append((token.map[0] + 1, destination))
    return targets


def tracked_paths_and_folders(repository_root: Path) -> set[str]:
    """Return every tracked path, and every folder that holds one.

    Args:
        repository_root: The repository's root folder.

    Returns:
        The paths, relative to the root with ``/`` separators; the root itself is
        the empty string.

    Raises:
        subprocess.CalledProcessError: If Git fails.

    """
    completed_process = subprocess.run(
        ["git", "ls-files", "-z", "--cached"],  # noqa: S607
        cwd=repository_root,
        capture_output=True,
        check=True,
    )
    paths: set[str] = {""}
    for tracked_path in completed_process.stdout.decode("utf-8").split("\0"):
        if not tracked_path:
            continue
        paths.add(tracked_path)
        paths.update(
            folder.as_posix()
            for folder in PurePosixPath(tracked_path).parents
            if folder.as_posix() != "."
        )
    return paths


def link_problems(
    path: str,
    tokens: Sequence[Token],
    repository_root: Path,
    anchors_of: dict[str, Anchors],
    tracked_paths: set[str],
) -> list[Problem]:
    """Check every repository link in one parsed Markdown file.

    A target starting with ``/`` is resolved from the repository root, as GitHub
    does; any other path from the file's own folder. A query string, such as
    ``?plain=1``, is GitHub's and is set aside. A target outside the repository is
    broken even if it exists on this machine, and so is one Git doesn't track,
    because neither will exist on GitHub. An anchor is checked only when it points
    into a tracked Markdown file; an anchor into another kind of file, such as a line
    number in source code, is GitHub's own.

    Args:
        path: The file's path, relative to the repository root.
        tokens: The file's parsed block tokens.
        repository_root: The repository's root folder, already resolved.
        anchors_of: Every tracked Markdown file's anchors, by path.
        tracked_paths: Every tracked path and the folders that hold them.

    Returns:
        The broken links, in document order.

    """
    problems: list[Problem] = []
    source_folder = (repository_root / path).parent
    for line_number, target in link_targets(tokens):
        if URL_SCHEME.match(target) or target.startswith("//"):
            continue
        path_and_query, _, anchor = target.partition("#")
        decoded_path = unquote(path_and_query.partition("?")[0])
        if not decoded_path:
            target_path = (repository_root / path).resolve()
        elif decoded_path.startswith("/"):
            target_path = (repository_root / decoded_path.lstrip("/")).resolve()
        else:
            target_path = (source_folder / decoded_path).resolve()
        if not target_path.is_relative_to(repository_root):
            problems.append(
                Problem(path, line_number, f"{target}: outside the repository")
            )
            continue
        target_key = target_path.relative_to(repository_root).as_posix()
        if target_key == ".":
            target_key = ""
        if target_key not in tracked_paths:
            problems.append(
                Problem(path, line_number, f"{target}: no such tracked file or folder")
            )
            continue
        if not anchor or target_key not in anchors_of:
            continue
        decoded_anchor = unquote(anchor)
        target_anchors = anchors_of[target_key]
        if (
            decoded_anchor not in target_anchors.custom
            and decoded_anchor.lower() not in target_anchors.headings
        ):
            problems.append(
                Problem(path, line_number, f"{target}: no heading or anchor named that")
            )
    return problems


def run_unwrap_markdown(
    repository_root: Path, unwrap_markdown: Path, files: Sequence[str]
) -> int:
    """Run unwrap-markdown's check on the files, in batches, after ``--``.

    Args:
        repository_root: The repository's root folder, where the paths start.
        unwrap_markdown: The path of ``unwrap_markdown.py``.
        files: The files to check.

    Returns:
        0 when every batch passed; 3, unwrap-markdown's own status for "a file has
        lines to join", when that was the only kind of failure; otherwise the first
        other status, which means the tool itself failed and takes priority, so a
        crash is never reported as a formatting problem.

    Raises:
        FileNotFoundError: If ``uv`` isn't installed.

    """
    statuses: list[int] = []
    for start in range(0, len(files), UNWRAP_BATCH_SIZE):
        batch = files[start : start + UNWRAP_BATCH_SIZE]
        completed_process = subprocess.run(  # noqa: S603
            [  # noqa: S607
                "uv",
                "run",
                "--no-project",
                "--python",
                UNWRAP_PYTHON_VERSION,
                "python",
                str(unwrap_markdown.resolve()),
                "--check",
                "--",
                *batch,
            ],
            cwd=repository_root,
            check=False,
        )
        statuses.append(completed_process.returncode)
    tool_failures = [status for status in statuses if status not in {0, 3}]
    if tool_failures:
        return tool_failures[0]
    return 3 if 3 in statuses else 0


def build_argument_parser() -> argparse.ArgumentParser:
    """Describe the command line.

    Returns:
        The parser for ``--root``, ``--unwrap-markdown``, and ``--skip-unwrap``.

    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--root",
        type=Path,
        default=Path.cwd(),
        help="repository root (default: the current directory)",
    )
    unwrap_group = parser.add_mutually_exclusive_group(required=True)
    unwrap_group.add_argument(
        "--unwrap-markdown",
        type=Path,
        help="path of python-text-tools' unwrap_markdown.py",
    )
    unwrap_group.add_argument(
        "--skip-unwrap",
        action="store_true",
        help="skip the unwrap check, running only the other two",
    )
    return parser


def main(argument_list: Sequence[str] | None = None) -> int:
    """Run every check and report what each found.

    Args:
        argument_list: The arguments, or None to read ``sys.argv``.

    Returns:
        0 when everything passes, 1 when a check finds a problem, 2 when the checks
        can't run.

    """
    arguments = build_argument_parser().parse_args(argument_list)
    repository_root = arguments.root.resolve()
    try:
        markdown_files, skipped_files = list_tracked_markdown(repository_root)
        checked_files, exempt_files = exempt_markdown_files(
            repository_root, markdown_files
        )
    except ExclusionFileError as exclusion_error:
        print(f"error: {EXCLUSION_FILE_NAME}: {exclusion_error}", file=sys.stderr)
        return EXIT_CANNOT_RUN
    except subprocess.CalledProcessError as git_error:
        print(f"error: git ls-files failed: {git_error.stderr!r}", file=sys.stderr)
        return EXIT_CANNOT_RUN
    for skipped_file in skipped_files:
        print(f"skipped (a symbolic link or submodule, not a file): {skipped_file}")
    for exempt_file in exempt_files:
        print(f"exempt from the unwrap and whitespace checks: {exempt_file}")
    print(
        f"{len(markdown_files)} tracked Markdown file(s); {len(checked_files)} checked "
        f"for unwrapping and trailing whitespace, {len(exempt_files)} exempt."
    )
    parser = make_parser()
    tokens_of: dict[str, list[Token]] = {}
    texts_of: dict[str, str] = {}
    for markdown_file in markdown_files:
        text = (repository_root / markdown_file).read_text(encoding="utf-8")
        texts_of[markdown_file] = text
        tokens_of[markdown_file] = parser.parse(text)
    anchors_of = {path: anchors_in(tokens) for path, tokens in tokens_of.items()}
    tracked_paths = tracked_paths_and_folders(repository_root)
    problems: list[Problem] = []
    for checked_file in checked_files:
        problems.extend(
            trailing_whitespace_problems(
                checked_file, texts_of[checked_file], tokens_of[checked_file]
            )
        )
    for markdown_file in markdown_files:
        problems.extend(
            link_problems(
                markdown_file,
                tokens_of[markdown_file],
                repository_root,
                anchors_of,
                tracked_paths,
            )
        )
    for problem in problems:
        print(f"{problem.path}:{problem.line_number}: {problem.message}")
    print(f"{len(problems)} whitespace or link problem(s).")
    unwrap_status = 0
    if arguments.skip_unwrap:
        print("The unwrap check was skipped (--skip-unwrap).")
    elif checked_files:
        try:
            unwrap_status = run_unwrap_markdown(
                repository_root, arguments.unwrap_markdown, checked_files
            )
        except FileNotFoundError:
            print("error: uv isn't installed; see CONTRIBUTING.md", file=sys.stderr)
            return EXIT_CANNOT_RUN
        if unwrap_status not in {0, 3}:
            print(f"error: unwrap-markdown exited {unwrap_status}", file=sys.stderr)
            return EXIT_CANNOT_RUN
    if unwrap_status == 3:
        print(
            "unwrap-markdown found lines to join. Run it with --write on the files it "
            "names, review the result, and commit it; if lines must stay separate, end "
            "each one except the last with a backslash (see docs/style/content.md)."
        )
    return EXIT_PROBLEMS_FOUND if problems or unwrap_status else 0


if __name__ == "__main__":
    sys.exit(main())
