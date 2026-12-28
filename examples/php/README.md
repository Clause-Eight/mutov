# PHP: PHPUnit and Infection

A small shop module, tested with PHPUnit 13.5.6 and Infection 0.35.16.

The reports are in this folder, so you can start with mutov:

```sh
mutov --root examples/php
```

It shows one weak line, `src/Shipping.php:16`. The tests use 80 and 20, but never exactly 50, where shipping becomes
free. So the tests still pass when `>=` becomes `>`.

To make the reports yourself:

```sh
examples/run.sh php      # in Docker
```

or, with the tools on your machine, in this folder:

```sh
composer install
vendor/bin/phpunit --coverage-clover build/clover.xml
vendor/bin/infection   # build/infection.html
```

To fix the weak line, add this check to the first test and make the reports again:

```php
self::assertSame(0, (new Shipping())->cost(50));
```

Both tools need a coverage driver: PCOV or Xdebug. mutov reads Infection's HTML report, which has
the results of every mutant inside, see `logs` in `infection.json5`.
