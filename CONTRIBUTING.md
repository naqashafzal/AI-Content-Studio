# Contributing to AI Content Studio

Thanks for your interest! AI Content Studio is a free, open-source (MIT) AI
content automation tool. Contributions of all sizes are welcome — bug fixes,
features, docs, and tests. We are also actively looking for partners and
developers who want to help take the project further; if that is you, open an
issue or reach out and introduce yourself.

## Getting set up

1. Fork and clone the repository.
2. Follow [INSTALL.md](INSTALL.md) for Python 3.12, Node.js 22+, and FFmpeg
   setup, then install the pinned dependencies:
   - Backend: `pip install -r requirements.lock`
   - Frontend: `cd web && npm install`
3. Run the backend (`uvicorn server.main:app --port 8008`) and the frontend
   (`cd web && npm run dev`), then open http://localhost:3000 and sign in with
   the private token in `data/studio-token`.

Never commit real API keys, tokens, or a filled-in `config.json`. Use
`.env.example` as the template for configuration.

## Running tests

- Backend: `python -m pytest tests/ -q`
- Frontend: `cd web && npm run lint && npm run build`

CI runs the backend suite on Ubuntu and macOS (Apple Silicon), plus frontend
lint, build, and `npm audit`. Please make sure tests pass before opening a PR.

## Pull requests

- Keep PRs focused: one fix or feature per PR. Large changes should be split
  into reviewable pieces, or discussed in an issue first.
- Describe what changed and why, and link the related issue if there is one.
- Add or update tests for behaviour you change.
- Match the existing code style; prefer logging over `print()` in server code.
- New provider integrations must be opt-in: nothing should change for users
  who do not configure the new key, and any data-sharing behaviour of the
  provider must be documented in the UI copy.

## Reporting bugs

Use the bug report template and include your OS, Python/Node versions, install
steps, and the exact error (with secrets redacted). For security issues, see
[SECURITY.md](SECURITY.md) instead of opening a public issue.

## Licence

By contributing, you agree that your contributions will be licensed under the
MIT License (see [LICENSE](LICENSE)).
