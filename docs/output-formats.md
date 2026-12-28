# Output formats

Choose with `--format`, separated by commas. The default is `html,json,md`. Files go to `mutov-report`, or the folder in `--out-dir`.

| Name | File | For |
|---|---|---|
| `html` | `mutov.html` | Reading. One file that loads nothing from the internet |
| `md` | `mutov.md` | A pull request comment. Totals and the first 10 weak lines |
| `json` | `mutov.json` | Your own scripts |
| `sarif` | `mutov.sarif` | GitHub code scanning and editors with a SARIF viewer |
| `gitlab` | `mutov-codequality.json` | The GitLab merge request report |
| `sonar` | `mutov-sonar.json` | SonarQube external issues |
| `tasks` | `mutov-tasks.md` | [Coding agents](ai-agents.md), or a to-do list |
| `github` | standard output | Annotations in GitHub Actions |
| `text` | standard output | `path:line: message`, for terminals and editors |

The last seven hold [findings](how-it-works.md#order-of-the-findings), which are surviving mutants. With `--diff-base`, every format covers only the changed lines.

`github` and `text` print only findings to standard output. The summary with the scores then goes to standard error, so you can pipe the output.

If `--root` is a package inside a repository, the paths start where their reader expects it:

| Format | Paths start at |
|---|---|
| `github`, `gitlab`, `sarif`, `md` | The top of the git repository |
| `text` | The folder where you run mutov |
| `html`, `json`, `tasks`, `sonar` | `--root` |

For `sonar`, set [`sonar.projectBaseDir`](sonarqube.md#good-to-know) to the same folder as `--root`.

With `--no-source`, no format contains code from your project. Paths and line numbers stay. In JSON, `replacement` and `description` are `null`.

## HTML

![The start page of the report: a table of files with line coverage, mutation scores, weak lines and unjudged lines](images/report-overview-light.png)

The start page lists the files. **Missed changes** lists every change that your tests did not notice, in the whole project. In a file, the keys `n` and `p` go to the next and previous one.

## JSON

The schema is [mutov.schema.json](mutov.schema.json) (JSON Schema 2020-12). A short example:

```json
{
  "diff": null,
  "totals": {
    "line_coverage": 1.0,
    "mutation_score": 0.7777777777777778,
    "covered_mutation_score": 0.7777777777777778,
    "line_states": { "uncovered": 0, "weak": 1, "verified": 2, "unjudged": 1 }
  }
}
```

- Scores are numbers from 0 to 1, or `null` when there is nothing to count.
- `hits` is how many times tests ran the line, as the coverage report says.
- `diff` is `null` for a normal run. With `--diff-base` it says what the numbers cover:

  ```json
  {
    "base": "main",
    "changed_files": 3,
    "changed_files_in_reports": 1,
    "missed_changes_starting_on_unchanged_lines": 0
  }
  ```

  The last one counts surviving mutants that reach into a changed line but start on an unchanged one. They are not in the totals, the thresholds or the findings.
- `timeouts` is how many of the noticed mutants ran out of time.
- `survived_without_coverage_data` counts surviving mutants on lines that the coverage report does not list. In `mutants`, they have `"line_has_coverage_data": false`.
- `ignored_mutants` is how many mutants `--ignore` left out. They are not in `mutants`, but still count in the scores.
- Files and lines are sorted and there is no timestamp, so the same input always gives the same file.

Count the weak lines with [jq](https://jqlang.org):

```sh
jq '.totals.line_states.weak' mutov-report/mutov.json
```

List them:

```sh
jq -r '.files[] | .path as $p | .lines[] | select(.state == "weak") | "\($p):\(.line)"' mutov-report/mutov.json
```

### What stays stable

mutov follows [semantic versioning](https://semver.org). Within version 1:

- No field is removed or renamed, and none changes its type or meaning.
- New fields can appear. Your script should ignore fields it does not know.

The other formats follow the tool that reads them. The text of messages and the look of the HTML and Markdown can change in any release, so do not parse them.
