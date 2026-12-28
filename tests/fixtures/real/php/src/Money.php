<?php

declare(strict_types=1);

namespace Shop;

final class Money
{
    public function __construct(private int $amount, private string $currency = 'EUR') {}

    public function amount(): int { return $this->amount; }

    public function currency(): string
    {
        return $this->currency;
    }

    public function unused(): int { return $this->amount + 1; }
}
