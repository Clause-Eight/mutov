import { describe, expect, it } from 'vitest';
import { deliveryDays, shippingCost } from '../src/shipping.js';

describe('shippingCost', () => {
  // Weak on purpose: no test uses exactly 50, where shipping becomes free.
  it('is free for large orders', () => {
    expect(shippingCost(80)).toBe(0);
    expect(shippingCost(20)).toBe(5);
  });

  it('adds a fee for express', () => {
    expect(shippingCost(20, true)).toBe(15);
  });

  it('refuses a negative total', () => {
    expect(() => shippingCost(-1)).toThrow('total must not be negative');
    expect(shippingCost(0)).toBe(5);
  });
});

describe('deliveryDays', () => {
  it('is faster for express', () => {
    expect(deliveryDays(true)).toBe(1);
    expect(deliveryDays(false)).toBe(3);
  });
});
