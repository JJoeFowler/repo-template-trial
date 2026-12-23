# Security Policy

If you've found a security problem in repo-template-trial, please report it privately through GitHub, not in a public issue. This page explains how to report one, which versions get fixes, and what to expect. Its last section describes what this project promises, so you can tell whether what you've found is a vulnerability or an ordinary bug.

## Reporting a vulnerability

Report it through GitHub's private vulnerability reporting: on this repository's **Security** tab, choose **Report a vulnerability**. The report is private, seen only by you and the people who manage this repository's security, and no email is needed. Please don't open a public issue, discussion, or pull request about it.

Include, if you can:

- an input or a set of steps that shows the problem, as small as possible, with anything personal removed;
- which version you used, and your language version and operating system;
- what happened, and what you expected to happen.

## Supported versions

This repository holds writing, not software, and publishes no software releases; a report about it is handled as described below.

Security fixes to any software this repository releases are made in the newest release only. While the version is `0.x`, a fix is published as a new release, and older versions aren't patched. If your project keeps a copy of this one ("vendoring"), update your copy to the fixed release.

| Version | Supported |
|---------|-----------|
| Newest release | Yes |
| Anything older | No |

No version has been published yet.

## What happens next

This project has a single maintainer, so there are no guaranteed response times, but security reports come first. You can expect an acknowledgement on the report, and a fix as soon as the problem is confirmed: for personal data committed by mistake, removing it from the reachable history can be part of the fix, with any exposed credential replaced, though copies made before then can't be recalled. With no software release to fix, the maintainer will tell you what was done and whether an advisory is appropriate. Please keep the problem private until it's fixed.

## What this project promises

This repository holds writing and notes, not software, so it has few security promises to make. A security problem here would be something like a credential, a private address, or other personal data committed by mistake, or a change to a workflow that could let a pull request run with more permissions than it should. Please report those privately, as above; an ordinary mistake in the writing is a public issue.
