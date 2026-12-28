const FREE_FROM = 50;

export function shippingCost(total, express = false) {
  if (total < 0) {
    throw new RangeError('total must not be negative');
  }
  const standard = total >= FREE_FROM ? 0 : 5;
  return express ? standard + 10 : standard;
}

export function deliveryDays(express) {
  return express ? 1 : 3;
}
