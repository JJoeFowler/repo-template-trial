"""Apply this repository's GitHub settings from the files in .github/settings/.

Without ``--apply`` it only reads GitHub and lists what differs. With ``--apply``
it changes what differs, reads everything back, and fails if anything still
differs. It never deletes a ruleset. See docs/repository-setup.md.

Everything goes through ``gh api``, so the GitHub CLI's sign-in is used and no
token is read or stored here.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

SETTINGS_DIR = Path(__file__).resolve().parents[2] / ".github" / "settings"
REQUIRED_CHECK = "all checks"
REQUIRED_CHECK_APP = 15368  # GitHub Actions, as required by rulesets.json.
API_VERSION = "2026-03-10"
# The workflow that scans every pull request, forks' included. CodeQL's default setup
# doesn't scan those, so it's switched off and its results don't count.
CODEQL_WORKFLOW = ".github/workflows/codeql.yml"
# GitHub changes CodeQL's setup, and the workflow scans main, in the background.
CODE_SCANNING_ATTEMPTS = 30
CODE_SCANNING_WAIT_SECONDS = 10
# Settings switched on with PUT and off with DELETE, and the path of each.
SWITCHES = {
    "vulnerability_alerts": "vulnerability-alerts",
    "automated_security_fixes": "automated-security-fixes",
    "private_vulnerability_reporting": "private-vulnerability-reporting",
}
# The keys that say which item of a list an object is, so the same item is compared
# field by field: a rule, a required check, a scanning tool, or a bypass actor.
IDENTIFYING_KEYS = (("type",), ("context",), ("tool",), ("actor_type", "actor_id"))


class SettingsError(Exception):
    """A problem that stops the run, with a message for the person running it."""


class NotFoundError(SettingsError):
    """GitHub answered 404; only specific endpoints define this as off."""


# A call to GitHub's REST API: method, path, and a JSON body or None.
Api = Callable[[str, str, Any], Any]


def gh_api(method: str, path: str, body: Any = None) -> Any:
    """Call GitHub's REST API with the GitHub CLI.

    Args:
        method: The HTTP method.
        path: The path below the API's root, such as ``repos/owner/name``.
        body: A value to send as JSON, or None to send nothing.

    Returns:
        The decoded answer, or None when GitHub sent no body.

    Raises:
        NotFoundError: GitHub answered 404.
        SettingsError: The GitHub CLI is missing or the call failed.
    """
    gh = shutil.which("gh")
    if gh is None:
        message = "The GitHub CLI (gh) isn't installed or isn't on PATH."
        raise SettingsError(message)
    command = [
        gh,
        "api",
        "--method",
        method,
        path,
        "--hostname",
        "github.com",
        "--header",
        "Accept: application/vnd.github+json",
        "--header",
        f"X-GitHub-Api-Version: {API_VERSION}",
    ]
    if body is not None:
        command += ["--input", "-"]
    try:
        result = subprocess.run(  # noqa: S603 - fixed program, no shell
            command,
            input=None if body is None else json.dumps(body),
            capture_output=True,
            encoding="utf-8",
            check=False,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeError) as error:
        message = f"{method} {path}: GitHub CLI failed: {error}"
        raise SettingsError(message) from error
    if result.returncode != 0:
        message = f"{method} {path} failed: {result.stderr.strip()}"
        if "HTTP 404" in result.stderr:
            raise NotFoundError(message)
        raise SettingsError(message)
    try:
        return json.loads(result.stdout) if result.stdout.strip() else None
    except ValueError as error:
        message = f"{method} {path}: GitHub CLI did not return valid JSON."
        raise SettingsError(message) from error


def differences(wanted: Any, actual: Any, where: str) -> list[str]:
    """List how a live setting differs from the wanted one.

    Keys GitHub adds that the file doesn't name are ignored. Lists must hold the
    same items, in any order, so an extra rule or bypass actor is a difference.

    Args:
        wanted: The value from the settings file.
        actual: The value read from GitHub.
        where: What is being compared, used to name each difference.

    Returns:
        One line for each difference.
    """
    if isinstance(wanted, dict):
        if not isinstance(actual, dict):
            return [f"{where}: {actual!r} should be {wanted!r}"]
        return [
            line
            for key, value in wanted.items()
            for line in (
                differences(value, actual[key], f"{where}.{key}")
                if key in actual
                else [f"{where}.{key}: missing"]
            )
        ]
    if isinstance(wanted, list):
        if not isinstance(actual, list):
            return [f"{where}: {actual!r} should be {wanted!r}"]
        return _list_differences(wanted, actual, where)
    if type(wanted) is not type(actual) or wanted != actual:
        return [f"{where}: {actual!r} should be {wanted!r}"]
    return []


def _item_key(item: Any) -> str:
    """Name a list item by its identifying keys, or by its whole value."""
    if isinstance(item, dict):
        for keys in IDENTIFYING_KEYS:
            if all(key in item for key in keys):
                return " ".join(str(item[key]) for key in keys)
    return json.dumps(item, sort_keys=True)


def _list_differences(wanted: list[Any], actual: list[Any], where: str) -> list[str]:
    """Compare two lists whose order doesn't matter."""
    live = {_item_key(item): item for item in actual}
    expected = {_item_key(item): item for item in wanted}
    lines = []
    if len(live) != len(actual) or len(expected) != len(wanted):
        lines.append(f"{where}: duplicate list item identifiers")
    lines += [f"{where}: missing {key}" for key in expected if key not in live]
    extra = [key for key in live if key not in expected]
    lines += [f"{where}: has {key}, which the file doesn't" for key in extra]
    for key, item in expected.items():
        if key in live:
            lines += differences(item, live[key], f"{where}[{key}]")
    return lines


@dataclass
class Change:
    """One setting that differs, and the call that would fix it."""

    name: str
    details: list[str]
    method: str
    path: str
    body: Any


def _ruleset_inventory(
    api: Api, repo: str, wanted: list[dict[str, Any]]
) -> tuple[dict[tuple[str, str], int], list[str]]:
    """Find local rulesets by name and target; never select an ambiguous match.

    Extra rulesets are not owned by these files and can still restrict merging.
    GitHub permits at most 75 repository-level rulesets, so 100 covers them.
    """
    listed = api(
        "GET", f"repos/{repo}/rulesets?includes_parents=false&per_page=100", None
    )
    existing: dict[tuple[str, str], int] = {}
    wanted_keys = {(item["name"], item["target"]) for item in wanted}
    unmanaged = []
    for item in listed:
        key = (item["name"], item["target"])
        if key in existing:
            message = f"Ambiguous existing ruleset {key!r}; reconcile it on GitHub."
            raise SettingsError(message)
        existing[key] = item["id"]
        if key not in wanted_keys:
            unmanaged.append(
                f"{key[0]!r} ({key[1]}, id {item['id']}, "
                f"{item.get('enforcement', 'unknown')})"
            )
    return existing, unmanaged


def _ruleset_changes(
    api: Api,
    repo: str,
    wanted: list[dict[str, Any]],
    existing: dict[tuple[str, str], int],
) -> list[Change]:
    """Find local rulesets to create or replace; never delete other rulesets."""
    changes = []
    for ruleset in wanted:
        name = f"ruleset {ruleset['name']!r}"
        key = (ruleset["name"], ruleset["target"])
        if key not in existing:
            path = f"repos/{repo}/rulesets"
            changes.append(Change(name, ["doesn't exist yet"], "POST", path, ruleset))
            continue
        path = f"repos/{repo}/rulesets/{existing[key]}"
        lines = differences(ruleset, api("GET", path, None), name)
        if lines:
            changes.append(Change(name, lines, "PUT", path, ruleset))
    return changes


def _switch_is_on(api: Api, repo: str, setting: str) -> bool:
    """Read the endpoint's documented status, not a guessed truthy value.

    Alerts return 204/404, security updates 200/404, and private reporting
    returns an enabled boolean even when off. A private-reporting 404 is
    an error, not evidence of a disabled feature.
    """
    path = SWITCHES[setting]
    try:
        answer = api("GET", f"repos/{repo}/{path}", None)
    except NotFoundError:
        if setting == "private_vulnerability_reporting":
            raise
        return False
    if setting == "vulnerability_alerts" and answer is None:
        return True
    if (
        setting != "vulnerability_alerts"
        and isinstance(answer, dict)
        and type(answer.get("enabled")) is bool
    ):
        if setting == "automated_security_fixes" and answer.get("paused") is True:
            print("Warning: Dependabot security updates are enabled but paused.")
        return bool(answer["enabled"])
    message = f"Unexpected response from {path}; cannot determine its status."
    raise SettingsError(message)


def _repository_changes(api: Api, repo: str, wanted: dict[str, Any]) -> list[Change]:
    """Find settings changes in dependency order; disable updates before alerts."""
    changes = []
    base = f"repos/{repo}"
    lines = differences(wanted["repository"], api("GET", base, None), "repository")
    if lines:
        changes.append(Change("repository", lines, "PATCH", base, wanted["repository"]))
    enables = []
    disables = []
    for setting, path in SWITCHES.items():
        is_on = _switch_is_on(api, repo, setting)
        if wanted[setting] and not is_on:
            detail = [f"{setting}: off should be on"]
            enables.append(Change(setting, detail, "PUT", f"{base}/{path}", None))
        elif is_on and not wanted[setting]:
            detail = [f"{setting}: on should be off"]
            disables.append(Change(setting, detail, "DELETE", f"{base}/{path}", None))
    changes.extend(enables)
    changes.extend(reversed(disables))
    for setting, path in (
        ("workflow_permissions", "actions/permissions/workflow"),
        ("code_scanning_default_setup", "code-scanning/default-setup"),
    ):
        url = f"{base}/{path}"
        lines = differences(wanted[setting], api("GET", url, None), setting)
        if lines:
            method = "PATCH" if setting == "code_scanning_default_setup" else "PUT"
            changes.append(Change(setting, lines, method, url, wanted[setting]))
    return changes


def _read_settings(path: Path) -> Any:
    """Read a settings file, naming the file if it can't be read as JSON."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        message = (
            f"Can't read {path}: {error}. "
            "After a template update, look for conflict markers in it."
        )
        raise SettingsError(message) from error


def _load_settings(settings_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Read and validate the local configuration before any write.

    Check the shapes this script depends on, not GitHub's entire evolving API
    schema. GitHub still validates rule parameters and feature availability.
    """
    repository = _read_settings(settings_dir / "repository.json")
    rulesets = _read_settings(settings_dir / "rulesets.json")
    object_keys = {"repository", "workflow_permissions", "code_scanning_default_setup"}
    if (
        not isinstance(repository, dict)
        or set(repository) != object_keys | set(SWITCHES)
        or any(not isinstance(repository[key], dict) for key in object_keys)
        or any(type(repository[key]) is not bool for key in SWITCHES)
    ):
        message = "repository.json: expected settings objects and boolean switches."
        raise SettingsError(message)
    flags = (
        "allow_merge_commit",
        "allow_squash_merge",
        "allow_rebase_merge",
        "allow_auto_merge",
        "delete_branch_on_merge",
    )
    repo_values = repository["repository"]
    security = repo_values.get("security_and_analysis")
    workflow = repository["workflow_permissions"]
    scanning = repository["code_scanning_default_setup"]
    if (
        any(type(repo_values.get(key)) is not bool for key in flags)
        or not isinstance(security, dict)
        or any(
            not isinstance(security.get(key), dict)
            or security[key].get("status") not in ("enabled", "disabled")
            for key in ("secret_scanning", "secret_scanning_push_protection")
        )
        or workflow.get("default_workflow_permissions") not in ("read", "write")
        or type(workflow.get("can_approve_pull_request_reviews")) is not bool
        or scanning != {"state": "not-configured"}
    ):
        message = (
            "repository.json: missing or invalid managed setting. CodeQL's default "
            f"setup must be not-configured, because {CODEQL_WORKFLOW} scans instead."
        )
        raise SettingsError(message)
    if (
        repository["automated_security_fixes"]
        and not repository["vulnerability_alerts"]
    ):
        message = "repository.json: security updates require Dependabot alerts."
        raise SettingsError(message)
    if not isinstance(rulesets, list) or not rulesets:
        message = "rulesets.json: expected a list of rulesets."
        raise SettingsError(message)
    keys: set[tuple[str, str]] = set()
    for item in rulesets:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("name"), str)
            or item.get("target") not in ("branch", "tag")
            or item.get("enforcement") not in ("active", "disabled", "evaluate")
            or not isinstance(item.get("conditions"), dict)
            or not isinstance(item.get("rules"), list)
            or not isinstance(item.get("bypass_actors"), list)
            or any(
                not isinstance(rule, dict) or not isinstance(rule.get("type"), str)
                for rule in item["rules"]
            )
            or any(not isinstance(actor, dict) for actor in item["bypass_actors"])
        ):
            message = "rulesets.json: invalid ruleset structure."
            raise SettingsError(message)
        key = (item["name"], item["target"])
        if key in keys:
            message = f"rulesets.json: duplicate ruleset {key!r}."
            raise SettingsError(message)
        keys.add(key)
        if differences(item, item, f"ruleset {key!r}"):
            message = f"rulesets.json: duplicate list identifiers in {key!r}."
            raise SettingsError(message)
        if item["enforcement"] == "active":
            for rule in item["rules"]:
                if rule["type"] == "required_status_checks":
                    checks = rule.get("parameters", {}).get("required_status_checks")
                    if checks != [
                        {
                            "context": REQUIRED_CHECK,
                            "integration_id": REQUIRED_CHECK_APP,
                        }
                    ]:
                        message = (
                            "rulesets.json: check readiness only supports the "
                            "GitHub Actions 'all checks' requirement; update the "
                            "script before changing that requirement."
                        )
                        raise SettingsError(message)
    return repository, rulesets


def _repo_info(api: Api, repo: str) -> dict[str, Any]:
    """Verify the explicit GitHub.com target and administrative access."""
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo):
        message = "--repo must be an explicit GitHub.com owner/name."
        raise SettingsError(message)
    info = api("GET", f"repos/{repo}", None)
    if str(info.get("full_name", "")).casefold() != repo.casefold():
        message = f"GitHub returned a different repository for {repo}; stop and verify."
        raise SettingsError(message)
    if not info.get("permissions", {}).get("admin"):
        message = f"Your GitHub sign-in has no admin rights to {repo}."
        raise SettingsError(message)
    result: dict[str, Any] = info
    return result


def check_ready(api: Api, repo: str) -> str:
    """Require a successful GitHub Actions gate on the current main commit.

    A check from a different app or an old commit, or one that hasn't finished,
    can't satisfy the configured requirement. CI can run more than once on one
    commit, such as by hand from the Actions tab, and filter=latest returns
    each separate run, so every one it returns must have passed. Return the
    checked SHA for the code-scanning readiness check.
    """
    info = _repo_info(api, repo)
    if info["fork"]:
        message = f"{repo} is a fork; apply settings only to the upstream repository."
        raise SettingsError(message)
    if info["default_branch"] != "main":
        message = f"{repo}: the generated CI requires the default branch to be main."
        raise SettingsError(message)
    head = api("GET", f"repos/{repo}/commits/main", None)["sha"]
    query = urlencode(
        {
            "check_name": REQUIRED_CHECK,
            "app_id": REQUIRED_CHECK_APP,
            "filter": "latest",
            "per_page": 100,
        }
    )
    runs = api("GET", f"repos/{repo}/commits/{head}/check-runs?{query}", None)
    matching = [
        run
        for run in runs["check_runs"]
        if run.get("name") == REQUIRED_CHECK
        and (run.get("app") or {}).get("id") == REQUIRED_CHECK_APP
        and run.get("head_sha") == head
    ]
    incomplete = runs["total_count"] > len(runs["check_runs"])
    bad_runs = [
        run
        for run in matching
        if run.get("status") != "completed" or run.get("conclusion") != "success"
    ]
    if not matching or bad_runs or incomplete:
        details = [
            f"check run {run.get('id', 'unknown')}: "
            f"{run.get('status')}/{run.get('conclusion')}"
            for run in bad_runs
        ]
        if incomplete:
            details.append("the check response was incomplete")
        diagnostic = "; ".join(details) or "no matching check run"
        message = (
            f"main has no passing {REQUIRED_CHECK!r} run from GitHub Actions on its "
            "current commit, or not every matching run returned by GitHub passed. "
            f"Details: {diagnostic}. Fix the cause or rerun that run, then try again."
        )
        raise SettingsError(message)
    return str(head)


def _needs_codeql(change: Change) -> bool:
    """Identify a ruleset write that would actively require CodeQL."""
    return (
        isinstance(change.body, dict)
        and change.body.get("enforcement") == "active"
        and any(
            rule["type"] == "code_scanning"
            and any(
                tool.get("tool") == "CodeQL"
                for tool in rule["parameters"]["code_scanning_tools"]
            )
            for rule in change.body.get("rules", [])
        )
    )


def _codeql_analyzed(api: Api, repo: str, head: str) -> bool:
    """Say whether this repository's CodeQL workflow has analyzed `head`.

    GitHub answers 404 while there is no analysis at all. Results of CodeQL's
    default setup don't count: it leaves out pull requests from forks. This
    doesn't show that every language was scanned.

    Raises:
        SettingsError: The newest analysis in some category failed.
    """
    query = urlencode(
        {"ref": "refs/heads/main", "tool_name": "CodeQL", "per_page": 100}
    )
    try:
        analyses = api("GET", f"repos/{repo}/code-scanning/analyses?{query}", None)
    except NotFoundError:
        return False
    latest: dict[str, Any] = {}
    for item in analyses:
        if (
            item.get("ref") != "refs/heads/main"
            or item.get("commit_sha") != head
            or (item.get("tool") or {}).get("name") != "CodeQL"
            or not str(item.get("analysis_key")).startswith(f"{CODEQL_WORKFLOW}:")
        ):
            continue
        category = item["category"]
        # GitHub writes every time in UTC in one format, so text order is time order.
        if (
            category not in latest
            or item["created_at"] > latest[category]["created_at"]
        ):
            latest[category] = item
    if any(item.get("error") != "" for item in latest.values()):
        message = (
            "CodeQL's analysis of current main failed. Repository settings may be "
            "applied, but rulesets were not changed. Look at Code scanning on "
            "GitHub, fix the cause, then run again."
        )
        raise SettingsError(message)
    return bool(latest)


def _wait_for_codeql(
    api: Api, repo: str, head: str, sleep: Callable[[float], None]
) -> None:
    """Refuse to require CodeQL's results before it has analyzed main.

    Otherwise a scan that never works would block the very pull request that
    would fix it. A scan takes a minute or two, so wait for it.
    """
    if _codeql_analyzed(api, repo, head):
        return
    print(
        "Waiting for the CodeQL workflow to scan main; a scan takes a minute or two. "
        "If its last run failed because default setup was on, rerun it now ..."
    )
    for _ in range(CODE_SCANNING_ATTEMPTS):
        sleep(CODE_SCANNING_WAIT_SECONDS)
        if _codeql_analyzed(api, repo, head):
            return
    message = (
        f"No successful CodeQL analysis of current main from {CODEQL_WORKFLOW}. "
        "Repository settings may be applied, but rulesets were not changed. "
        "Look at that workflow's runs, rerun it on main, then run this again."
    )
    raise SettingsError(message)


def _write_changes(api: Api, changes: Sequence[Change]) -> None:
    """Apply an already planned group, reporting progress before each write."""
    for change in changes:
        print(f"Applying {change.name} ...")
        api(change.method, change.path, change.body)


def apply(
    api: Api,
    repo: str,
    repository: dict[str, Any],
    rulesets: list[dict[str, Any]],
    repository_changes: Sequence[Change],
    ruleset_changes: Sequence[Change],
    approved_unmanaged: Sequence[str],
    sleep: Callable[[float], None] = time.sleep,
) -> list[Change]:
    """Write and verify prerequisite settings before changing any ruleset.

    Poll configuration, not merely PATCH acceptance; then verify a real
    analysis before any active rule requiring CodeQL is written. Recheck the
    live ruleset plan before writing it. There is no transactional REST API:
    report partial failure rather than automatically undoing remote settings.
    """
    _write_changes(api, repository_changes)
    remaining = _repository_changes(api, repo, repository)
    for _ in range(CODE_SCANNING_ATTEMPTS):
        if not any(
            change.name == "code_scanning_default_setup" for change in remaining
        ):
            break
        sleep(CODE_SCANNING_WAIT_SECONDS)
        remaining = _repository_changes(api, repo, repository)
    if remaining:
        print("Repository settings did not take; rulesets were left unchanged.")
        return remaining

    existing, unmanaged = _ruleset_inventory(api, repo, rulesets)
    if set(unmanaged) != set(approved_unmanaged):
        message = "Unmanaged rulesets changed; preview again before applying."
        raise SettingsError(message)
    current = _ruleset_changes(api, repo, rulesets, existing)
    if current != list(ruleset_changes):
        message = "Rulesets changed since planning; preview and approve again."
        raise SettingsError(message)
    if current:
        head = check_ready(api, repo)
        if any(_needs_codeql(change) for change in current):
            _wait_for_codeql(api, repo, head, sleep)
        # Install the non-main rules first; the merge-blocking rule comes last.
        ordered = sorted(
            current, key=lambda change: change.body.get("target") == "branch"
        )
        for change in ordered:
            if change.body.get("target") == "branch" and check_ready(api, repo) != head:
                message = "main moved during apply; preview and verify the new commit."
                raise SettingsError(message)
            _write_changes(api, [change])
    existing, unmanaged = _ruleset_inventory(api, repo, rulesets)
    if set(unmanaged) != set(approved_unmanaged):
        message = "Unmanaged rulesets changed during apply; inspect them."
        raise SettingsError(message)
    return _repository_changes(api, repo, repository) + _ruleset_changes(
        api, repo, rulesets, existing
    )


def _report_unmanaged(
    unmanaged: Sequence[str], applying: bool, allow_unmanaged: bool
) -> None:
    """List untouched local policies and require explicit consent to coexist."""
    if unmanaged:
        print("Unmanaged local rulesets (not changed; may also restrict merges):")
        for item in unmanaged:
            print(f"  {item}")
        if applying and not allow_unmanaged:
            message = (
                "Review the unmanaged rulesets before applying; use "
                "--allow-unmanaged-rulesets only if their combination is intended."
            )
            raise SettingsError(message)


def _report(changes: Sequence[Change]) -> None:
    """Print each difference."""
    for change in changes:
        print(f"{change.name}:")
        for line in change.details:
            print(f"  {line}")


def main(argv: Sequence[str] | None = None, api: Api = gh_api) -> int:
    """Run the script.

    Args:
        argv: The arguments, or None to use the command line's.
        api: How to call GitHub.

    Returns:
        0 when GitHub matches the files or only a preview was asked for, 1 when
        something stopped the run or a setting didn't take.
    """
    parser = argparse.ArgumentParser(
        description="Apply the settings in .github/settings/."
    )
    parser.add_argument("--repo", required=True, help="the repository, as owner/name")
    parser.add_argument("--apply", action="store_true", help="make the changes")
    parser.add_argument("--settings-dir", type=Path, default=SETTINGS_DIR)
    parser.add_argument(
        "--allow-unmanaged-rulesets",
        action="store_true",
        help="apply after explicitly reviewing additional local rulesets",
    )
    arguments = parser.parse_args(argv)
    writing = False

    def tracked_api(method: str, path: str, body: Any = None) -> Any:
        """Remember attempted writes, including requests whose outcome is unknown."""
        nonlocal writing
        if method != "GET":
            writing = True
        return api(method, path, body)

    try:
        repository, rulesets = _load_settings(arguments.settings_dir)
        if arguments.apply:
            check_ready(api, arguments.repo)
        else:
            _repo_info(api, arguments.repo)
        existing, unmanaged = _ruleset_inventory(api, arguments.repo, rulesets)
        repository_changes = _repository_changes(api, arguments.repo, repository)
        ruleset_changes = _ruleset_changes(api, arguments.repo, rulesets, existing)
        changes = repository_changes + ruleset_changes
        _report_unmanaged(
            unmanaged, arguments.apply, arguments.allow_unmanaged_rulesets
        )
        if not changes:
            print(f"{arguments.repo} already matches the managed settings files.")
            return 0
        _report(changes)
        if not arguments.apply:
            print(
                f"\n{len(changes)} setting(s) differ. Nothing was changed; add --apply."
            )
            return 0
        remaining = apply(
            tracked_api,
            arguments.repo,
            repository,
            rulesets,
            repository_changes,
            ruleset_changes,
            unmanaged,
        )
    except (SettingsError, KeyError, TypeError, AttributeError, ValueError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        if writing:
            outcome = "Some settings may already be applied; run again to see."
        else:
            outcome = "Nothing was changed."
        print(outcome, file=sys.stderr)
        return 1
    if remaining:
        print("\nThese did not take:", file=sys.stderr)
        _report(remaining)
        return 1
    print(
        f"\nApplied and verified: {arguments.repo} matches the managed settings files."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
