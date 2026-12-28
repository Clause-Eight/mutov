<?php

declare(strict_types=1);

namespace Shop;

const LIMIT = 10;

$table = [
    'a' => 1,
    'b' => 2,
];

$double = static function (int $x): int { return $x * 2; };

interface HasName { public function name(): string; }

trait Named
{
    public function name(): string { return 'n'; }

    public function empty(): void
    {
    }
}

enum Size: string
{
    case Small = 's';

    public static function first(): self { return self::Small; }

    public function both(): int { $a = 1;
        return $a; }
}

function twice(int $x): int { return 2 * $x; }
