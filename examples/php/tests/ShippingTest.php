<?php

declare(strict_types=1);

namespace Shop\Tests;

use PHPUnit\Framework\Attributes\CoversClass;
use PHPUnit\Framework\TestCase;
use Shop\Shipping;

#[CoversClass(Shipping::class)]
final class ShippingTest extends TestCase
{
    // Weak on purpose: no test uses exactly 50, where shipping becomes free.
    public function testLargeOrdersAreFree(): void
    {
        self::assertSame(0, (new Shipping())->cost(80));
        self::assertSame(5, (new Shipping())->cost(20));
    }

    public function testExpressAddsAFee(): void
    {
        self::assertSame(15, (new Shipping())->cost(20, true));
    }

    public function testNegativeTotalIsRefused(): void
    {
        self::assertSame(5, (new Shipping())->cost(0));
        $this->expectException(\InvalidArgumentException::class);
        (new Shipping())->cost(-1);
    }
}
