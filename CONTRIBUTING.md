# Contributing to Career OS

Thanks for your interest. This guide keeps contributions smooth for everyone.

## Ways to contribute

- Report bugs or request features via [issues](https://github.com/Trilokx/career-os-public/issues). Search existing issues first and use the templates.
- Improve documentation, examples or test coverage.
- Submit pull requests for open issues labelled `good first issue` or `help wanted`.

Please do not report security vulnerabilities in public issues; follow [SECURITY.md](SECURITY.md) instead. Never attach real resumes, mail, credentials or other personal data to an issue or pull request.

## Development setup

See [docs/development.md](docs/development.md) for requirements, local setup, the demo environments and the test suite.

In short:

```bash
uv venv -p 3.13 .venv && uv pip install -e ".[app,career,dev]"
(cd web && npm ci)
```

## Pull requests

1. Fork the repository and create a branch from `main`.
2. Keep changes focused; one topic per pull request.
3. Add or update tests for behaviour changes.
4. Run the relevant checks before pushing:

   ```bash
   COS_TEST_ADMIN_DSN=postgresql://postgres:postgres@localhost:5432/postgres .venv/bin/python -m pytest -q
   python scripts/privacy_scan.py
   (cd web && npm run lint && npm run build)
   ```

5. Describe what changed and why, link the issue, and note any manual verification.

## Commit messages

Use the imperative mood ("Add retry to fetcher"). [Conventional Commits](https://www.conventionalcommits.org/) are welcome but not required. Commits, code, comments and documentation are in English.

## Code of conduct

By participating you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
