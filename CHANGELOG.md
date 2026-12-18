# Changelog

All notable changes to this project are documented in this file. The format follows [Keep a Changelog](https://keepachangelog.com/) with [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Showcase refresh: neutral English README and documentation, English illustrative mockups with an attribution log, project mark, security policy, contributing guide, changelog, third-party notices, issue templates and Dependabot configuration.
- Offline demo (`examples/demo.py`) and seeded demo environment (`scripts/demo.py`) now use English fictional demo data with an invented candidate and invented employers.

### Changed

- Public documentation now describes the application and its integrations in neutral English and documents the actual environment variables used by the code.
- Demo-visible event summaries are in English so the quickstart output matches the documented example.

### Fixed

- `.env.example` now matches the environment variables the application reads.
- Sanitized the tracked-file privacy scanner: it keeps generic checks for paths, email addresses, key shapes, credentials and private-repository URLs without embedding private sample identifiers.

## [0.1.0] - 2026-12-18

### Added

- Initial public release: daily vacancy radar, evidence-grounded fit reports, motivation letters with a humanizer pass, read-only Gmail application sync, application board, insights and an offline fictional demo.

[Unreleased]: https://github.com/Trilokx/career-os-public/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Trilokx/career-os-public/releases/tag/v0.1.0
