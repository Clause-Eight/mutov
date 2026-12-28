# In your editor

## VS Code

Save this as `.vscode/tasks.json`, or add the task to your file:

```json
{
  "version": "2.0.0",
  "tasks": [
    {
      "label": "mutov: show weak lines",
      "type": "shell",
      "command": "mutov --format text,sarif",
      "options": { "cwd": "${workspaceFolder}" },
      "presentation": { "reveal": "silent" },
      "problemMatcher": {
        "owner": "mutov",
        "source": "mutov",
        "severity": "warning",
        "fileLocation": ["relative", "${workspaceFolder}"],
        "pattern": {
          "regexp": "^(.+?):(\\d+): (Tests still pass .*)$",
          "file": 1,
          "line": 2,
          "message": 3
        }
      }
    }
  ]
}
```

Run **Tasks: Run Task > mutov: show weak lines**. Weak lines are underlined and listed in the **Problems** panel. Run it again after new test and mutation runs.

You can also open `mutov-report/mutov.sarif` with Microsoft's [SARIF Viewer](https://marketplace.visualstudio.com/items?itemName=MS-SarifVSCode.sarif-viewer) extension.

## JetBrains IDEs

For IntelliJ IDEA, PhpStorm, WebStorm, PyCharm and the others, on macOS and Linux. Go to **Settings > Tools > External Tools**, add a tool and set:

| Field | Value |
|---|---|
| Program | `sh` |
| Arguments | see below |
| Working directory | `$ProjectFileDir$` |
| Advanced Options, Output filters | `$FILE_PATH$:$LINE$:.*` |

Arguments:

```
-c "mutov --format text | sed 's,^,$ProjectFileDir$/,'"
```

Run it from **Tools > External Tools**. Each row is a link to a weak line. The `sed` part is there because the IDE makes links only from full paths.

If the IDE does not find `mutov`, write its full path. `which mutov` prints it.

## Vim and Neovim

```vim
:cexpr system('mutov --format text')
```

This fills the quickfix list.
