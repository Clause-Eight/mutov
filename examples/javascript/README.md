# JavaScript: Vitest and StrykerJS

Books seats for a show, tested with Vitest 5.1.2 and StrykerJS 10.3.0.

The reports are in this folder, so you can start with mutov:

```sh
mutov --root examples/javascript
```

It shows one weak line, `src/booking.js:2`, which checks the free seats. The tests still pass when
`-` becomes `+`, because every test starts with an empty hall: minus zero is plus zero. With 60 of 100
seats sold, the changed code would sell up to 160 more. They also pass when `>` becomes `>=`, which would never
sell the last seats.

To make the reports yourself:

```sh
examples/run.sh javascript      # in Docker
```

or, with the tools on your machine, in this folder:

```sh
npm ci
npm test               # coverage/lcov.info
npm run mutation       # reports/mutation/mutation.json
```

To fix the weak line, add this test and make the reports again. It catches both changes:

```js
test('counts the seats that are already sold', () => {
  const show = { capacity: 100, sold: 60 };
  expect(() => book(show, 41)).toThrow('Not enough seats');
  expect(book(show, 40)).toBe(100);
});
```

StrykerJS writes the JSON report only when `json` is in `reporters`, see `stryker.config.json`. It
needs the `ps` command, which the `slim` Node images do not have.
