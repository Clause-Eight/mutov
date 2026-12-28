<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Clause-Eight/mutov/main/assets/mutov-clause-eight-dark.svg">
  <img src="https://raw.githubusercontent.com/Clause-Eight/mutov/main/assets/mutov-clause-eight.svg" alt="mutov, by Clause Eight" width="420">
</picture>

**mutov: coverage + mutation report.** It joins the two reports you already have and shows which lines your tests run but can change without a test failing.

One command and one report for JavaScript, PHP, Java, Python, .NET and mixed projects. mutov does not run tests and does not make mutants. It only reads reports, so your test setup stays as it is.

## The problem

This function books seats for a show. Its two tests check the result, the counter and the refusal. Both pass, and line coverage is 100%.

```js
export function book(show, seats) {
  if (seats > show.capacity - show.sold) {
    throw new Error("Not enough seats");
  }
  show.sold += seats;
  return show.sold;
}
```

```js
test("books seats", () => {
  const show = { capacity: 100, sold: 0 };
  expect(book(show, 2)).toBe(2);
  expect(show.sold).toBe(2);
});

test("refuses more seats than the hall has", () => {
  const show = { capacity: 100, sold: 0 };
  expect(() => book(show, 101)).toThrow("Not enough seats");
  expect(show.sold).toBe(0);
});
```

Now change `-` to `+`. With 60 of 100 seats sold, the next customer can book 160. Both tests still pass, because each one starts with an empty hall. Coverage cannot tell you: it only knows that the line ran.

Mutation testing tools find this. They make small changes to your code, called mutants, and run your tests against each one. A mutant that no test notices has *survived*. mutov puts those results next to your coverage, line by line:

```
src/booking.js:2: Tests still pass with `seats >= show.capacity - show.sold` instead of `seats > show.capacity - show.sold` [EqualityOperator]
src/booking.js:2: Tests still pass with `show.capacity + show.sold` instead of `show.capacity - show.sold` [ArithmeticOperator]
```

One new test fixes both: with 60 seats sold, 41 more are refused and 40 are booked.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Clause-Eight/mutov/main/docs/images/report-file-dark.png">
  <img src="https://raw.githubusercontent.com/Clause-Eight/mutov/main/docs/images/report-file-light.png" alt="A file in the mutov report: 100% line coverage, 73.68% mutation score. Below two of its lines are five changes with which the tests still pass.">
</picture>

One file of the open source project [itsdangerous](https://github.com/pallets/itsdangerous) (BSD-3-Clause) in the report. Its line coverage is 100%, and five changes to it went unnoticed.

## Do you need it?

Probably, if you have coverage and mutation reports from more than one tool or language, or want one check for both in CI.

Probably not, if:

- you do not run mutation testing yet. Set up a tool for your language first (links below).
- your project is only Java. [PIT's own HTML report](https://pitest.org) already shows line coverage and mutants on each line.

Stryker's and Infection's own reports show mutants in more detail, but not the lines that ran and were never mutated. [The comparison](https://github.com/Clause-Eight/mutov/blob/main/docs/comparison.md) covers other tools.

## Install

You need Python 3.11 or newer. mutov has no other dependencies. Your project can be in any language.

```sh
pipx install mutov
```

`uv tool install mutov` and `pip install mutov` work too.

## Your first report

You need one coverage report and one mutation report. No mutation tool yet? Set one up for [JavaScript or TypeScript](https://github.com/Clause-Eight/mutov/blob/main/docs/javascript.md), [PHP](https://github.com/Clause-Eight/mutov/blob/main/docs/php.md), [Java](https://github.com/Clause-Eight/mutov/blob/main/docs/java.md), [Python](https://github.com/Clause-Eight/mutov/blob/main/docs/python.md) or [another language](https://github.com/Clause-Eight/mutov/blob/main/docs/other-languages.md).

Then, in your project folder:

```sh
mutov
```

It looks for reports in the usual places. If yours are somewhere else, name them:

```sh
mutov --coverage coverage/lcov.info --mutation reports/mutation/mutation.json
```

Open `mutov-report/mutov.html`.

To try it without your own project, use the sample app. You need Node.js 24:

```sh
git clone https://github.com/Clause-Eight/mutov
cd mutov/examples/javascript
npm ci
npm test
npm run mutation
mutov
```

## What the four states mean

Every line that can run gets one of them:

| State | Meaning | What to do |
|---|---|---|
| Weak | Tests run it, but still pass with at least one change to it | Look at the change, see below |
| Verified | Tests run it and noticed every change that was tried | Nothing |
| Unjudged | Tests run it, but no change was tried on it | Nothing yet. It is unknown, not good |
| Uncovered | No test runs it | Write a test, if the line matters |

A weak line has one of three cures:

- **A new input.** No test uses a value for which the change matters, like the 60 sold seats above.
- **A stronger check.** A test uses such a value, but does not look at the result that changes.
- **Nothing.** The change makes no difference to any result. This is called an equivalent mutant.

mutov shows line coverage and mutation score side by side. It never mixes them into one number, because [that would hide which one is bad](https://github.com/Clause-Eight/mutov/blob/main/docs/how-it-works.md#why-there-is-no-single-score).

## What it reads and writes

| | Formats |
|---|---|
| Coverage | LCOV, Cobertura, Clover, JaCoCo |
| Mutation | StrykerJS, Stryker.NET, Infection, PIT, mutmut 3 |
| For people | HTML, Markdown, plain text |
| For tools | JSON, SARIF, GitHub annotations, GitLab Code Quality, SonarQube, [a task list for coding agents](https://github.com/Clause-Eight/mutov/blob/main/docs/ai-agents.md) |

The [language guides](https://github.com/Clause-Eight/mutov/blob/main/docs/README.md) name the versions we tested.

## In a pull request

This checks only the lines that the pull request changed. It writes a comment, marks weak lines in the diff, and does not block anything:

```yaml
on: pull_request
permissions:
  contents: read
  pull-requests: write
jobs:
  mutov:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
      - uses: actions/setup-node@v7
        with:
          node-version: 24
      - run: npm ci
      - run: npm test
      - run: npm run mutation
      - uses: Clause-Eight/mutov@v1
        with:
          diff-base: auto
```

When the team trusts it, add `max-weak-lines: 0` to block new weak lines. See [CI](https://github.com/Clause-Eight/mutov/blob/main/docs/ci.md) for GitLab, Bitbucket and thresholds.

## Limits

- mutov does not run tests or make mutants. If the reports are old or wrong, so is the result. It [notices only some old reports](https://github.com/Clause-Eight/mutov/blob/main/docs/how-it-works.md#old-reports), so make new ones first.
- Mutation testing is slow, because it runs your tests many times. Start with one folder, or with changed files.
- Some surviving mutants change nothing that matters, such as a log message. [`--ignore`](https://github.com/Clause-Eight/mutov/blob/main/docs/configuration.md#ignoring-noise) leaves them out of the list, keeps them in the scores and always prints how many.
- A verified line is not proven correct. It means the tests noticed the changes that your tool tried.
- PIT does not report the changed code, so mutov shows PIT's description of the change.

**The HTML report contains your source code.** Share it only with people who may see the repository, or use `--no-source`. The command makes no network calls and collects nothing.

## More

[Documentation](https://github.com/Clause-Eight/mutov/blob/main/docs/README.md) · [Configuration](https://github.com/Clause-Eight/mutov/blob/main/docs/configuration.md) · [Troubleshooting](https://github.com/Clause-Eight/mutov/blob/main/docs/troubleshooting.md) · [Comparison with other tools](https://github.com/Clause-Eight/mutov/blob/main/docs/comparison.md) · [Contributing](https://github.com/Clause-Eight/mutov/blob/main/CONTRIBUTING.md) · [Security](https://github.com/Clause-Eight/mutov/blob/main/SECURITY.md)

Apache-2.0. Made by [Clause Eight](https://clauseeight.eu).
