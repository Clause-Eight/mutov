export function book(show, seats) {
  if (seats > show.capacity - show.sold) {
    throw new Error('Not enough seats');
  }
  show.sold += seats;
  return show.sold;
}
