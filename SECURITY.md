# Security Policy

## Reporting a vulnerability

Please do not open a public issue for security vulnerabilities.

Report them privately via GitHub's
[private vulnerability reporting](https://github.com/naqashafzal/AI-Content-Studio/security/advisories/new)
for this repository, or by email to admin@nullpk.com.

Include what you found, how to reproduce it, and the impact. We will
acknowledge your report and work on a fix before any public disclosure.

## Scope notes

AI Content Studio is designed to run locally or on your own server. The API is
protected by a private token (`STUDIO_API_TOKEN` / `data/studio-token`); keep
that token secret and do not expose the backend to the internet without a
reverse proxy and TLS in front of it. Your provider API keys stay in your
local configuration — never share a filled-in `config.json` or `.env` file in
issues, logs, or screenshots.
