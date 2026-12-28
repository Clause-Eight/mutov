# SonarQube

```sh
mutov --format sonar
sonar-scanner -Dsonar.externalIssuesReportPaths=mutov-report/mutov-sonar.json
```

Each surviving mutant on a covered line is an issue of the rule `surviving-mutant`, with the clean code
attribute "Tested" and a low impact on maintainability. The scores are not imported: SonarQube takes
issues from other tools, not measures.

Good to know:

- **It can fail the quality gate.** The default gate, "Sonar way", allows no new issue of any severity.
  A weak line in new code turns it red. Weak lines in old code do not. To import without that effect,
  use a gate without the condition on new issues.
- **Make the reports from the code that you scan.** If a file has become shorter since the mutation
  run, an issue can point past its last line, and then the whole scan fails. mutov warns when the
  mutation report does not fit the source.
- **`sonar.projectBaseDir` and `--root` must be the same folder.** SonarQube reads the paths from
  [`sonar.projectBaseDir`](https://docs.sonarsource.com/sonarqube-server/analyzing-source-code/analysis-parameters/parameters-not-settable-in-ui),
  which is the folder where the scan starts unless you set it. mutov writes them from `--root`. The
  SonarQube documentation does not say this for issue files, so we tried it: with `--root packages/web`, a scan
  with `packages/web` as its base folder imported the issue. A scan from the top of the repository
  skipped it, and said so only in the log: "External issues ignored for 1 unknown files".
- Imported issues cannot be switched off in a quality profile. Use `--ignore` in mutov.

## What we tried

On 28 December 2026, with SonarQube Community Build 26.12.0.136340 (`sonarqube:community`) and
`sonarsource/sonar-scanner-cli`, both in Docker, on a copy of
[examples/javascript](../../examples/javascript):

| Scan | Imported | Gate "Sonar way" |
|---|---|---|
| 1. Without the import | 0 | Passed |
| 2. With the import, one weak line in old code | 2 issues, both on line 2 | Passed |
| 3. With a new function that has its own weak line | 3 issues, lines 2, 2 and 10 | **Failed**: "New issues 1, Required = 0" |

The Issues page shows the text, such as "Tests still pass with
`show.capacity + show.sold` instead of `show.capacity - show.sold`",
with the labels "Maintainability Low", "Adaptability" and "mutov", and the line number. In scan 3 the
gate failed with every severity we tried, also with the lowest one, "Info".

An issue in an unknown file was skipped ("External issues ignored for 1 unknown files"). An issue on
line 900 of a short file ended the scan with exit code 3.

Not tried: older versions, the commercial editions, SonarQube Cloud. The file has the format of
[SonarQube 10.3 and later](https://docs.sonarsource.com/sonarqube-server/analyzing-source-code/importing-external-issues/generic-issue-import-format).
