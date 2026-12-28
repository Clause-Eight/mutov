# Contributing

You may use AI tools. You are responsible for what you send: read it, run it, and test it with a real report.

Bug reports with a small sample report are the most useful help. For a new feature, please open an issue before you write code.

## Set up

You need [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/Clause-Eight/mutov
cd mutov
uv run pytest
uv run --with mypy mypy --strict src
```

Run your copy on a project: `uv run --project /path/to/mutov mutov`, in that project's folder.

## Rules

- **No dependencies.** The command uses only Python's standard library, version 3.11 or newer.
- **No single score.** [Why](docs/how-it-works.md#why-there-is-no-single-score).
- **No guessing.** If mutov cannot be sure which file or line is meant, it says so.
- **Reports are untrusted.** Read XML with `mutov/parsers/xml.py` and files with `read_inside`. Escape everything that goes into HTML or Markdown.
- **The same input gives the same output.** No timestamps, sorted lists.
- Every change in behaviour has a test. If an option or message changes, change the docs too.

## How the code is laid out

| Place | What it does |
|---|---|
| `parsers/` | One file per format. Turns a report into the types in `model.py` |
| `formats.py` | Recognises a format from its content |
| `places.py` | The usual places of reports |
| `paths.py`, `locate.py` | Match file paths |
| `merge.py` | Line states and counts. No files, no output |
| `findings.py` | The list of surviving changes, in order |
| `gate.py`, `diff.py` | Thresholds, changed lines |
| `render/` | One file per output format |

## Add a parser

1. **Get a real report.** Run the real tool on a small open source project or on your own sample. Do not write the sample by hand: made-up reports hide the real problems, mostly in paths. Trim it, put it in `tests/fixtures`, and note the tool, its version, the project and its licence.
2. **Write `src/mutov/parsers/<name>.py`** with one function.

   ```python
   def parse(data: bytes) -> CoverageReport: ...   # coverage
   def parse(data: bytes) -> MutationReport: ...   # mutation
   ```

   `lcov.py` is the shortest coverage example, and `pit.py` the shortest one for mutation. A few rules:
   - Keep paths as the report has them. Matching comes later.
   - Lines start at 1.
   - Raise `InputError` with a sentence that helps the user.
   - Map every status of the tool to a `Status`. If a status is unclear, find out what the tool does with it in its own score.
3. **Register it** in `formats.py`: in `COVERAGE` or `MUTATION`, and in `detect`.
4. **Add its default file** to `places.py`.
5. **Test it**: the numbers must agree with the ones the tool prints, or the test says why not. Add a cut-off file and a file with wrong values.
6. **Document it**: the README table, `docs/configuration.md` and a language page.

## Pull requests

Keep them small, one topic each. Write in the description what you ran. Contributions are under the [Apache-2.0 licence](LICENSE) of the project.
