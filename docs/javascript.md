# JavaScript and TypeScript

You need an LCOV coverage report from your test runner and a JSON report from [StrykerJS](https://stryker-mutator.io/docs/stryker-js/introduction/).

## With Vitest

```sh
npm install --save-dev @vitest/coverage-v8 @stryker-mutator/core @stryker-mutator/vitest-runner
npx vitest run --coverage --coverage.reporter=lcov
npx stryker run --testRunner vitest --reporters clear-text,json
mutov
```

## With Jest

```sh
npm install --save-dev @stryker-mutator/core @stryker-mutator/jest-runner
npx jest --coverage
npx stryker run --testRunner jest --reporters clear-text,json
mutov
```

Jest writes LCOV by default. If you set `coverageReporters`, keep `lcov` in the list.

## The reports

| Report | Default place |
|---|---|
| Coverage | `coverage/lcov.info` |
| Mutation | `reports/mutation/mutation.json` |

Tested with Stryker 10.3, Vitest 5.1 and Jest 30.

To avoid typing the Stryker options each time, put them in `stryker.config.json`:

```json
{
  "testRunner": "vitest",
  "mutate": ["src/**/*.js"],
  "reporters": ["clear-text", "json"]
}
```

## Make it faster

Mutate only one file or folder while you work:

```sh
npx stryker run --mutate "src/booking.js"
```

With `--mutate`, Stryker writes no report if none of the files has anything to mutate, and mutov then ends with exit 2. In CI, start both only when source files changed. Do not skip mutov because the report is missing: that would also hide a run that crashed.

`npx stryker run --incremental` reuses earlier results for code that did not change. See [Stryker's guide](https://stryker-mutator.io/docs/stryker-js/incremental/).

A complete sample is in [examples/javascript](../examples/javascript).
