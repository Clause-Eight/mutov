package booking;

public final class Show {
    private final int capacity;
    private int sold;

    public Show(int capacity, int sold) {
        this.capacity = capacity;
        this.sold = sold;
    }

    public int book(int seats) {
        if (seats > capacity - sold) {
            throw new IllegalStateException("Not enough seats");
        }
        sold += seats;
        return sold;
    }

    public int sold() {
        return sold;
    }
}
