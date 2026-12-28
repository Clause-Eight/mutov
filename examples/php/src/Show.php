<?php

declare(strict_types=1);

namespace Booking;

final class Show
{
    public function __construct(
        private readonly int $capacity,
        private int $sold,
    ) {
    }

    public function book(int $seats): int
    {
        if ($seats > $this->capacity - $this->sold) {
            throw new \DomainException('Not enough seats');
        }
        $this->sold += $seats;

        return $this->sold;
    }

    public function sold(): int
    {
        return $this->sold;
    }
}
