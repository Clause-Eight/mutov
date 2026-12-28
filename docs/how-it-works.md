# How it works

mutov reads both reports, works out which files are the same, and joins them line by line. It does not run your tests, and it does not make mutants.

## Line states

Each mutant belongs to the line where it starts. Each line that can run gets one state. The first rule that fits wins:

1. **Uncovered**: no test runs the line.
2. **Weak**: tests run it, and at least one mutant on it went unnoticed.
3. **Verified**: tests run it, and every mutant that counts was noticed.
4. **Unjudged**: tests run it, but no mutant on it counts.

Unjudged is not good or bad. No change was tried on that line, so nothing is known about it.

## What a weak line tells you

Only this: your tests still pass with the change. Not why. There are three possible reasons:

- No test uses an input for which the change matters. Add one.
- A test uses such an input, but does not check the result that the change breaks. Check it.
- The change makes no difference to any result. Such a mutant is called equivalent, and no test can notice it. Leave it.

## Which mutants count

| Result in the report | Group | Counts |
|---|---|---|
| Killed, Timeout | Noticed | Yes |
| Survived, NoCoverage | Not noticed | Yes |
| CompileError, RuntimeError | The mutant could not run | No |
| Ignored | Skipped on purpose | No |
| Pending | The run did not finish | No, and mutov warns |

PIT and mutmut use other names. mutov translates them:

| PIT | mutmut | mutov |
|---|---|---|
| KILLED | killed | Killed |
| TIMED_OUT, MEMORY_ERROR | timeout | Timeout |
| SURVIVED | survived | Survived |
| NO_COVERAGE | no tests | NoCoverage |
| NON_VIABLE | caught by type check | CompileError |
| RUN_ERROR | suspicious, segfault | RuntimeError |
| | skipped | Ignored |
| STARTED, NOT_STARTED | not checked | Pending |

mutov also maps the older status names of Stryker.NET. Mutants with a status that it does not know are left out, and it warns.

## The three scores

- **Line coverage** = lines that ran / lines that can run
- **Mutation score** = noticed / (noticed + not noticed)
- **Covered mutation score** = noticed / (noticed + survived). It leaves out mutants on code that no test runs, so it tells you how good the tests you have are.

Totals come from the raw counts, never from the average of the files. If there is nothing to count, the score is `n/a`, not 0% or 100%.

## Why there is no single score

Take two projects. One has 90% coverage and a 50% mutation score: its tests run a lot and check little. The other has 50% and 90%: its tests are good, but there are too few. An average gives both 70%, and they need opposite work. So mutov always shows the scores side by side.

## Matching files

Two tools often name the same file differently: `/app/src/a.js` in one report and `src/a.js` in the other. A wrong match would give a believable but wrong report, so mutov looks for the real files below `--root`:

1. Apply `--path-map`, and take away the `--root` folder.
2. Find the folder where the paths of a report start. The folder of the report itself and those above it come first. The folder that explains the most paths decides for the whole report. This adds a missing `src/main/java` or package folder, and removes another machine's `/app`.
3. Match equal paths. Otherwise, match if one path is the whole end of the other, longest match first.

Two files that both exist are never joined, even if their names look alike. If a path could mean several files, mutov stops with an error. It only warns if there is one report of each kind and both use the same path. If no file matches at all, it stops.

It always prints how many files matched. If the files are not below `--root`, mutov can only compare names, and warns.

### Several packages in one repository

Leave each report in the folder of its package, and name them all. This works without `--path-map`, even if both packages have a `src/index.js`:

```sh
mutov --coverage packages/api/coverage/lcov.info \
      --coverage packages/web/coverage/lcov.info \
      --mutation packages/api/reports/mutation/mutation.json \
      --mutation packages/web/reports/mutation/mutation.json
```

A file in only one report stays in the result. "Not mutated" files have no mutation score, and files with "no coverage data" have no line coverage.

## Lines without coverage data

Some mutants start on a line that the coverage report does not list, often a later line of a long statement. They count in the mutation score, but the line has no state, so it is not called weak.

If such a mutant survived, mutov lists it after the others, marked "no coverage data for this line". The line counts for `--max-weak-lines`, like a weak line. Otherwise leaving a file out of the coverage report would turn a red build green.

## Timeouts

A mutant that makes the tests run too long counts as noticed, as in the mutation tools themselves. But a time limit that is too short can turn a survivor into a timeout. So mutov prints how many there are. If there are many, raise the limit of your mutation tool. For [Infection with PHPStan](php.md#two-things-that-raise-the-score) this matters most.

## Old reports

If you change code and do not run the tools again, the reports describe code that is gone. mutov cannot always see that:

| Report | What mutov compares | What it misses |
|---|---|---|
| StrykerJS, Stryker.NET, Infection | The whole file | Nothing in the files of the report |
| mutmut | The functions that it mutated, and whether each other line was there | Some lines removed or moved outside of those functions |
| PIT and all coverage reports | Only line numbers, because they hold no source | Every edit that moves no lines, and some that do |

For Kotlin, Scala and Groovy, line numbers prove even less, so mutov does not check for lines after the end of the file.

For the reports in the last row, mutov also looks at the time of each source file. If somebody edited the file after the report was written, it prints a warning, but no threshold fails. In a git repository, git must show that edit too: not committed yet, or committed after the report. So a fresh checkout beside the downloaded reports of an earlier job causes no warning. Files that git ignores are left out, and code that a pull brings from older commits is not noticed.

mutov always warns when it sees an old report. With a threshold set, it also [fails](configuration.md#exit-codes). Changed tests are never noticed, because no report holds them.

## When the reports disagree

If a mutant was killed on a line that coverage says never ran, the reports probably come from different commits or different tests. mutov keeps both facts and warns.

## Several reports

Repeat `--coverage` to add up unit and integration tests: hits on the same line are summed. Repeat `--mutation` for several packages or runs. If the same mutant is in more than one report, its best result counts: killed in one run is killed.

## Changed lines only

With `--diff-base origin/main`, mutov asks git which lines you added or changed since your branch left `main`. Uncommitted changes and new files that git does not track yet count too, but not ignored files. Scores, thresholds and findings then cover only those lines.

A mutant belongs to the line where it starts. If it starts on an unchanged line and reaches into a changed one, it is not in the results, but mutov prints how many such missed changes there are.

git cannot show changes in files that are ignored or in a submodule. mutov warns if the reports have such files.

Deleting code can also weaken tests, but a deleted line has no line to show, so this mode does not see it.

## Order of the findings

A finding is one surviving mutant, except on lines that coverage says never ran. A weak line can also have changes that no test reaches, such as the second half of `a && b`. If it has only those, the outputs list the line once. Findings on lines that tests run come first, then those on [lines without coverage data](#lines-without-coverage-data). In each group, lines with the most missed changes come first, then path, then line number. That is the whole rule.
