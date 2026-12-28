# Security

## Report a problem

Please do not open a public issue. Use GitHub's private form: [report a vulnerability](https://github.com/Clause-Eight/mutov/security/advisories/new).

Say which version you use, what happens, and how to repeat it. A small report file that shows the problem helps most. Remove private code from it first.

Fixes go into the latest version 1 release.

## What mutov protects against

In CI, a report can come from a stranger's pull request. mutov treats every report as untrusted:

- **XML**: entity declarations are refused and external DTDs are never loaded.
- **HTML**: every value from a report is escaped, and the page loads no external script, font or style.
- **Files**: a path in a report cannot make mutov read outside `--root`, even through a symbolic link. Hidden files, such as `.env`, are not read.
- **Terminal and CI logs**: control characters are replaced.
- **git**: `--diff-base` runs git without a shell, and refs that start with `-` are refused.

The command makes no network calls and sends no telemetry. The GitHub Action makes one kind of network call: to the GitHub API, to write the pull request comment. `comment: false` turns it off.

## What you need to protect

**The HTML report contains your source code, and other formats can contain parts of lines.** Share them only with people who may see the repository. Take care with public CI artifacts and GitHub Pages. `--no-source` leaves the code out.
