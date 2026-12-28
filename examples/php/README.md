# PHP: PHPUnit and Infection

Books seats for a show, tested with PHPUnit 13.5.6 and Infection 0.35.16.

The reports are in this folder, so you can start with mutov:

```sh
mutov --root examples/php
```

It shows one weak line, `src/Show.php:17`, which checks the free seats. The tests still pass when
`-` becomes `+`, because every test starts with an empty hall: minus zero is plus zero. With 60 of 100
seats sold, the changed code would sell up to 160 more. They also pass when `>` becomes `>=`, which would never
sell the last seats.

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

To fix the weak line, add this test and make the reports again. It catches both changes:

```php
public function testCountsTheSeatsThatAreAlreadySold(): void
{
    $show = new Show(capacity: 100, sold: 60);
    self::assertSame(100, $show->book(40));

    $this->expectException(\DomainException::class);
    $show->book(1);
}
```

Both tools need a coverage driver: PCOV or Xdebug. mutov reads Infection's HTML report, which has
the results of every mutant inside, see `logs` in `infection.json5`.
