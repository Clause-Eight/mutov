# In CI

The order is always the same: run the tests with coverage, run the mutation tool, run mutov. The examples use the npm scripts of [examples/javascript](../examples/javascript). Replace them with the commands from [your language's page](README.md).

## Comment first, block later

A red build on day one makes people turn a tool off. We suggest three steps:

1. **Report only.** Look at changed lines, set no threshold. Read the results for a week or two and add `ignore` patterns for noise.
2. **Block new weak lines.** Add `max-weak-lines: 0` with `diff-base`. Old code stays as it is, new code has to be checked.
3. **Keep the whole project from getting worse.** On the main branch, without `diff-base`, set `max-weak-lines` to today's number and lower it over time.

### Block later

A pull request that changes no code, for example only documentation or `ci.yml`, passes every threshold, because mutov looks only at code. [The details](configuration.md#when-no-code-changed).

For code, prefer `max-weak-lines` in pull requests. Percentages jump in small changes: one missed mutant of two is already 50%. And if the changed lines have no mutants, the mutation score is `n/a`, which fails a threshold on it. Percentages are about all changed lines, so good results of one file can hide weak ones in another. Use `--max-weak-lines 0` if no survivor may pass.

Give mutov the reports of all packages that the branch changed. A new package can have a path that an older one has too, such as `src/index.js`. If both changed and only one has a report, mutov stops with exit code 2.

An equivalent mutant can block a pull request, because no test can notice it. Agree what to do then: an [`ignore` pattern](configuration.md#ignoring-noise), or the mutation tool's own comment to skip a line.

## GitHub

```yaml
name: tests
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
        id: mutov
        with:
          diff-base: auto
      - uses: actions/upload-artifact@v7
        if: always()
        with:
          name: mutov
          path: mutov-report
```

You get one comment that is kept up to date, a job summary, and annotations on the first 10 lines with a missed change (GitHub shows no more per step). `fetch-depth: 0` lets mutov find where the branch started. Do not set `filter` in the checkout (a partial clone): mutov never lets git fetch missing objects, so `diff-base` would fail. If you need one, run `git fetch --refetch --no-filter` first.

The artifact holds your source code. In a public repository anyone can download it. In a private one, everyone with read access can.

The inputs have the same names as the [options](configuration.md#all-options). For `coverage`, `mutation`, `path-map` and `ignore`, write one value per line. These are extra:

| Input | Default | What it does |
|---|---|---|
| `diff-base: auto` | | Uses the base of the pull request, and all lines outside pull requests |
| `annotations` | `true` | Marks lines with a missed change in the diff |
| `comment` | `true` | Writes the pull request comment |
| `name` | | Set a different one for each use, if a pull request needs several comments |
| `token` | the job's token | Writes the comment |

The outputs are `report-dir`, `sarif`, `weak-lines`, `line-coverage`, `mutation-score` and `covered-mutation-score`.

Pull requests from forks get a read-only token, so there is no comment. The summary and annotations still work. Do not switch to `pull_request_target` to change that: it would run a stranger's code with your token.

### Code scanning

Findings can also be alerts under **Security > Code scanning**. This is free for public repositories. Private ones need GitHub Code Security. Add the permission `security-events: write` and this step:

```yaml
      - uses: github/codeql-action/upload-sarif@v4
        with:
          sarif_file: ${{ steps.mutov.outputs.sarif }}
          category: mutov
```

Do this in a job without `diff-base`. Otherwise GitHub closes the alerts on all other lines as fixed.

## GitLab

```yaml
workflow:
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH # gives merge requests something to compare with

mutation tests:
  stage: test
  image: node:22
  script:
    - npm ci
    - npx vitest run --coverage
    - npx stryker run
  artifacts:
    paths:
      - coverage/lcov.info
      - reports/mutation/mutation.json

mutov:
  stage: test
  needs: ["mutation tests"]
  image:
    name: ghcr.io/clause-eight/mutov:1
    entrypoint: [""]
  variables:
    GIT_DEPTH: 0 # for --diff-base
  script:
    # All lines, because GitLab itself compares this report with the one of the target branch.
    - mutov --format html,gitlab
    # The limit is for the lines of the merge request only.
    - |
      if [ -n "$CI_MERGE_REQUEST_DIFF_BASE_SHA" ]; then
        mutov --format text --diff-base "$CI_MERGE_REQUEST_DIFF_BASE_SHA" --max-weak-lines 0
      fi
  artifacts:
    when: always
    paths:
      - mutov-report
    reports:
      codequality: mutov-report/mutov-codequality.json
```

Findings appear in the merge request's code quality report. GitLab compares it with the report of the target branch, so the jobs also run there. Marks in the diff [need GitLab Ultimate](https://docs.gitlab.com/ci/testing/code_quality/).

To only report at first, leave out `--max-weak-lines 0`.

## Bitbucket

Copy [report.py](../integrations/bitbucket/report.py) to `ci/mutov-report.py` in your repository. It shows the scores and weak lines on the pull request, as a Code Insights report. It needs no token.

```yaml
clone:
  depth: full # for --diff-base

pipelines:
  pull-requests:
    "**":
      - step:
          name: Mutation tests
          image: node:22
          script:
            - npm ci
            - npx vitest run --coverage
            - npx stryker run
          artifacts:
            - coverage/lcov.info
            - reports/mutation/mutation.json
      - step:
          name: mutov
          image:
            name: ghcr.io/clause-eight/mutov:1
            run-as-user: 0 # the cloned files belong to root
          script:
            - git fetch origin "+refs/heads/$BITBUCKET_PR_DESTINATION_BRANCH:refs/remotes/origin/$BITBUCKET_PR_DESTINATION_BRANCH"
            - code=0
            - mutov --format json,html,gitlab,text --diff-base "origin/$BITBUCKET_PR_DESTINATION_BRANCH" --max-weak-lines 0 || code=$?
            - if [ "$code" -lt 2 ]; then python -I ci/mutov-report.py mutov-report; fi
            - exit "$code"
          artifacts:
            - mutov-report/**
```

To only report at first, leave out `--max-weak-lines 0`. This is for Bitbucket Cloud, not Data Center.

## Any other CI

mutov needs Python 3.11, the two reports and, for `--diff-base`, git with full history. It exits with 1 if a threshold fails and 2 if it cannot make a report.

There is also a Docker image with git inside:

```sh
docker run --rm -v "$PWD:/work" -u "$(id -u):$(id -g)" ghcr.io/clause-eight/mutov:1
```

## Before a push

With [pre-commit](https://pre-commit.com), in `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/Clause-Eight/mutov
    rev: v1.0.0
    hooks:
      - id: mutov
        args: [--diff-base=origin/main, --max-weak-lines=0]
```

Then `pre-commit install --hook-type pre-push`.

The hook does not run your tests. It reads the reports you made last, so before you push, run your tests with coverage and then the mutation tool.

If you forget, the hook stops the push only when mutov can see that the reports are old. With PIT it often cannot: change `-` to `+` in a Java line, and the old result still counts. [What mutov can see](how-it-works.md#old-reports). So keep the check in CI too, where the reports are always new.
