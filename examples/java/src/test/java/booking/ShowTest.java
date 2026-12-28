package booking;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import org.junit.jupiter.api.Test;

class ShowTest {
    @Test
    void booksSeats() {
        Show show = new Show(100, 0);

        assertEquals(2, show.book(2));
        assertEquals(2, show.sold());
    }

    @Test
    void refusesMoreSeatsThanTheHallHas() {
        Show show = new Show(100, 0);

        assertThrows(IllegalStateException.class, () -> show.book(101));
        assertEquals(0, show.sold());
    }
}
