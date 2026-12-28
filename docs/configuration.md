# Configuration

## Settings file

Put `mutov.toml` in your project folder:

```toml
coverage = ["coverage/lcov.info"]
mutation = ["reports/mutation/mutation.json"]
max-weak-lines = 20
ignore = ['logger\.']
```

Or use `pyproject.toml`:

```toml
[tool.mutov]
coverage = "coverage.xml"
mutation = "mutants"
```

- The keys are the long option names without the dashes.
- Options that can be repeated take one value or a list.
- The command line wins. `--coverage` on the command line replaces the whole list in the file.
- Paths start at the folder of the settings file.
- An unknown key is an error, so a typing mistake cannot switch off a threshold.
- Settings in both files at once are an error.
- mutov looks for the file in `--root`, not in the folders above it.

## All options

| Option and key | Value | Default | What it does |
|---|---|---|---|
| `--coverage` | file | [usual places](#usual-places) | Coverage report. Repeat to add up hits, for example unit and integration tests |
| `--mutation` | file | [usual places](#usual-places) | Mutation report, or the `mutants` folder of mutmut. Can be repeated |
| `--coverage-format` | `lcov`, `cobertura`, `clover`, `jacoco` | detected | Use if detection fails |
| `--mutation-format` | `stryker`, `pit`, `mutmut` | detected | Use if detection fails. Infection's HTML report is `stryker` |
| `--root` | folder | `.` | Project folder |
| `--path-map` | `FROM=TO` | | Replaces the start of paths in the reports. Can be repeated |
| `--out-dir` | folder | `mutov-report` | Where the files go |
| `--format` | names, separated by commas | `html,json,md` | [Output formats](output-formats.md) |
| `--no-source` | `true` or `false` in the file | `false` | Leaves your source code out of the reports |
| `--diff-base` | branch, tag or commit | | Looks only at lines changed since your branch left this one |
| `--min-coverage` | percent | | Fails below this line coverage |
| `--min-mutation` | percent | | Fails below this mutation score |
| `--min-covered-mutation` | percent | | Fails below this mutation score on covered lines |
| `--max-weak-lines` | number | | Fails above this number of weak lines. Does not count changes on [lines without coverage data](how-it-works.md#lines-without-coverage-data) |
| `--ignore` | regular expression | | [Ignores noise](#ignoring-noise). Can be repeated |
| `--version`, `--help` | | | Command line only |

## Exit codes

| Code | Meaning |
|---|---|
| 0 | The reports were written and no threshold failed |
| 1 | A threshold failed. The reports were still written |
| 2 | Wrong usage, or a report that mutov cannot read |

A value equal to a threshold passes. If a score is `n/a` and has a threshold, the threshold fails and mutov says why.

With any threshold set, a coverage report without measured lines or a mutation report without mutants also fails. Otherwise a broken test step would pass.

### When only documentation changed

With `--diff-base`, all thresholds pass if the branch changed nothing that the reports measure, and mutov says so:

```
warning: No changed line is in the reports, so the thresholds were not applied.
```

The mutation report may then be empty, because some teams mutate only the changed files. This holds only if no changed file has the same extension as a file in the coverage report. A coverage report without measured lines always fails.

If the branch changed source files that are in neither report, mutov warns and names them.

## Ignoring noise

Some changes do not matter to you, such as a changed log message. Give a regular expression for the source line:

```sh
mutov --ignore 'logger\.' --ignore 'console\.'
```

Surviving mutants that start on a matching line leave the findings and the weak lines. They still count in the scores, so ignoring cannot raise a score. mutov always prints how many it left out:

```
Undetected mutants left out by --ignore: 1
```

The pattern can match anywhere in the line. In TOML, use single quotes so that `\` stays as it is. Keep patterns simple: as with any regular expression, one with nested repeats, such as `(a+)+$`, can take almost forever.

## Path mapping

Use this if the reports come from another machine or container and mutov cannot match the files:

```sh
mutov --path-map /builds/shop=. --path-map /app=packages/api
```

`FROM` matches whole folder names: `/app` does not match `/application`.

A mapping applies to all reports. If two packages both have paths such as `src/index.js`, one mapping cannot tell them apart. [Leave each report in its package](how-it-works.md#several-packages-in-one-repository) instead.

## Usual places

Without `--coverage` or `--mutation`, mutov looks here, below `--root`. If it finds the output of more than one tool, it stops and lists them. In a row with several files, the first one that exists counts.

| Coverage | Usually from |
|---|---|
| `coverage/lcov.info`, `coverage/cobertura-coverage.xml`, `coverage/clover.xml` | Vitest, Jest |
| `coverage.lcov`, `coverage.xml` | coverage.py |
| `lcov.info` | lcov |
| `cobertura.xml`, `clover.xml` | |
| `build/logs/cobertura.xml`, `build/logs/clover.xml` | PHPUnit |
| `build/coverage/cobertura.xml`, `build/coverage/clover.xml` | |
| `target/site/jacoco/jacoco.xml` | JaCoCo with Maven |
| `build/reports/jacoco/test/jacocoTestReport.xml` | JaCoCo with Gradle |

| Mutation | Usually from |
|---|---|
| `reports/mutation/mutation.json`, `reports/mutation/mutation.html` | StrykerJS |
| `StrykerOutput/*/reports/mutation-report.json`, or `.html` | Stryker.NET, last run |
| `infection.html`, `build/infection.html`, `build/logs/infection.html`, `build/infection/infection.html` | Infection |
| `target/pit-reports/mutations.xml`, or in a dated folder | PIT with Maven |
| `build/reports/pitest/mutations.xml`, or in a dated folder | PIT with Gradle |
| `mutants` | mutmut |
