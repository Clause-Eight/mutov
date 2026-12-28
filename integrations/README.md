# Integrations

mutov reads reports that your tools have already made. None of these runs tests or mutants for you.

| Tool | You get |
|---|---|
| [GitHub Actions](github/README.md) | Warnings on lines, job summary, pull request comment, SARIF |
| [GitLab CI](gitlab/README.md) | Code Quality report on the merge request |
| [Bitbucket Pipelines](bitbucket/README.md) | Code Insights report with annotations |
| [SonarQube](sonarqube/README.md) | Issues on lines |
| [VS Code](vscode/README.md) | Underlined lines and the Problems panel |
| [JetBrains IDEs](jetbrains/README.md) | A list of links to lines |
| Coding agents | `mutov --format tasks` writes `mutov-tasks.md`, a task list with the proof for each task |

For [pre-commit](https://pre-commit.com), with the limits in `mutov.toml`:

```yaml
repos:
  - repo: https://github.com/Clause-Eight/mutov
    rev: v1.0.0
    hooks:
      - id: mutov
```

The hook runs before a push, so install it with `pre-commit install --hook-type pre-push`.
