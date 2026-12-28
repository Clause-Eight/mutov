# In SonarQube

mutov can write its findings as [external issues](https://docs.sonarsource.com/sonarqube-server/2026.6/analyzing-source-code/importing-external-issues/about-external-issues). SonarQube 10.3 or newer shows them on the line, next to its own issues.

**Before you start: imported issues count towards the quality gate.** The default gate, "Sonar way", allows no new issues, so a weak line in new code turns it red. Weak lines in old code do not. To import without that effect, use a gate without the condition on new issues.

1. Make the coverage and mutation reports, then:

   ```sh
   mutov --format sonar,html
   ```

2. Tell the scanner about the file, in `sonar-project.properties` or as a `-D` option:

   ```properties
   sonar.externalIssuesReportPaths=mutov-report/mutov-sonar.json
   ```

3. Run the scanner as usual.

Each [finding](how-it-works.md#order-of-the-findings) becomes one maintainability issue of low severity, from the rule `surviving-mutant`, with the text "Tests still pass with ...".

## Good to know

- `sonar.projectBaseDir` and `--root` must be the same folder. By default, both are the folder where you start the tool. Otherwise the scan skips the issues and says so only in its log: "External issues ignored for 1 unknown files".
- Make the reports from the code that you scan. If a file got shorter since the mutation run, an issue can point past its last line, and the whole scan fails.
- To start with fewer issues, import only changed lines with `--diff-base origin/main`.
- SonarQube does not list external rules on its Rules page or in quality profiles. To leave findings out, use [`--ignore`](configuration.md#ignoring-noise).
- You can close an external issue in SonarQube, but mutov does not learn about it.
- mutov does not send coverage to SonarQube. Import that with SonarQube's own coverage settings.
- If you use only Stryker and need no coverage, Stryker's own [jq converter](https://stryker-mutator.io/docs/mutation-testing-elements/sonarqube-integration/) does the same job without mutov.

Tested on SonarQube Community Build 26.12. We have not tried older versions, the commercial editions or SonarQube Cloud.
