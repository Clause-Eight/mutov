package shop;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import org.junit.jupiter.api.Test;

class ShippingTest {
    private final Shipping shipping = new Shipping();

    // Weak on purpose: no test uses exactly 50, where shipping becomes free.
    @Test
    void largeOrdersAreFree() {
        assertEquals(0, shipping.cost(80, false));
        assertEquals(5, shipping.cost(20, false));
    }

    @Test
    void expressAddsAFee() {
        assertEquals(15, shipping.cost(20, true));
    }

    @Test
    void negativeTotalIsRefused() {
        assertEquals(5, shipping.cost(0, false));
        assertThrows(IllegalArgumentException.class, () -> shipping.cost(-1, false));
    }
}
