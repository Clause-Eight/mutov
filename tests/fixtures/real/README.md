# Reports from real tools

Each file here was written by the tool itself. Nothing was edited, apart from the cuts named below.

| Folder | Tools | Project |
|---|---|---|
| `php` | PHPUnit 12.5.51 with php-code-coverage 12.5.11, PCOV 1.0.12, PHP 8.4.29; Infection 0.35.16 | Sample shop in `php/src`. The `more-` files come from a second run that includes `helpers.php`. |
| `python` | coverage.py 7.18.1, Python 3.13.18; mutmut 3.10.0 and 3.5.0 | Sample shop in `python/src` |
| `java` | JaCoCo 0.8.16, PIT 1.31.1 with the JUnit 5 plugin 1.2.3, Java 21 | Apache Commons CLI, commit 4633a76, Apache-2.0. Cut down to three classes in `jacoco.xml`, and to the same classes plus one mutant for each other status in `mutations.xml`. |
| `java/openclover.xml` | OpenClover 5.1.1, Java 17 | A sample shop of one class |
| `dotnet` | coverlet.collector 6, .NET 10; Stryker.NET 5.2.0 | Sample shop in `dotnet/Shop`. The viewer script is cut out of `mutation-report.html`. |
| `js` | Jest 30.0.5; StrykerJS 10.3.0, Node.js 24 | vercel/ms, commit 4ff48ce, MIT. The viewer script and the lists of tests are cut out of `mutation.html` and `mutation.json`. |
| `dotnet/old-statuses.json` | An early Stryker.NET | `packages/elements/testResources/csharp-example/mutation-report.json` of stryker-mutator/mutation-testing-elements, commit c2043088, Apache-2.0, unchanged. It has the old status names BuildError and Skipped. |
