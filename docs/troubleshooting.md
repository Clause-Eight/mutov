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

With one report of each kind, you can also say which file a path means:

```sh
mutov --path-map shop/Cart.java=api/src/main/java/shop/Cart.java
```

`--path-map` cannot tell packages apart, because it applies to all reports.

**`The thresholds need to know which file ... in the reports is`**

The same problem with a threshold set, so mutov stops with exit code 2. It often comes from Java, where reports name only the package: a second module with its own `shop/Cart.java` is enough. Copy the `--path-map` from the message and check that it names the right file. With `--diff-base`, this happens only if one of the possible files changed.

If the message lists only one file, the path fits no file where the report starts, but it fits that one. If it is the right file, use the `--path-map` in the message. If not, the file is gone, so run both tools again.

If the message starts with "The files that the branch changed make a path in the reports unclear", the path could mean one of several files, and the branch adds or changes more than one of them. Copy the `--path-map` if it names the right file. If both files belong to the project, give mutov the reports of all packages that the branch changed, also those of older packages, or run it once per package.

**`This repository sets ..., a command that Git LFS would run`**

mutov does not run commands that a repository brings. [Why](../SECURITY.md#commands-in-the-settings-of-a-repository). If the setting is yours, move it to your global git settings.

**`... matches several files in the ... equally well`**

The same problem, for files that are not below `--root`. If the other report is about only one of the files, choose it with the `--path-map` in the message. If it is about several packages, run mutov once per package.

**`Files: ... matched, ... only in coverage`**

This is no error. The files that are only in coverage were not mutated. Check the `mutate` or source setting of your mutation tool if you expected them.

## Warnings

**`The reports are out of date`**

The named files changed after the reports were made, so the results can be wrong. Run your tests and the mutation tool again.

With a threshold set, this fails with exit code 1. With `--diff-base`, only files that the branch changed count. For the others it stays a warning.

No warning does not mean that the reports are new. With PIT and coverage reports, mutov often [cannot tell](how-it-works.md#old-reports).

**`... modified after the reports were written`**

You edited the named files after the run, and the reports hold no source code to compare. Run your tests and the mutation tool again. This is only a warning, because it comes from the time of the files. A rebase, or switching to another branch and back, can cause it too. Then the results still fit.

**`... without a mutation result`**

Tests run the changed lines, but the mutation report has no result for the file. The limit for weak lines cannot fail there, so a green run says little about it. Often the file is left out in the settings of the mutation tool, or the tool ran before the file was there. If it has no code to change, or you left it out on purpose, you can ignore this.

**`The coverage report ... has no line that a test ran`**

The tests probably did not run, for example because a filter matched none. If no coverage report has such a line, this fails with a threshold set.

**`The settings in ... were not used`**

mutov reads settings only from the folder in `--root`, which is the working folder if you leave it out. So the thresholds in a file further up do not apply. Give them as options, or put a `mutov.toml` in the folder of the package.

**`None of the files in the reports exists below --root`**

mutov could compare only names, and two files with the same name can be different ones. Run it in your project folder, or set `--root`.

**`... files are in several reports but not below --root`**

The same, for some of the files. If they are generated or deleted files, you can ignore this.

**`could be one of several files`**

mutov does not know which file these paths mean, so it shows the results of the two reports apart. With a threshold set, this can be an error. See [above](#the-files-do-not-match) for the fixes.

**`mutov took the files of --root`**

All paths of a report fit in the root and in another folder too. mutov took the root. If that is wrong, leave the reports in the folder of their package, or run mutov once per package.

**`paths of the Cobertura report are in more than one of its source folders`**

The report lists several source folders and does not say which one a path belongs to. Write one report per source folder.

**`The mutation reports have different source code for ...`**

The reports are from different commits, or two different files have the same name. Make all reports from the same commit. For packages, run mutov once per package.

**`The reports disagree`**

A mutant was killed on a line that coverage says never ran, or the reverse. Make both reports from the same commit, with the same tests.

**`mutants are still Pending`**

The mutation run stopped before the end, or you ran only a part of the mutants. The scores cover only what finished.

**`Lines without coverage data: ... with missed changes`**

This is normal, often in statements over several lines. These lines count for `--max-weak-lines`. [More](how-it-works.md#lines-without-coverage-data).

## Changed lines

**`git does not know ...`** or **`git finds no common commit`**

CI often fetches only the last commit. On your own machine, run the command in the message. In CI, fetch everything: `fetch-depth: 0` in GitHub, `GIT_DEPTH: 0` in GitLab, `clone: depth: full` in Bitbucket.

**`git does not track ... of the reports below --root`**

git cannot show what changed in these files, so they are not in the results. Ignored files are often generated code, and need nothing. For a submodule, set `--root` to its folder and use its own reports. If git tracks none of the files, it is an error. The message says what to do.

**`missed changes that reach into changed lines but start on an unchanged line`**

These start on an unchanged line and reach into a changed one, for example a condition over several lines. Run mutov without `--diff-base` to see them.

**`No changed line is in the reports, so the thresholds were not applied.`**

The branch changed no file that is in the reports, for example only documentation. Nothing to do.

**`Files in the reports changed, but not on a measured line`**

This is normal for comments and declarations. If you changed other code, the reports are old. Run your tests and the mutation tool again.

**`No mutant in the mutation report ... has a result that counts`**

A threshold is set, but the mutants ended with an error, for example because the tests could not start. Look at the log of the mutation tool. If all mutants are `Ignored`, check its ignore settings. With `--diff-base` that is only a warning, but a limit for a mutation score can still fail as `n/a`.

**`The coverage report ... has no measured lines`** or **`The mutation report ... has no mutants`**

A threshold is set, and the report is empty. Usually the tests failed, or the tool does not know your source folder. Look at the log of that step.

If you mutate only changed files, the report is also empty when none of them has code. That passes only if the branch changed [no code](configuration.md#when-no-code-changed). For other files, such as a test, a stylesheet or a `Makefile`, leave out mutov in that CI run, or run the mutation tool on the whole project.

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
