# Java

PIT's own HTML report already shows line coverage and mutants together. If your project is only Java, look at that first: `target/pit-reports/index.html`. mutov is useful if you want JaCoCo's coverage, thresholds and changed lines in one check, or have other languages too.

You need the XML report of [JaCoCo](https://www.jacoco.org/jacoco/) and the XML report of [PIT](https://pitest.org).

## Maven

Add both plugins to `pom.xml`. The PIT plugin for JUnit 5 is a separate dependency.

```xml
<plugin>
  <groupId>org.jacoco</groupId>
  <artifactId>jacoco-maven-plugin</artifactId>
  <version>0.8.16</version>
  <executions>
    <execution><goals><goal>prepare-agent</goal></goals></execution>
    <execution>
      <id>report</id>
      <phase>test</phase>
      <goals><goal>report</goal></goals>
    </execution>
  </executions>
</plugin>
<plugin>
  <groupId>org.pitest</groupId>
  <artifactId>pitest-maven</artifactId>
  <version>1.31.1</version>
  <configuration>
    <outputFormats><param>XML</param><param>HTML</param></outputFormats>
    <timestampedReports>false</timestampedReports>
  </configuration>
  <dependencies>
    <dependency>
      <groupId>org.pitest</groupId>
      <artifactId>pitest-junit5-plugin</artifactId>
      <version>1.2.3</version>
    </dependency>
  </dependencies>
</plugin>
```

```sh
mvn test org.pitest:pitest-maven:mutationCoverage
mutov
```

| Report | Default place |
|---|---|
| Coverage | `target/site/jacoco/jacoco.xml` |
| Mutation | `target/pit-reports/mutations.xml` |

## Gradle

```groovy
plugins {
    id 'java'
    id 'jacoco'
    id 'info.solidsoft.pitest' version '1.19.0'
}

test { useJUnitPlatform() }

jacocoTestReport {
    dependsOn test
    reports { xml.required = true }
}

pitest {
    targetClasses = ['shop.*']   // your package
    junit5PluginVersion = '1.2.3'
    outputFormats = ['XML', 'HTML']
    timestampedReports = false
}
```

```sh
gradle jacocoTestReport pitest
mutov
```

| Report | Default place |
|---|---|
| Coverage | `build/reports/jacoco/test/jacocoTestReport.xml` |
| Mutation | `build/reports/pitest/mutations.xml` |

## Good to know

- PIT changes bytecode, not source. It reports a description such as "changed conditional boundary" but not the changed code, so mutov shows the description.
- JaCoCo and PIT name files by package, without `src/main/java`. mutov finds the real files below `--root`, so run it in the project folder.
- With `timestampedReports` on, PIT writes to a new folder on every run. mutov then uses the last one.
- Tested with JaCoCo 0.8.16 and PIT 1.31.

A complete sample is in [examples/java](../examples/java).
