namespace Shop;

public class Cart
{
    private readonly List<int> prices = new();

    public void Add(int price)
    {
        if (price < 0)
        {
            throw new ArgumentException("The price is negative");
        }
        prices.Add(price);
    }

    public int Total(bool isMember)
    {
        var total = prices.Sum();
        return isMember && total >= 100 ? total - total / 10 : total;
    }

    public int Unused() => 1;
}
