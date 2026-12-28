# GitHub Actions

Copy [example.yml](example.yml) to `.github/workflows/mutov.yml` and put your own test commands in it.
The action reads the reports that those commands make. It does not run tests or mutants.

You get:

- a warning on each of the first 10 lines with a missed change, on the "Files changed" page
- the results in the job summary
- one pull request comment, which later runs replace
- a folder with the HTML, JSON, Markdown and SARIF reports, and a task list

GitHub shows [10 warnings per step](https://github.com/actions/toolkit/blob/main/docs/problem-matchers.md),
so the action stops at 10 and says how many more there are.

All inputs and outputs are in [action.yml](../../action.yml). The runner needs Python 3.11 or newer.
`ubuntu-latest` has it. Elsewhere, add `actions/setup-python` before the action.

## Permissions

| Permission | For |
|---|---|
| `contents: read` | always |
| `pull-requests: write` | the comment. Without it, or with `comment: false`, everything else still works |
| `security-events: write` | only for code scanning, see below |

A pull request from a fork gets a read-only token. It still has the warnings and the job summary, and
the log says why there is no comment. Do not switch to `pull_request_target` to get the comment: that
would run code from the fork with your secrets.

## Keep the reports

```yaml
      - uses: actions/upload-artifact@v7
        if: always()
        with:
          name: mutov
          path: mutov-report
```

The HTML report has your source code in it, unless you set `no-source: true`.

## Code scanning

The weak lines can also be alerts in the "Security" tab. This is free for public repositories.
Private ones need [GitHub Code Security](https://docs.github.com/en/code-security/code-scanning/introduction-to-code-scanning/about-code-scanning).
Do not set `diff-base` here, or alerts on other lines are closed as fixed.

```yaml
      - uses: github/codeql-action/upload-sarif@v4
        with:
          sarif_file: mutov-report/mutov.sarif
          category: mutov
```
