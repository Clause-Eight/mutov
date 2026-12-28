<?php

declare(strict_types=1);

namespace Shop;

final class Shipping
{
    private const FREE_FROM = 50;

    public function cost(int $total, bool $express = false): int
    {
        if ($total < 0) {
            throw new \InvalidArgumentException('total must not be negative');
        }
        $standard = $total >= self::FREE_FROM ? 0 : 5;

        return $express ? $standard + 10 : $standard;
    }
}
