# PHP

You need a coverage report from PHPUnit and an HTML report from [Infection](https://infection.github.io). Infection's HTML report holds the data that mutov reads. Its `json` log is a different format and does not work.

PHPUnit needs a coverage driver: [PCOV](https://github.com/krakjoe/pcov) or [Xdebug](https://xdebug.org/docs/code_coverage).

```sh
composer config allow-plugins.infection/extension-installer true
composer require --dev infection/infection
vendor/bin/phpunit --coverage-cobertura build/logs/cobertura.xml
vendor/bin/infection --logger-html=build/infection.html
mutov
```

The first line allows Composer to run Infection's own plugin, which registers Infection extensions that you install.

| Report | Default place |
|---|---|
| Coverage | `build/logs/cobertura.xml` or `build/logs/clover.xml` |
| Mutation | `build/infection.html` |

Tested with PHPUnit 13.5 and Infection 0.35.

If Infection has no configuration yet, it asks a few questions on the first run. Or write `infection.json5` yourself:

```json5
{
    "source": { "directories": ["src"] },
    "logs": { "html": "build/infection.html" }
}
```

With that `logs` entry you can leave out `--logger-html`.

## Cobertura or Clover?

Both work. For Clover, use `--coverage-clover build/logs/clover.xml`.

PHPUnit counts some lines that it does not list in these reports: in Clover, code that shares a line with a method declaration, and in Cobertura, code outside functions and classes. Line coverage can then differ a little from the number PHPUnit prints. mutov warns when it sees this.

## Two things that raise the score

**Uncovered code is left out.** By default, Infection 0.35 does not mutate code that no test runs. The mutation score is then the same as the covered mutation score, and can be 100% while some code has no tests. Line coverage shows those lines. To count them in the mutation score too, run Infection with [`--with-uncovered`](https://infection.github.io/guide/command-line-options.html).

**Timeouts count as noticed**, in Infection and in mutov. If Infection also runs PHPStan on the mutants that your tests miss, a short time limit can stop PHPStan early. A mutant that really survives is then reported as a timeout. In our trial with [firebase-php](https://github.com/beste/firebase-php), we ran 15 timeouts again with a longer limit, and 10 of them survived.

mutov prints the number of timeouts. If there are many, raise the limit in `infection.json5`. It is in seconds, and 10 if you do not set it:

```json5
{
    "timeout": 60
}
```

## Make it faster

Mutate only one file or folder:

```sh
vendor/bin/infection --filter=src/Show.php --logger-html=build/infection.html
```

A complete sample is in [examples/php](../examples/php).
