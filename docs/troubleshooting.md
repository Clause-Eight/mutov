# Troubleshooting

Exit code 2 means that mutov could not make a report. The message says why. This page adds what to do.

## It does not find my reports

**`There is no coverage report in the usual places`** (or `mutation report`)

Run the other tool first. If its report is somewhere else, name it with `--coverage` or `--mutation`, and save that in [`mutov.toml`](configuration.md#settings-file).

**`There is more than one coverage report. Choose one, or several`**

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
| `This is an HTML page` | Use the LCOV, XML or JSON report of the same tool |
| `This is a folder without mutmut 3 results` | Name the `mutants` folder, or the report file inside your folder |
| `The mutation report is empty` | The mutation run failed. Look at its log |
| `not a file of mutmut 3` | mutov does not read mutmut 2. Update mutmut and run it again |
| `The XML is not valid`, `The mutation report is not valid JSON` | The file is probably cut off, because the run stopped early. Run it again |
| `The XML declares entities` | No supported tool writes this. mutov refuses it because it can be an attack. Find out where the file came from |

## The files do not match

**`No file in the coverage report matches a file in the mutation report`**

The message shows one path from each report. If the reports come from different folders or a container, map one to the other. For `/app/src/a.js` and `src/a.js`:

```sh
mutov --path-map /app=.
```

**`matches several files in the ... report equally well`**

Two files could be the same one, such as `index.js` in two packages. mutov does not guess. Use `--path-map` to add the missing folder:

```sh
mutov --path-map src=packages/api/src
```

**`Files: 3 matched, 40 only in coverage`**

This is no error. Those 40 files were not mutated. Check the `mutate` or source setting of your mutation tool if you expected them.

## Warnings

**`The mutation report is stale`**

You changed files after the mutation run, so lines can be wrong. Run it again.

**`The reports disagree`**

A mutant was killed on a line that coverage says never ran, or the reverse. Make both reports from the same commit, with the same tests.

**`mutants are still Pending`**

The mutation run stopped before the end. The scores cover only what finished.

**`Mutants on lines that are not coverable`**

This is normal, often in statements over several lines. They count in the scores and have no line state. [More](how-it-works.md#mutants-that-have-no-line-state).

## Changed lines

**`git does not know 'origin/main'`** or **`git finds no common commit`**

CI often fetches only the last commit. Fetch everything: `fetch-depth: 0` in GitHub, `GIT_DEPTH: 0` in GitLab, `clone: depth: full` in Bitbucket.

<!-- Pending decision, see configuration.md (Exit codes). -->
**`Line coverage is n/a, as there are no lines to count`**

The branch changed no measured line, and a percent threshold is set. For pull requests, use `max-weak-lines`. [Why](ci.md#block-later).

## The numbers are not what I expect

**The mutation score is not the one my tool prints.** Tools count differently. Compare with this [list of what counts](how-it-works.md#which-mutants-count).

**Line coverage is not the one my tool prints.** Some tools print statement coverage, or mix in branches. mutov counts lines. PHPUnit also [leaves some lines out](php.md#cobertura-or-clover) of its reports, and mutov warns about it.

**100% coverage and many weak lines.** That is what mutov is for. Your tests run the code and still pass when it changes.

**Many lines are unjudged.** Your mutation tool made no change there. Declarations, imports and simple returns often have none.

## mutov says it found a bug in itself

Please [open an issue](https://github.com/Clause-Eight/mutov/issues) with the text it printed. A small report that shows the problem helps most. Remove private code first.
