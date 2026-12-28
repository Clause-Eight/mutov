# Troubleshooting

Exit code 2 means that mutov could not make a report. The message says why. This page adds what to do. `...` stands for a part that changes, such as a file name.

## It does not find my reports

**`There is no ... report in the usual places`**

Run the other tool first. If its report is somewhere else, name it with `--coverage` or `--mutation`, and save that in [`mutov.toml`](configuration.md#settings-file).

**`There is more than one ... report. Choose one, or several`**

The message lists what it found. Old reports of another tool are a common reason. Name the right one. If both belong together, such as unit and integration tests, give both: `--coverage a.info --coverage b.info`.

**`There is no such file. Did the tool run, and does it write the report there?`**

Check the path, and that the tool is set to write this format. See [your language's page](README.md).

## It does not accept my report

| Message | What to do |
|---|---|
| `This is Infection's own JSON` | Use Infection's HTML report. See [PHP](php.md) |
| `This is a database of coverage.py or mutmut 2` | Run `coverage lcov`. For mutmut, use version 3 |
| `This is JaCoCo's binary data` | Run the JaCoCo report goal and use `jacoco.xml` |
| `This is Istanbul's own JSON` | Add the `lcov` reporter |
| `This is an HTML page` | Use the LCOV or XML report for coverage, and the JSON or XML report for mutation |
| `This is a folder without mutmut 3 results` | Name the `mutants` folder, or the report file inside your folder |
| `The mutation report is empty` | The mutation run failed. Look at its log |
| `not a file of mutmut 3` | mutov does not read mutmut 2. Update mutmut and run it again |
| `The XML is not valid`, `The mutation report is not valid JSON` | The file is probably cut off, because the run stopped early. Run it again |
| `The XML declares entities` | No supported tool writes this. mutov refuses it because it can be an attack. Find out where the file came from |

## The files do not match

**`No file in the coverage report matches a file in the mutation report`**

The message shows one path from each report. mutov takes away a container's folder such as `/app` by itself. If both paths have a different folder in front, the message says how to map one to the other. For `/ci/build/src/a.js` and `/app/src/a.js`:

```sh
mutov --path-map /app=/ci/build
```

If the message says that they look like different projects, no path in one report ends like a path in the other. Check that both reports are about the same code.

**`... could be any of these files`**

The path exists in several places, such as `src/index.js` in two packages, and mutov does not guess. This often happens when CI collects all reports in one folder. Leave each report in the folder of its package:

```sh
mutov --coverage packages/api/coverage/lcov.info --mutation packages/api/reports/mutation/mutation.json
```

Or run mutov once per package, with the reports of that package only:

```sh
mutov --root packages/api --out-dir packages/api/mutov-report \
      --coverage reports/api/lcov.info --mutation reports/api/mutation.json
```

`--path-map` cannot tell packages apart, because it applies to all reports.

If the message lists only one file, the path fits no file where the report starts, but it fits that one. If it is the right file, use the `--path-map` in the message. If not, the file is gone, so run both tools again.

**`... matches several files in the ... equally well`**

The same problem, for files that are not below `--root`. If the other report is about only one of the files, choose it with the `--path-map` in the message. If it is about several packages, run mutov once per package.

**`Files: ... matched, ... only in coverage`**

This is no error. The files that are only in coverage were not mutated. Check the `mutate` or source setting of your mutation tool if you expected them.

## Warnings

**`The mutation report is stale`**

You changed files after the mutation run, so lines can be wrong. Run it again.

**`None of the files in the reports exists below --root`**

mutov could compare only names, and two files with the same name can be different ones. Run it in your project folder, or set `--root`.

**`... files are in several reports but not below --root`**

The same, for some of the files. If they are generated or deleted files, you can ignore this.

**`mutov assumes that ... paths mean the same file`**

A path could be one of several files, which the message lists. The scores are right if both reports are about the same package, but the paths in the result are incomplete. Leave both reports in the folder of the package, or use the `--root` in the message.

**`mutov took the file of --root`** or **`mutov took the files of --root`**

Paths fit in more than one folder, and mutov chose one. Check that it is the right one. If not, leave the reports in the folder of their package, or run mutov once per package.

**`so mutov used that folder`**

Only that folder has all files of the report. If it is the wrong one, the report lists files that are gone. Run its tool again.

**`paths of the Cobertura report are in more than one of its source folders`**

The report lists several source folders and does not say which one a path belongs to. Write one report per source folder.

**`The mutation reports have different source code for ... files`**

The reports are from different commits, or two different files have the same name. Make all reports from the same commit. For packages, run mutov once per package.

**`The reports disagree`**

A mutant was killed on a line that coverage says never ran, or the reverse. Make both reports from the same commit, with the same tests.

**`mutants are still Pending`**

The mutation run stopped before the end, or you ran only a part of the mutants. The scores cover only what finished.

**`The limit for weak lines does not count everything`**

Some changes survived on lines that the coverage report does not list. They are in the findings, but not in the number of weak lines. [More](how-it-works.md#lines-without-coverage-data).

**`Mutants on lines that are not coverable`**

This is normal, often in statements over several lines. They count in the scores, but not as weak lines. [More](how-it-works.md#lines-without-coverage-data).

## Changed lines

**`git does not know ...`** or **`git finds no common commit`**

CI often fetches only the last commit. On your own machine, run the command in the message. In CI, fetch everything: `fetch-depth: 0` in GitHub, `GIT_DEPTH: 0` in GitLab, `clone: depth: full` in Bitbucket.

**`git does not track ... files of the reports below --root`**

git cannot show what changed in these files, so they are not in the results. Ignored files are often generated code, and need nothing. For a submodule, set `--root` to its folder and use its own reports. If git tracks none of the files, it is an error. The message says what to do.

**`Not in these results: ... missed changes`**

These start on an unchanged line and reach into a changed one, for example a condition over several lines. Run mutov without `--diff-base` to see them.

**`No changed line is in the reports, so the thresholds were not applied.`**

The branch changed nothing that the reports measure, for example only documentation. Nothing to do.

**`The coverage report ... has no measured lines`** or **`The mutation report ... has no mutants`**

A threshold is set, and the report is empty. Usually the tests failed, or the tool does not know your source folder. Look at the log of that step.

**`... changed files look like source code but are in neither report`**

The message names some of them. Often these are files that no test loads, or that your tools are set to skip. Check the source settings of both tools. The thresholds do not cover these files.

**`... is n/a, as there are no ... to count`**

There is nothing to calculate this score from, so its threshold fails. With `--diff-base`, the changed lines often have coverage but no mutants, such as an import. Use `max-weak-lines` for pull requests. [Why](ci.md#block-later).

## The numbers are not what I expect

**The mutation score is not the one my tool prints.** Tools count differently. Compare with this [list of what counts](how-it-works.md#which-mutants-count).

**Line coverage is not the one my tool prints.** Some tools print statement coverage, or mix in branches. mutov counts lines. PHPUnit also [leaves some lines out](php.md#cobertura-or-clover) of its reports, and mutov warns about it.

**100% coverage and many weak lines.** That is what mutov is for. Your tests run the code and still pass when it changes.

**Many lines are unjudged.** Your mutation tool made no change there. Declarations, imports and simple returns often have none.

## mutov says it found a bug in itself

Please [open an issue](https://github.com/Clause-Eight/mutov/issues) with the text it printed. A small report that shows the problem helps most. Remove private code first.
