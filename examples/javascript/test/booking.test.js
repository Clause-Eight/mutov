import { expect, test } from 'vitest';
import { book } from '../src/booking.js';

test('books seats', () => {
  const show = { capacity: 100, sold: 0 };
  expect(book(show, 2)).toBe(2);
  expect(show.sold).toBe(2);
});

test('refuses more seats than the hall has', () => {
  const show = { capacity: 100, sold: 0 };
  expect(() => book(show, 101)).toThrow('Not enough seats');
  expect(show.sold).toBe(0);
});
