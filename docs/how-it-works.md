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

Two tools often name the same file differently: `/app/src/a.js` in one report and `src/a.js` in the other. A wrong match would give a believable but wrong report, so mutov follows fixed rules and does not guess:

1. Turn `\` into `/`, apply `--path-map`, and take away the `--root` folder.
2. Match equal paths.
3. Look for the files below `--root`, to add a missing source folder (`src/main/java`) or remove another machine's folder (`/app`).
4. Otherwise, match if one path is the whole end of the other, longest match first.
5. If two files fit equally well, stop with an error and list them.
6. If no file matches at all, stop with an error.

It always prints how many files matched.

A file in only one report stays in the result. "Not mutated" files have no mutation score, and files with "no coverage data" have no line coverage.

## Mutants that have no line state

Some mutants start on a line that the coverage tool does not count, often in a statement that spans several lines. They count in the mutation score but in no line state, and they are not findings. mutov prints how many there are, and how many of them survived.

## When the reports disagree

If a mutant was killed on a line that coverage says never ran, the reports probably come from different commits or different tests. mutov keeps both facts and warns.

## Several reports

Repeat `--coverage` to add up unit and integration tests: hits on the same line are summed. Repeat `--mutation` for several packages or runs. If the same mutant is in more than one report, its best result counts: killed in one run is killed.

## Changed lines only

With `--diff-base origin/main`, mutov asks git which lines you added or changed since your branch left `main`. Uncommitted changes and new files that git does not track yet count too, but not ignored files. Scores, thresholds and findings then cover only those lines.

Deleting code can also weaken tests, but a deleted line has no line to show, so this mode does not see it.

## Order of the findings

A finding is one surviving mutant on a line that tests run. Lines with the most missed changes come first, then path, then line number. That is the whole rule.
