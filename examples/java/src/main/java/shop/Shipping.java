package shop;

public final class Shipping {
    private static final int FREE_FROM = 50;

    public int cost(int total, boolean express) {
        if (total < 0) {
            throw new IllegalArgumentException("total must not be negative");
        }
        int standard = total >= FREE_FROM ? 0 : 5;
        return express ? standard + 10 : standard;
    }
}
