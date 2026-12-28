# Other languages

mutov does not care about the language. It cares about the report format.

**Coverage**: LCOV, Cobertura, Clover or JaCoCo. Most coverage tools can write LCOV or Cobertura.

**Mutation**: any tool that writes the [mutation-testing-report-schema](https://github.com/stryker-mutator/mutation-testing-elements/tree/master/packages/report-schema) JSON format, or an HTML report made with Stryker's mutation-testing-elements.

## C# and .NET

With [coverlet](https://github.com/coverlet-coverage/coverlet), which the xUnit template includes, and [Stryker.NET](https://stryker-mutator.io/docs/stryker-net/introduction/). In the test project folder:

```sh
dotnet tool install -g dotnet-stryker
dotnet test --collect:"XPlat Code Coverage"
dotnet stryker --reporter json --reporter cleartext
```

Coverlet writes to a folder with a new name on each run, so name the coverage file. Run this in the folder that holds both projects:

```sh
mutov --coverage Shop.Tests/TestResults/<run>/coverage.cobertura.xml \
      --mutation Shop.Tests/StrykerOutput/<run>/reports/mutation-report.json
```

Tested with .NET 10 and Stryker.NET 5.2.

## Scala

[Stryker4s](https://stryker-mutator.io/docs/stryker4s/configuration/#reporters-string) writes the same JSON format with its `json` reporter. We have not tested it. If it fails, please [open an issue](https://github.com/Clause-Eight/mutov/issues) with a small report.

## Your tool writes something else

You have two choices:

- Convert its output to the Stryker schema. mutov needs only these fields:

  ```json
  {
    "schemaVersion": "2",
    "thresholds": { "high": 80, "low": 60 },
    "files": {
      "src/booking.rb": {
        "language": "ruby",
        "source": "def book(show, seats)\n  raise \"Not enough seats\" if seats > show.capacity - show.sold\n  show.sold += seats\nend\n",
        "mutants": [
          {
            "id": "1",
            "mutatorName": "ArithmeticOperator",
            "replacement": "show.capacity + show.sold",
            "location": {
              "start": { "line": 2, "column": 39 },
              "end": { "line": 2, "column": 64 }
            },
            "status": "Survived"
          }
        ]
      }
    }
  }
  ```

  Lines and columns start at 1, and the end column is the one after the last character. `status` is one of `Killed`, `Timeout`, `Survived`, `NoCoverage`, `CompileError`, `RuntimeError`, `Ignored`, `Pending`. `replacement` and `source` are optional, but without them the report cannot show what changed.

- Add a parser. [CONTRIBUTING.md](../CONTRIBUTING.md#add-a-parser) shows how.
