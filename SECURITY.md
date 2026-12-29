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
- **git**: git runs without a shell, and refs that start with `-` are refused. See the next section.

The command makes no network calls and sends no telemetry. The GitHub Action makes one kind of network call: to the GitHub API, to write the pull request comment. `comment: false` turns it off.

## Commands in the settings of a repository

A folder can arrive with its `.git` folder, for example in an archive. Its settings can name commands, and git would run them. mutov asks git about changes with `--diff-base`, and without it if a source file is newer than a report that holds no source.

What mutov does about commands from the repository and its submodules:

- **Off**: hooks, file system monitors, pagers, external diff and text conversion programs, SSH commands, credential helpers, and content filters that the repository's own settings define. Files with such a filter, for example from git-crypt, can then look changed as a whole.
- **Refused**: a repository or submodule whose settings have `lfs.extension.*`, because Git LFS would run that command. With `--diff-base` mutov stops with exit code 2. Without it, mutov leaves out the question to git.
- **No downloads**: git does not fetch missing objects. In a partial clone, mutov stops and says what to do.
- **Which git**: mutov takes git only from full paths in `PATH`, and never from the current folder or from `--root`.

What is not covered:

- **Your own content filters still run**, those in your global or system git settings. Without the one of Git LFS, all its files would look changed in a new clone. We know of no other command that Git LFS takes from a repository here. The setting `lfs.storage` of a repository can make Git LFS write copies of changed files to another folder, under names that are their checksums. But another filter of yours could read the settings of the repository and run something. If you use such a filter, do not run mutov on a folder that you do not trust.
- **Windows is not tested.** The search for git is written for it, but we have only tested it on macOS and Linux.
- The mutation tool and the tests run code of the project themselves. mutov cannot protect you from that.

## What you need to protect

**The HTML report contains your source code, and other formats can contain parts of lines.** Share them only with people who may see the repository. Take care with public CI artifacts and GitHub Pages. `--no-source` leaves the code out.
