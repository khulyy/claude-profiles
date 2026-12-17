# Security Policy

## Supported versions

Only the latest release is supported.

## Reporting a vulnerability

Please do not open a public issue for security problems. Use GitHub's "Report a vulnerability" (private security advisory) on this repository. Include what you found, how to reproduce it, and the impact. You can expect a first reply within a week.

## What matters here

- The tool copies and re-signs a local app, installs a launch agent, and registers a URL handler for `claude://`. Reports about path handling, unsafe deletion, privilege or link-handling problems are especially welcome.
- The link router must never persist sign-in URLs. If you find a place where it does, that is a vulnerability.
