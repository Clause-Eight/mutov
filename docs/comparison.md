# Comparison with other tools

mutov is one report across tools and languages, for teams that already have coverage and mutation reports. The idea of showing both together is not new. Depending on what you use, another tool may fit better.

Checked on 28 December 2026. If something is wrong or out of date, please [open an issue](https://github.com/Clause-Eight/mutov/issues).

| Tool | Choose it if | What mutov adds |
|---|---|---|
| [PIT's HTML report](https://pitest.org) | Your project is only Java. It shows line coverage, mutants and the covering tests on each source line | Other languages, coverage from JaCoCo, thresholds on changed lines |
| [Arcmutate](https://docs.arcmutate.com/) | You use PIT and want it to mutate only changed code, with pull request support for GitHub, GitLab, Bitbucket and Azure DevOps. Needs a licence, free for open source | Other languages. mutov does not make mutation runs faster |
| [Jenkins Coverage plugin](https://github.com/jenkinsci/coverage-plugin) | You use Jenkins. It reads LCOV, Cobertura, Clover, JaCoCo, PIT and Stryker, with source view, changed lines, trends and quality gates | Works without Jenkins, on your machine and in any CI. No trends |
| [Quality Monitor](https://github.com/uhafner/quality-monitor) | You use GitHub Actions and want coverage, PIT, test results and static analysis in one pull request comment | Reads Stryker, Infection and mutmut results. Marks lines that ran but were never mutated |
| [Stryker's report](https://github.com/stryker-mutator/mutation-testing-elements) | You want to explore mutants. It is a better mutant viewer, and the [dashboard](https://stryker-mutator.io/docs/General/dashboard/) hosts reports | Line coverage beside the mutants |
| [Infection's own options](https://infection.github.io/guide/command-line-options.html) | You use only PHP. `--git-diff-lines`, `--logger-github`, `--logger-gitlab`, `--min-msi` and `--min-covered-msi` cover changed lines, annotations and thresholds | Coverage beside the mutants, SARIF, the same check for other languages |
| [diff-cover](https://github.com/Bachmann1234/diff_cover) | You only need coverage of changed lines | Mutation results |
| [SonarQube](https://www.sonarsource.com/products/sonarqube/) | You want one place for code quality, with history. It can import findings from other tools | Finds the lines. mutov can [write issues for SonarQube](sonarqube.md) |

These work well together. For example, let Infection or Arcmutate mutate only changed code, and give the result to mutov.
