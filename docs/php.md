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

Both work. For Clover, use `--coverage-clover build/logs/clover.xml`.

PHPUnit counts some lines that it does not list in these reports: in Clover, code that shares a line with a method declaration, and in Cobertura, code outside functions and classes. Line coverage can then differ a little from the number PHPUnit prints. mutov warns when it sees this.

## Make it faster

Mutate only one file or folder:

```sh
vendor/bin/infection --filter=src/Shipping.php --logger-html=build/infection.html
```

A complete sample is in [examples/php](../examples/php).
