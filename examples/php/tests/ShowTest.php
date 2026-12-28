<?php

declare(strict_types=1);

namespace Booking\Tests;

use Booking\Show;
use PHPUnit\Framework\Attributes\CoversClass;
use PHPUnit\Framework\TestCase;

#[CoversClass(Show::class)]
final class ShowTest extends TestCase
{
    public function testBooksSeats(): void
    {
        $show = new Show(capacity: 100, sold: 0);

        self::assertSame(2, $show->book(2));
        self::assertSame(5, $show->book(3));
        self::assertSame(5, $show->sold());
    }

    public function testRefusesMoreSeatsThanTheHallHas(): void
    {
        $show = new Show(capacity: 100, sold: 0);

        try {
            $show->book(101);
            self::fail('The booking was accepted.');
        } catch (\DomainException $error) {
            self::assertSame('Not enough seats', $error->getMessage());
        }
        self::assertSame(0, $show->sold());
    }
}
