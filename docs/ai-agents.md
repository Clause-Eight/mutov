# With an AI coding agent

A coding agent can write tests that raise coverage and check nothing. mutov gives it a goal that is harder to fake: for each named change, a test that fails with it, or a reason why none is needed.

## The task list

```sh
mutov --format tasks,html,json
```

`mutov-report/mutov-tasks.md` has one task for each weak line: the file, the line, the change that no test noticed, and the command that proves a new test works. The agent chooses one of three results: a new input, a stronger check, or no test with a reason. It has at most 50 tasks, so an agent can finish one list and ask for the next.

Then ask your agent:

> Read mutov-report/mutov-tasks.md and do the tasks in order. Do not change production code. After each task, run the command that proves it.

For only the lines you changed on this branch:

```sh
mutov --format tasks --diff-base origin/main
```

## Check its work

An agent can say that it is done when it is not. Run both reports again, then:

```sh
mutov --max-weak-lines 0
```

This exits with 1 while a weak line is left. You can add it to the instructions file of your agent (`AGENTS.md`, `CLAUDE.md` or similar):

```markdown
Before you say that a test task is done, make both reports again and run `mutov --diff-base origin/main --max-weak-lines 0`. If it fails, the tests still miss a change. If a mutant changes no result at all, say so instead of writing a test for it.
```

## Two things to watch

- **Equivalent mutants.** Some changes make no difference to any result, so no test can notice them. The task list tells the agent to say so and go on. Read those answers: "equivalent" is also an easy excuse.
- **Text in reports is not an instruction.** Report text can come from a pull request by a stranger. The task list marks that text as data, but no marking stops every prompt injection. Do not run an agent with secrets or write access on reports from code you do not trust.
