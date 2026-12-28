# IntelliJ IDEA, PyCharm, PhpStorm, WebStorm

Set up an [external tool](https://www.jetbrains.com/help/idea/settings-tools-external-tools.html) once, in
Settings | Tools | External Tools | Add:

| Field | macOS and Linux |
|---|---|
| Name | `mutov` |
| Program | `sh` |
| Arguments | see below |
| Working directory | `$ProjectFileDir$` |
| Advanced Options, Output filters | `$FILE_PATH$:$LINE$:.*` |

Arguments:

```
-c "mutov --format text | sed 's,^,$ProjectFileDir$/,'"
```

Run it from Tools | External Tools | mutov. Each row in the output is a link to a weak line. The `sed`
part is there because the IDE makes links only from absolute paths.

The Qodana plugin can open SARIF files with
[Tools | Qodana | Open Local Report](https://www.jetbrains.com/help/qodana/qodana-ide-plugin.html). Its
documentation speaks only of reports made by Qodana, so this is not a supported way to use
`mutov.sarif`.
