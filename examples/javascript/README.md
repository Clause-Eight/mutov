# JavaScript: Vitest and StrykerJS

A small shop module, tested with Vitest 5.1.2 and StrykerJS 10.3.0.

The reports are in this folder, so you can start with mutov:

```sh
mutov --root examples/javascript
```

It shows one weak line, `src/shipping.js:7`. The tests use 80 and 20, but never exactly 50, where shipping becomes
free. So the tests still pass when `>=` becomes `>`.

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

To fix the weak line, add this check to the first test and make the reports again:

```js
expect(shippingCost(50)).toBe(0);
```

StrykerJS writes the JSON report only when `json` is in `reporters`, see `stryker.config.json`. It
needs the `ps` command, which the `slim` Node images do not have.
