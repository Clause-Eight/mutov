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
- **Paths must fit `sonar.projectBaseDir`.** The scan ignores issues in files that it does not know,
  and says so in its log.
- Imported issues cannot be switched off in a quality profile. Use `--ignore` in mutov.

Tried on SonarQube Community Build 26.12.0 with sonar-scanner-cli in Docker. The file has the format of
[SonarQube 10.3 and later](https://docs.sonarsource.com/sonarqube-server/analyzing-source-code/importing-external-issues/generic-issue-import-format).
Older versions, the commercial editions and SonarQube Cloud were not tried.
