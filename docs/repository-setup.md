# Setting up this repository on GitHub

GitHub settings are not part of the Git repository. Apply them separately after the initial setup commit is on `main` and its `all checks` job has passed. Do not begin normal work until the protection has been verified. The settings are intended for public repositories on GitHub.com; private repositories may require paid features.

## Before applying

Install [uv](https://docs.astral.sh/uv/) and the [GitHub CLI](https://cli.github.com/). Sign in to GitHub.com (`gh auth login --hostname github.com` if needed, then `gh auth status --hostname github.com`). Use an account with administrator access to the target and a token with the permissions needed by the [repository](https://docs.github.com/en/rest/repos/repos), [ruleset](https://docs.github.com/en/rest/repos/rules), [Actions permissions](https://docs.github.com/en/rest/actions/permissions), [checks](https://docs.github.com/en/rest/checks/runs), and [code scanning](https://docs.github.com/en/rest/code-scanning/code-scanning) endpoints. A fine-grained token needs repository administration read/write, Actions/checks/contents read and code-scanning access (see each endpoint). Never put the token in a settings file.

Confirm the target in GitHub, including its default branch and that it is not a fork. Make sure Actions is enabled. In an existing repository, first inspect Settings → Rules → Rulesets, legacy branch protection, inherited rules, and any existing CodeQL workflow or external scanner. Rulesets can overlap and all applicable restrictions matter. Turning on default setup can disable an existing advanced CodeQL workflow and prevent its uploads; do not switch modes silently. Agree on a migration before applying, including what to preserve and how to keep the required check available during the transition.

From the root folder, replace OWNER/REPOSITORY with the actual GitHub owner and repository name:

```bash
uv run --locked --project tools python tools/github/apply_settings.py --repo OWNER/REPOSITORY
```

The preview makes no changes. It lists differences and any unmatched repository rulesets; updating a same-name, same-target ruleset replaces its whole configuration. Review the unmodified rules too: the script does not fully assess legacy branch protection, inherited policies, feature eligibility or settings outside the files. If additional rulesets are intentionally retained, review their conditions, requirements and bypasses and obtain approval to use `--allow-unmanaged-rulesets`. Never remove existing protection merely because it is not in these files.

## Apply the settings

Once the maintainer has approved the exact preview and target, add `--apply`:

```bash
uv run --locked --project tools python tools/github/apply_settings.py --repo OWNER/REPOSITORY --apply
```

The script refuses a fork, a repository without admin access, a default branch other than `main`, or a current main commit without the expected successful GitHub Actions gate. It applies and reads back repository-level settings first, allowing up to five minutes of polling for CodeQL's asynchronous configuration. Before installing a changed active ruleset that requires CodeQL, it checks for a successful analysis of the current main commit. Configuration alone is not analysis; if the scan is pending or failed, the script stops with the rulesets unchanged. Inspect Security → Code scanning and Actions, wait for the actual analysis, then preview again and rerun after approval. An analysis of one category is not proof that all supported languages were scanned, and a current-commit result from an earlier configuration may still be present. In particular, after changing the scanning mode or query suite, inspect the actual new scan and language coverage before relying on the ruleset. The script does not prove which configuration produced a result. If CI has multiple matching check runs, each separate run must have passed, and the script reports the ones that failed or haven't finished. Rerunning a failed run replaces its result, so fix the cause and rerun it.

The REST API calls are not one transaction. If a call fails, some earlier changes may already have taken effect. Do not assume they were rolled back. Inspect the live settings and preview before retrying. The tag rules are applied before the branch rules, and the managed values are read back. Success means that the managed settings match, not that every GitHub policy or future merge will work. The script does not delete rulesets.

## What is applied

[Rulesets](../.github/settings/rulesets.json) are the source of truth:

| Ruleset | What it does |
|---------|--------------|
| `main` | A pull request for every change, no bypass, no deletion or force push, linear history, resolved review conversations and stale approvals dismissed. The GitHub Actions `all checks` check must pass and the branch must be up to date. The separate CodeQL merge-protection rule blocks relevant high-or-higher security alerts and analysis errors, subject to GitHub's [merge-protection limitations](https://docs.github.com/en/code-security/concepts/code-scanning/merge-protection). Copilot is requested when a pull request opens, drafts included, if the author has access and allowance; it is not a gate. The extra approval for unattributed Copilot changes has no effect until at least one review is required. |
| `Release Tags` | Nobody can move or delete a version tag, such as `v0.2.0`. The ruleset matches them with the pattern `v*`, a `v` followed by anything. |
| `Archive Tags` | Nobody can move or delete tags under `archive/`, including nested branch names. |
| `Release Tag Creation` | Only a repository administrator can create a version tag. |

[Repository settings](../.github/settings/repository.json) select squash and rebase merges only, no auto-merge, retention of merged branches, secret scanning with push protection, Dependabot alerts and security updates, private vulnerability reporting, a read-only default workflow token, and CodeQL default setup. A workflow can explicitly request additional token permissions where allowed; this is a default, not a universal cap. Dependabot's scheduled version updates come from [its configuration file](../.github/dependabot.yml).

To change a setting, change the file through a reviewed pull request, then run the script again. The three separate security switches can be set to false; Dependabot security updates require alerts. The script does not change the remote merely because Copier rendered or updated files.

## Verify the hosted behavior

Before releasing this template change or relying on these settings, use a disposable public repository generated from the proposed template, not the real project. An approved trial must demonstrate:

- Apply the settings, preview again with no managed differences, then apply again with no writes. Inspect all four rulesets and repository security settings in the browser.
- Check the initial generated repository (including documentation-only) produces actual CodeQL analyses. Check the scan coverage after adding supported language projects. On the same main commit, dispatch a separate CI run, rerun a failed attempt, and inspect the exact latest-filter API results to confirm the readiness check handles independent and superseded runs as intended.
- Open and merge an ordinary branch pull request, a fork pull request from a different account or organization, and a documentation-only pull request, all under the active rules. Rebase after advancing main, then merge with the approved linear method. Test both rebase and squash.
- Confirm direct pushes, merge commits, non-fast-forward updates to main, and deletion or movement of release or archive tags are refused. Test archive tags both directly under `archive/` and under nested names. Archive and restore an actual branch, and check that only an administrator can create a version tag.

Default setup [excludes fork pull requests](https://docs.github.com/en/code-security/concepts/code-scanning/setup-types). Do not assume that GitHub's required code-scanning rule permits such a pull request or a documentation-only change; prove it in the trial. If either is blocked, use an advanced CodeQL workflow that scans pull requests from forks and documentation changes as well as pushes, without evaluating untrusted code in a privileged workflow. Disable default setup before adopting advanced setup, verify its actual analysis results, and retain the CodeQL requirement. Do not waive the requirement without the maintainer's decision. If the initial generated repository cannot produce a scan, resolve that in the trial before deploying this configuration; do not treat an unconfigured scan as passing.

## Finish in the browser

- [ ] Check Rules → Rulesets and legacy or inherited policies; confirm the intended four rulesets and any explicitly retained protection.
- [ ] Check Actions → General for the policy governing [approval of workflow runs from public forks](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/approve-runs-from-forks). Review changes to workflows and tools before approving runs.
- [ ] Confirm Copilot review availability and the desired cost level for your account. Reviews depend on access and allowance; absence is not a required-check failure.
- [ ] For repositories publishing packages, set up the release environment and trusted publishing on each package registry before the first release.

## Repositories updated from an older template

First review the complete Copier update, resolving any conflicts in the settings files. Keep intentional repository-specific values. Merge the update through the existing protection; if the old rules require a different check, arrange an approved transition so a valid pull request can still merge. Then run the new preview, reconcile existing rules as described above, and approve applying separately. A file rename or removal is not an instruction to remove a live ruleset. Check the effective policy in GitHub afterward.
