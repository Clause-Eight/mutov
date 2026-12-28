<?php

declare(strict_types=1);

namespace Shop;

use InvalidArgumentException;

final class Cart
{
    /** @var array<string, Money> */
    private array $items = [];

    public function add(string $name, Money $price): void
    {
        if ($price->amount() < 0) {
            throw new InvalidArgumentException('The price is negative');
        }
        $this->items[$name] = $price;
    }

    public function total(bool $isMember): Money
    {
        $total = array_sum(array_map(
            static fn (Money $price): int => $price->amount(),
            $this->items,
        ));
        $discount = match (true) {
            $isMember && $total >= 100 => intdiv($total, 10),
            default => 0,
        };

        return new Money(
            $total - $discount,
            'EUR',
        );
    }

    public function names(): array
    {
        return [
            'first' => array_key_first($this->items),
            'last' => array_key_last($this->items),
        ];
    }
}

function shout(string $text): string
{
    return strtoupper($text);
}
