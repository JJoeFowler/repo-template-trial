"""Tests for apply_settings.py, against a stand-in for GitHub."""

import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "apply_settings.py"
SPEC = importlib.util.spec_from_file_location("apply_settings", SCRIPT)
assert SPEC is not None
assert SPEC.loader is not None
settings = importlib.util.module_from_spec(SPEC)
sys.modules["apply_settings"] = settings
SPEC.loader.exec_module(settings)

REPO = "owner/name"
SETTINGS_DIR = settings.SETTINGS_DIR


def wanted_rulesets() -> list[dict[str, Any]]:
    """Read the rulesets the script applies, from the settings file itself."""
    text = (SETTINGS_DIR / "rulesets.json").read_text(encoding="utf-8")
    rulesets: list[dict[str, Any]] = json.loads(text)
    return rulesets


class FakeGitHub:
    """A new repository with GitHub's defaults that remembers what's applied."""

    def __init__(self) -> None:
        """Start as GitHub leaves a new repository: nothing protected."""
        self.fork = False
        self.admin = True
        self.check_conclusion = "success"
        self.check_app = 15368
        self.check_status = "completed"
        self.head = "a" * 40
        self.check_head = self.head
        self.check_name = "all checks"
        self.default_branch = "main"
        self.codeql_analysis_ready = True
        self.analysis_head = self.head
        self.analysis_error = ""
        self.analysis_created = "2026-01-02T00:00:00Z"
        self.other_analyses: list[dict[str, Any]] = []
        self.other_check_runs: list[dict[str, Any]] = []
        self.reads: list[str] = []
        self.ignored: set[str] = set()
        self.refused: set[str] = set()
        self.code_scanning_delay = 0
        self.first_scan_delay = 0
        self.writes: list[tuple[str, str]] = []
        self.rulesets: dict[int, dict[str, Any]] = {}
        self.switches: set[str] = set()
        self.repository: dict[str, Any] = {"allow_merge_commit": True}
        self.workflow: dict[str, Any] = {"default_workflow_permissions": "write"}
        self.code_scanning: dict[str, Any] = {"state": "not-configured"}

    def __call__(self, method: str, path: str, body: Any = None) -> Any:
        """Answer one API call, recording every call that would write."""
        rest = path.removeprefix(f"repos/{REPO}").lstrip("/")
        if method != "GET":
            if rest in self.refused:
                message = f"{method} {path} failed: HTTP 422"
                raise settings.SettingsError(message)
            self.writes.append((method, rest))
            if rest.split("/")[0] not in self.ignored:
                self._write(method, rest, body)
            return None
        self.reads.append(rest)
        return copy.deepcopy(self._read(rest))

    def _read(self, rest: str) -> Any:
        if not rest:
            permissions = {"admin": self.admin}
            info = {
                "fork": self.fork,
                "default_branch": self.default_branch,
                "full_name": REPO,
                "permissions": permissions,
            }
            return info | self.repository
        if rest == "commits/main":
            return {"sha": self.head}
        if rest.startswith(f"commits/{self.head}/check-runs?"):
            return {
                "total_count": 1 + len(self.other_check_runs),
                "check_runs": [
                    {
                        "name": self.check_name,
                        "status": self.check_status,
                        "conclusion": self.check_conclusion,
                        "head_sha": self.check_head,
                        "app": {"id": self.check_app, "slug": "github-actions"},
                    },
                    *self.other_check_runs,
                ],
            }
        if rest.startswith("code-scanning/analyses?"):
            if not self.codeql_analysis_ready or self.code_scanning_delay:
                raise settings.NotFoundError(rest)
            return [
                {
                    "ref": "refs/heads/main",
                    "commit_sha": self.analysis_head,
                    "tool": {"name": "CodeQL"},
                    "error": self.analysis_error,
                    "category": "python",
                    "created_at": self.analysis_created,
                },
                *self.other_analyses,
            ]
        if rest.startswith("rulesets?"):
            return [
                {"id": number, "name": item["name"], "target": item["target"]}
                for number, item in self.rulesets.items()
            ]
        if rest.startswith("rulesets/"):
            return self.rulesets[int(rest.split("/")[1])]
        if rest == "private-vulnerability-reporting":
            return {"enabled": rest in self.switches}
        if rest in ("vulnerability-alerts", "automated-security-fixes"):
            if rest not in self.switches:
                raise settings.NotFoundError(rest)
            return (
                None
                if rest == "vulnerability-alerts"
                else {"enabled": True, "paused": False}
            )
        if rest == "actions/permissions/workflow":
            return self.workflow
        assert rest == "code-scanning/default-setup"
        if self.code_scanning["state"] == "configured" and self.code_scanning_delay:
            self.code_scanning_delay -= 1
            return {"state": "not-configured"}
        if self.code_scanning["state"] == "configured" and self.first_scan_delay:
            self.first_scan_delay -= 1
            return self.code_scanning | {"updated_at": None}
        return self.code_scanning

    def _write(self, method: str, rest: str, body: Any) -> None:
        if rest == "rulesets":
            if body["name"] == "main":
                assert self.code_scanning["state"] == "configured"
                assert self.code_scanning_delay == 0
                assert self.first_scan_delay == 0
                assert self.codeql_analysis_ready
                assert self.analysis_head == self.head
                assert self.analysis_error == ""
            self.rulesets[len(self.rulesets) + 1] = body | {
                "id": len(self.rulesets) + 1
            }
        elif rest.startswith("rulesets/"):
            self.rulesets[int(rest.split("/")[1])] = body
        elif rest in settings.SWITCHES.values():
            if method == "DELETE":
                self.switches.discard(rest)
            else:
                self.switches.add(rest)
        elif not rest:
            self.repository.update(body)
        elif rest == "actions/permissions/workflow":
            self.workflow.update(body)
        else:
            self.code_scanning.update(body)
            self.code_scanning["updated_at"] = "2026-01-01T00:00:00Z"


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the number of tries for CodeQL, but not the time between them."""
    monkeypatch.setattr(settings, "CODE_SCANNING_WAIT_SECONDS", 0)


def run(github: FakeGitHub, *extra: str) -> int:
    """Run the script against the stand-in and return its exit code."""
    code: int = settings.main(["--repo", REPO, *extra], api=github)
    return code


def test_preview_changes_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    """Without --apply, nothing is written to GitHub."""
    # Arrange: a new repository, where everything differs.
    github = FakeGitHub()

    # Act: preview only.
    code = run(github)

    # Assert: it succeeded, wrote nothing, and said so.
    assert code == 0
    assert github.writes == []
    assert "Nothing was changed" in capsys.readouterr().out


def test_apply_sets_everything_then_a_second_run_changes_nothing() -> None:
    """Applying twice leaves four rulesets and writes nothing the second time."""
    # Arrange: a new repository.
    github = FakeGitHub()

    # Act: apply once.
    first = run(github, "--apply")

    # Assert: every ruleset and switch is in place.
    assert first == 0
    assert [item["name"] for item in github.rulesets.values()] == [
        "Release Tags",
        "Archive Tags",
        "Release Tag Creation",
        "main",
    ]
    assert github.switches == set(settings.SWITCHES.values())

    # Act: apply again.
    github.writes.clear()
    second = run(github, "--apply")

    # Assert: it found nothing to do.
    assert second == 0
    assert github.writes == []


def test_rulesets_are_applied_after_the_features_they_require() -> None:
    """CodeQL is on before a ruleset starts requiring its results."""
    # Arrange: a new repository.
    github = FakeGitHub()

    # Act: apply.
    run(github, "--apply")

    # Assert: the order of the writes.
    paths = [path for _, path in github.writes]
    assert paths.index("code-scanning/default-setup") < paths.index("rulesets")
    assert github.rulesets[4]["name"] == "main"
    assert any(path.startswith("code-scanning/analyses?") for path in github.reads)


def test_a_changed_ruleset_is_updated_in_place() -> None:
    """A rule added by hand is removed by updating, not by adding a ruleset."""
    # Arrange: an applied repository where someone then added a rule.
    github = FakeGitHub()
    run(github, "--apply")
    main_id = next(i for i, rule in github.rulesets.items() if rule["name"] == "main")
    github.rulesets[main_id]["rules"].append({"type": "required_signatures"})
    github.writes.clear()

    # Act: apply again.
    code = run(github, "--apply")

    # Assert: one update, and still four rulesets.
    assert code == 0
    assert github.writes == [("PUT", f"rulesets/{main_id}")]
    assert len(github.rulesets) == 4


def test_an_extra_bypass_actor_is_reported() -> None:
    """Someone allowed to bypass the rules is never overlooked."""
    # Arrange: a live ruleset that lets administrators bypass it.
    main = wanted_rulesets()[0]
    live = main | {"bypass_actors": [{"actor_id": 5, "actor_type": "RepositoryRole"}]}

    # Act: compare.
    lines = settings.differences(main, live, "main")

    # Assert: exactly that difference.
    assert len(lines) == 1
    assert "bypass_actors" in lines[0]


def test_keys_github_adds_and_list_order_are_not_differences() -> None:
    """What GitHub adds or reorders doesn't make a ruleset look changed."""
    # Arrange: the same ruleset as GitHub would send it back.
    main = wanted_rulesets()[0]
    live: dict[str, Any] = copy.deepcopy(main)
    live.update(id=7, created_at="2026-01-01")
    live["rules"].reverse()
    live["rules"][0]["parameters"]["added_by_github_later"] = True

    # Act and assert: no differences.
    assert settings.differences(main, live, "main") == []


@pytest.mark.parametrize(
    "item",
    [
        {"context": "all checks", "integration_id": 1},
        {"tool": "CodeQL", "alerts_threshold": "errors"},
        {"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"},
    ],
)
def test_a_key_github_adds_to_a_list_item_is_not_a_difference(
    item: dict[str, Any],
) -> None:
    """Checks, tools, and bypass actors are compared by the fields the file names."""
    # Arrange: the same item with a field GitHub added.
    live = item | {"added_by_github_later": True}

    # Act and assert: no differences.
    assert settings.differences([item], [live], "items") == []


def test_a_changed_field_of_a_list_item_is_named() -> None:
    """A bypass actor whose mode changed is reported by that field."""
    # Arrange: the same actor with another bypass mode.
    actor = {"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}
    live = actor | {"bypass_mode": "pull_request"}

    # Act: compare.
    lines = settings.differences([actor], [live], "bypass_actors")

    # Assert: one difference, naming the actor and the field.
    assert len(lines) == 1
    assert "[RepositoryRole 5].bypass_mode" in lines[0]


def test_a_feature_the_file_turns_off_is_turned_off(tmp_path: Path) -> None:
    """A security feature set to false is switched off, not ignored."""
    # Arrange: everything applied, then a file that turns one feature off.
    github = FakeGitHub()
    run(github, "--apply")
    github.writes.clear()
    for name in ("repository.json", "rulesets.json"):
        text = (SETTINGS_DIR / name).read_text(encoding="utf-8")
        changed = text.replace(
            '"automated_security_fixes": true', '"automated_security_fixes": false'
        )
        (tmp_path / name).write_text(changed, encoding="utf-8")

    # Act: apply the changed files.
    code = run(github, "--apply", "--settings-dir", str(tmp_path))

    # Assert: that feature alone was switched off.
    assert code == 0
    assert github.writes == [("DELETE", "automated-security-fixes")]
    assert "automated-security-fixes" not in github.switches


def test_a_settings_file_with_conflict_markers_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A file a template update left unmerged stops the run with its name."""
    # Arrange: one good file, and one with a conflict marker.
    text = (SETTINGS_DIR / "repository.json").read_text(encoding="utf-8")
    (tmp_path / "repository.json").write_text(text, encoding="utf-8")
    (tmp_path / "rulesets.json").write_text("<<<<<<< before\n[]", encoding="utf-8")

    # Act: preview.
    code = run(FakeGitHub(), "--settings-dir", str(tmp_path))

    # Assert: stopped, naming the file.
    assert code == 1
    assert "rulesets.json" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("attribute", "value", "message"),
    [
        ("fork", True, "is a fork"),
        ("admin", False, "no admin rights"),
        ("check_conclusion", "failure", "no passing 'all checks' run"),
        ("check_conclusion", "skipped", "no passing"),
        ("check_app", 999, "no passing"),
        ("check_status", "in_progress", "no passing"),
        ("check_head", "b" * 40, "no passing"),
        ("check_name", "other check", "no passing"),
        ("default_branch", "develop", "default branch to be main"),
    ],
)
def test_apply_refuses_a_repository_that_is_not_ready(
    attribute: str, value: object, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """A fork, a missing right, or a failing check stops the run first."""
    # Arrange: a repository with one thing wrong.
    github = FakeGitHub()
    setattr(github, attribute, value)

    # Act: try to apply.
    code = run(github, "--apply")

    # Assert: refused, with nothing written and the reason given.
    assert code == 1
    assert github.writes == []
    error = capsys.readouterr().err
    assert message in error
    assert "Nothing was changed" in error


def test_a_failure_partway_says_settings_may_be_applied(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """When a write fails after others went through, the message says so."""
    # Arrange: GitHub refuses the rulesets, which come last.
    github = FakeGitHub()
    github.refused = {"rulesets"}

    # Act: apply.
    code = run(github, "--apply")

    # Assert: earlier writes happened, and the message warns of them.
    assert code == 1
    assert github.writes != []
    assert "may already be applied" in capsys.readouterr().err


def test_apply_waits_for_code_scanning_to_finish() -> None:
    """CodeQL finishing after a few reads counts as applied."""
    # Arrange: GitHub reports CodeQL as off for two reads after the change.
    github = FakeGitHub()
    github.code_scanning_delay = 2

    # Act: apply.
    code = run(github, "--apply")

    # Assert: it waited, then succeeded.
    assert code == 0
    assert github.code_scanning_delay == 0


def test_apply_waits_for_the_first_scan(capsys: pytest.CaptureFixture[str]) -> None:
    """Setup reads as configured at once, but the rulesets wait for the scan."""
    # Arrange: as GitHub does, leave the setup's time empty for a few reads.
    github = FakeGitHub()
    github.first_scan_delay = 4

    # Act: apply once.
    code = run(github, "--apply")

    # Assert: it said it was waiting, and finished in the same run.
    assert code == 0
    assert github.first_scan_delay == 0
    assert "Waiting for CodeQL" in capsys.readouterr().out
    assert len(github.rulesets) == 4


def test_a_setting_that_does_not_take_fails_the_run(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A change GitHub accepts but never makes is reported as a failure."""
    # Arrange: GitHub ignores the CodeQL change, and there is no waiting.
    github = FakeGitHub()
    github.ignored = {"code-scanning"}
    monkeypatch.setattr(settings, "CODE_SCANNING_ATTEMPTS", 2)

    # Act: apply.
    code = run(github, "--apply")

    # Assert: the read-back caught it.
    assert code == 1
    output = capsys.readouterr()
    assert "did not take" in output.err
    assert "rulesets were left unchanged" in output.out
    assert not github.rulesets


def test_a_failed_call_stops_the_run(capsys: pytest.CaptureFixture[str]) -> None:
    """An error from GitHub ends the run with its message, not a traceback."""

    # Arrange: every call is refused.
    def failing(method: str, path: str, body: Any = None) -> Any:
        message = f"{method} {path} failed: HTTP 403"
        raise settings.SettingsError(message)

    # Act: preview.
    code = settings.main(["--repo", REPO], api=failing)

    # Assert: the failure and its cause are reported.
    assert code == 1
    assert "HTTP 403" in capsys.readouterr().err


def test_the_required_check_is_the_one_the_workflow_reports() -> None:
    """Requiring a check name the workflow never reports would block merges."""
    # Arrange: the workflow and the branch ruleset's check rule.
    workflow = SCRIPT.parents[2] / ".github" / "workflows" / "ci.yml"
    rules = wanted_rulesets()[0]["rules"]

    # Act: find the required names.
    checks = next(r for r in rules if r["type"] == "required_status_checks")
    contexts = [c["context"] for c in checks["parameters"]["required_status_checks"]]

    # Assert: one name, the same everywhere.
    assert f"name: {settings.REQUIRED_CHECK}" in workflow.read_text(encoding="utf-8")
    assert contexts == [settings.REQUIRED_CHECK]


def fake_gh(
    monkeypatch: pytest.MonkeyPatch, returncode: int, stdout: str, stderr: str
) -> list[dict[str, Any]]:
    """Replace the GitHub CLI with a fixed answer, and record how it's called."""
    calls: list[dict[str, Any]] = []

    def fake_run(command: list[str], **options: Any) -> Any:
        calls.append({"command": command, "input": options["input"]})
        return subprocess.CompletedProcess(command, returncode, stdout, stderr)

    monkeypatch.setattr(settings.shutil, "which", lambda _: "gh")
    monkeypatch.setattr(settings.subprocess, "run", fake_run)
    return calls


def test_gh_api_sends_json_and_decodes_the_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The body reaches the GitHub CLI as JSON, and its answer is decoded."""
    # Arrange: a CLI that answers with an object.
    calls = fake_gh(monkeypatch, 0, '{"id": 7}', "")

    # Act: send a body.
    answer = settings.gh_api("POST", "repos/owner/name/rulesets", {"name": "main"})

    # Assert: the method, the path, the body, and the decoded answer.
    assert answer == {"id": 7}
    command = calls[0]["command"]
    assert command[1:5] == ["api", "--method", "POST", "repos/owner/name/rulesets"]
    assert json.loads(calls[0]["input"]) == {"name": "main"}
    assert "--hostname" in command
    assert command[command.index("--hostname") + 1] == "github.com"
    assert "X-GitHub-Api-Version: 2026-03-10" in command


def test_gh_api_returns_none_for_an_empty_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A success with no body, as Dependabot alerts give, is None."""
    # Arrange: a CLI that succeeds and prints nothing.
    fake_gh(monkeypatch, 0, "", "")

    # Act and assert.
    assert settings.gh_api("GET", "repos/owner/name/vulnerability-alerts") is None


@pytest.mark.parametrize(
    ("status", "is_not_found"), [("HTTP 404", True), ("HTTP 403", False)]
)
def test_gh_api_tells_not_found_from_other_failures(
    monkeypatch: pytest.MonkeyPatch, status: str, is_not_found: bool
) -> None:
    """Only a 404 means a feature is off; any other failure stops the run."""
    # Arrange: a CLI that fails with that status.
    fake_gh(monkeypatch, 1, "", f"gh: no ({status})")

    # Act: call it.
    with pytest.raises(settings.SettingsError) as caught:
        settings.gh_api("GET", "repos/owner/name")

    # Assert: the kind of error, and GitHub's own words.
    assert isinstance(caught.value, settings.NotFoundError) is is_not_found
    assert status in str(caught.value)


@pytest.mark.parametrize(
    ("attribute", "value", "reason"),
    [
        ("codeql_analysis_ready", False, "No successful CodeQL analysis"),
        ("first_scan_delay", 1000, "No successful CodeQL analysis"),
        ("analysis_head", "b" * 40, "No successful CodeQL analysis"),
        ("analysis_error", "extraction failed", "analysis of current main failed"),
    ],
)
def test_no_main_analysis_leaves_rulesets_unwritten(
    attribute: str, value: object, reason: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Configured is not enough when CodeQL has no valid current-main analysis."""
    # Arrange: the expected setup can succeed, but analysis evidence is absent,
    # obsolete, or unsuccessful.
    github = FakeGitHub()
    setattr(github, attribute, value)

    # Act: try to apply the configuration and protections.
    code = run(github, "--apply")

    # Assert: configuration may have changed, but no rule is activated.
    assert code == 1
    assert github.code_scanning["state"] == "configured"
    assert github.rulesets == {}
    assert reason in capsys.readouterr().err


@pytest.mark.parametrize(("conclusion", "code"), [("success", 0), ("failure", 1)])
def test_every_run_of_the_check_on_main_must_pass(
    conclusion: str, code: int, capsys: pytest.CaptureFixture[str]
) -> None:
    """CI started by hand adds a second run, which must not block or be ignored."""
    # Arrange: a second finished run of the same check on the same commit.
    github = FakeGitHub()
    github.other_check_runs = [
        {
            "id": 123456,
            "name": "all checks",
            "status": "completed",
            "conclusion": conclusion,
            "head_sha": github.head,
            "app": {"id": 15368, "slug": "github-actions"},
        }
    ]

    # Act: apply.
    result = run(github, "--apply")

    # Assert: two passing runs are fine, and one failing run stops everything.
    assert result == code
    assert bool(github.writes) is (code == 0)
    if conclusion == "failure":
        assert "check run 123456: completed/failure" in capsys.readouterr().err


def test_an_analysis_recorded_before_setup_finished_counts() -> None:
    """GitHub dates a new setup's first analyses before it marks setup finished."""
    # Arrange: an analysis of the current commit, dated before the setup.
    github = FakeGitHub()
    github.analysis_created = "2025-12-31T00:00:00Z"

    # Act: apply.
    code = run(github, "--apply")

    # Assert: the rulesets were applied.
    assert code == 0
    assert len(github.rulesets) == 4


def test_unmanaged_ruleset_requires_explicit_acknowledgement(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A differently named legacy rule is not silently ignored or replaced."""
    # Arrange: a pre-existing local rule with a different name.
    github = FakeGitHub()
    legacy = {
        "name": "Legacy",
        "target": "branch",
        "enforcement": "active",
        "rules": [{"type": "required_signatures"}],
    }
    github.rulesets[1] = copy.deepcopy(legacy)

    # Act: preview, then attempt the unacknowledged application.
    assert run(github) == 0
    assert "Legacy" in capsys.readouterr().out
    code = run(github, "--apply")

    # Assert: no writes until the operator reviews the combined protections.
    assert code == 1
    assert github.writes == []
    assert github.rulesets[1] == legacy
    assert "Unmanaged" in capsys.readouterr().out

    # Act and assert: explicit acknowledgment permits applying only managed rules.
    # The legacy rule is left byte-for-byte unchanged.
    assert run(github, "--apply", "--allow-unmanaged-rulesets") == 0
    assert github.rulesets[1] == legacy


def test_duplicate_live_rulesets_refuse_ambiguous_update() -> None:
    """Two matching rulesets must never let a dictionary pick one arbitrarily."""
    # Arrange: two rulesets with the same name and target.
    github = FakeGitHub()
    github.rulesets[1] = {"name": "main", "target": "branch"}
    github.rulesets[2] = {"name": "main", "target": "branch"}

    # Act: application must stop before writes.
    code = run(github, "--apply")

    # Assert: neither ambiguous ruleset was touched.
    assert code == 1
    assert github.writes == []


def test_duplicate_list_items_do_not_compare_equal() -> None:
    """A repeated required check cannot hide an unexpected integration ID."""
    # Arrange: an extra record with the same identity but a different app.
    wanted = [{"context": "all checks", "integration_id": 15368}]
    actual = [{"context": "all checks", "integration_id": 1}, *wanted]

    # Act: compare the repeated live records.
    lines = settings.differences(wanted, actual, "checks")

    # Assert: there is a difference even though the last item matches.
    assert any("duplicate" in line for line in lines)


def test_missing_null_is_not_equal() -> None:
    """A missing required field is different from an explicit null value."""
    # Arrange and act: compare a named null to an absent key.
    lines = settings.differences({"field": None}, {}, "settings")

    # Assert: the unset field is named.
    assert lines == ["settings.field: missing"]


def test_private_reporting_404_is_an_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A reporting endpoint failure is not evidence that reporting is disabled."""
    # Arrange: all other calls have normal stand-in responses.
    github = FakeGitHub()

    def api(method: str, path: str, body: Any) -> Any:
        if method == "GET" and path.endswith("/private-vulnerability-reporting"):
            message = "HTTP 404"
            raise settings.NotFoundError(message)
        return github(method, path, body)

    # Act: an unexpected 404 is encountered during application planning.
    code = settings.main(["--repo", REPO, "--apply"], api=api)

    # Assert: the operator sees the error and no settings were written.
    assert code == 1
    assert github.writes == []
    assert "HTTP 404" in capsys.readouterr().err


def test_disable_updates_before_alerts(tmp_path: Path) -> None:
    """Disabling alerts and security updates handles dependent features first."""
    # Arrange: all features are on; the desired configuration disables all three.
    github = FakeGitHub()
    assert run(github, "--apply") == 0
    github.writes.clear()
    configuration = json.loads((SETTINGS_DIR / "repository.json").read_text())
    for key in (
        "vulnerability_alerts",
        "automated_security_fixes",
        "private_vulnerability_reporting",
    ):
        configuration[key] = False
    (tmp_path / "repository.json").write_text(
        json.dumps(configuration), encoding="utf-8"
    )
    (tmp_path / "rulesets.json").write_bytes(
        (SETTINGS_DIR / "rulesets.json").read_bytes()
    )

    # Act: apply the independent desired values.
    code = run(github, "--apply", "--settings-dir", str(tmp_path))

    # Assert: updates are disabled before their prerequisite; reporting is also off.
    assert code == 0
    assert github.writes == [
        ("DELETE", "private-vulnerability-reporting"),
        ("DELETE", "automated-security-fixes"),
        ("DELETE", "vulnerability-alerts"),
    ]
    assert github.switches == set()


@pytest.mark.parametrize(
    "changes",
    [
        {"vulnerability_alerts": False, "automated_security_fixes": True},
        {"vulnerability_alerts": "false"},
        {"code_scanning_default_setup": {"state": "not-configured"}},
    ],
)
def test_invalid_switch_settings_refuse_every_write(
    tmp_path: Path, changes: dict[str, Any]
) -> None:
    """Reject inconsistent or string-valued switches before mutating GitHub."""
    # Arrange: valid files except for the independently supplied bad values.
    github = FakeGitHub()
    configuration = json.loads((SETTINGS_DIR / "repository.json").read_text())
    configuration.update(changes)
    (tmp_path / "repository.json").write_text(
        json.dumps(configuration), encoding="utf-8"
    )
    (tmp_path / "rulesets.json").write_bytes(
        (SETTINGS_DIR / "rulesets.json").read_bytes()
    )

    # Act: try to apply.
    code = run(github, "--apply", "--settings-dir", str(tmp_path))

    # Assert: malformed or contradictory settings cannot leave partial changes.
    assert code == 1
    assert github.writes == []


def test_gh_api_invalid_json_stops_cleanly(monkeypatch: pytest.MonkeyPatch) -> None:
    """A successful CLI exit with an invalid response is still a read failure."""
    # Arrange: the CLI returns a non-JSON body.
    fake_gh(monkeypatch, 0, "<html>", "")

    # Act and assert: the failure names the API operation.
    with pytest.raises(settings.SettingsError, match="did not return valid JSON"):
        settings.gh_api("GET", "repos/owner/name")


def test_readiness_queries_use_the_exact_ref_and_filters() -> None:
    """The preflight asks the actual GitHub endpoints for the expected results."""
    # Arrange and act: exercise the current-main and analysis preflights.
    github = FakeGitHub()
    assert run(github, "--apply") == 0

    # Assert the REST query strings independently of the script constants.
    assert (
        "commits/"
        + "a" * 40
        + "/check-runs?check_name=all+checks&app_id=15368&filter=latest&per_page=100"
    ) in github.reads
    assert (
        "code-scanning/analyses?ref=refs%2Fheads%2Fmain&tool_name=CodeQL&per_page=100"
    ) in github.reads


@pytest.mark.parametrize(
    ("created_at", "error", "category", "result"),
    [
        ("2026-01-01T00:00:00Z", "old failure", "python", 0),
        ("2026-01-03T00:00:00Z", "new failure", "python", 1),
        ("2026-01-01T00:00:00Z", "failed extraction", "actions", 1),
    ],
)
def test_analysis_readiness_checks_the_latest_result_per_category(
    created_at: str, error: str, category: str, result: int
) -> None:
    """Ignore a superseded result but reject a failed latest result in any category."""
    # Arrange: two independently specified analysis records for main.
    github = FakeGitHub()
    github.other_analyses = [
        {
            "ref": "refs/heads/main",
            "commit_sha": "a" * 40,
            "tool": {"name": "CodeQL"},
            "created_at": created_at,
            "error": error,
            "category": category,
        }
    ]

    # Act and assert: a superseded failure does not block; an active failure does.
    assert run(github, "--apply") == result
    assert bool(github.rulesets) is (result == 0)


def test_incomplete_check_run_response_refuses_apply() -> None:
    """Do not trust a successful first page if additional runs were omitted."""
    # Arrange: the API says a result is missing from the returned page.
    github = FakeGitHub()

    def partial_api(method: str, path: str, body: Any = None) -> Any:
        """Return the ordinary response, but advertise an omitted check."""
        response = github(method, path, body)
        if method == "GET" and "/check-runs?" in path:
            response["total_count"] += 1
        return response

    # Act and assert: the incomplete response blocks all writes.
    assert settings.main(["--repo", REPO, "--apply"], api=partial_api) == 1
    assert github.writes == []
