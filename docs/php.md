# PHP

You need a coverage report from PHPUnit and an HTML report from [Infection](https://infection.github.io). Infection's HTML report holds the data that mutov reads. Its `json` log is a different format and does not work.

PHPUnit needs a coverage driver: [PCOV](https://github.com/krakjoe/pcov) or [Xdebug](https://xdebug.org/docs/code_coverage).

```sh
composer require --dev infection/infection
vendor/bin/phpunit --coverage-cobertura build/logs/cobertura.xml
vendor/bin/infection --logger-html=build/infection.html
mutov
```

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

Both work. Prefer Cobertura (`--coverage-cobertura`). PHPUnit's Clover report leaves out some lines, so its line coverage can differ from the number PHPUnit prints. mutov warns when it sees this.

## Make it faster

Mutate only one file or folder:

```sh
vendor/bin/infection --filter=src/Shipping.php --logger-html=build/infection.html
```

A complete sample is in [examples/php](../examples/php).
