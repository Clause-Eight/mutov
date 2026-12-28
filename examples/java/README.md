# Java: JaCoCo and PIT

A small shop module, tested with JUnit 6.1.3, JaCoCo 0.8.16 and PIT 1.31.1.

The reports are in this folder, so you can start with mutov:

```sh
mutov --root examples/java
```

It shows one weak line, `src/main/java/shop/Shipping.java:10`. The tests use 80 and 20, but never exactly 50, where shipping becomes
free. So the tests still pass when `>=` becomes `>`.

To make the reports yourself:

```sh
examples/run.sh java      # in Docker
```

or, with the tools on your machine, in this folder:

```sh
mvn test org.pitest:pitest-maven:mutationCoverage
```

To fix the weak line, add this check to the first test and make the reports again:

```java
assertEquals(0, shipping.cost(50, false));
```

PIT writes an HTML report by default. mutov needs the XML one, see `outputFormats` in `pom.xml`.
