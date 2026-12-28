# Java: JaCoCo and PIT

Books seats for a show, tested with JUnit 6.1.3, JaCoCo 0.8.16 and PIT 1.31.1.

The reports are in this folder, so you can start with mutov:

```sh
mutov --root examples/java
```

It shows one weak line, `src/main/java/booking/Show.java:13`, which checks the free seats. The tests still pass when
`-` becomes `+`, because every test starts with an empty hall: minus zero is plus zero. With 60 of 100
seats sold, the changed code would sell up to 160 more. They also pass when `>` becomes `>=`, which would never
sell the last seats.

To make the reports yourself:

```sh
examples/run.sh java      # in Docker
```

or, with the tools on your machine, in this folder:

```sh
mvn test org.pitest:pitest-maven:mutationCoverage
```

To fix the weak line, add this test and make the reports again. It catches both changes:

```java
@Test
void countsTheSeatsThatAreAlreadySold() {
    Show show = new Show(100, 60);

    assertThrows(IllegalStateException.class, () -> show.book(41));
    assertEquals(100, show.book(40));
}
```

PIT writes an HTML report by default. mutov needs the XML one, see `outputFormats` in `pom.xml`.
