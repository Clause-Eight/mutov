# Changelog

This project follows [semantic versioning](https://semver.org). [What stays stable](docs/output-formats.md#what-stays-stable) says what that covers.

## 1.0.0

First release.

- Joins coverage and mutation testing reports line by line. Each line is weak, verified, unjudged or uncovered.
- Reads coverage from LCOV, Cobertura, Clover and JaCoCo.
- Reads mutation results from Stryker, Infection, PIT and mutmut 3.
- Writes HTML, JSON, Markdown, SARIF, GitHub annotations, GitLab Code Quality, SonarQube issues, plain text and a task list for coding agents.
- Finds reports in their usual places. Settings can go in `mutov.toml` or `pyproject.toml`.
- `--diff-base` looks only at changed lines.
- Thresholds for CI: `--min-coverage`, `--min-mutation`, `--min-covered-mutation` and `--max-weak-lines`.
- With a threshold set, empty reports and reports that are known to be out of date fail.
- `--ignore` leaves out noise and always prints how much.
- GitHub Action, Docker image and pre-commit hook, with examples for GitLab, Bitbucket and SonarQube.
