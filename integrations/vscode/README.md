# VS Code

Copy [tasks.json](tasks.json) to `.vscode/tasks.json`, or add its task to yours. Then run "Tasks: Run Task"
and "mutov: show weak lines". The weak lines are underlined in the editor and listed in the Problems
panel. No extension is needed. Run the task again after new test and mutation runs.

Prefer an extension? Open `mutov-report/mutov.sarif` with Microsoft's
[SARIF Viewer](https://marketplace.visualstudio.com/items?itemName=MS-SarifVSCode.sarif-viewer). It shows
SARIF 2.1.0 results in the source and in the Problems list.

Rows of `mutov --format text` start with `path:line`, so they are also links in the terminal.
