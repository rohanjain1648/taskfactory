# Add assertion helpers to `click.testing.Result`

When a CLI test fails on the exit code, the author usually has to add prints to find out why. `click.testing.Result` should offer assertion helpers whose error message already contains the captured output and traceback. This feature belongs in `click.testing` (`src/click/testing.py`).

## Requirements

Add three public methods to `click.testing.Result`:

- `assert_exit_code(self, expected: int = 0) -> Result`
- `assert_success(self) -> Result`
- `reraise(self) -> Result`

### `assert_exit_code(expected=0)`
- If `self.exit_code == expected`, return `self` (so calls can be chained).
- Otherwise raise `AssertionError`. The message begins with exactly `Expected exit code {expected}, got {actual}.`
- After that, a line `Output:` followed by the text of `self.output`, each line indented by two spaces. If `self.output` is empty, use the single line `Output: <empty>` instead.
- If `self.exception` is set and is not a `SystemExit`, the message additionally ends with a line `Exception:` followed by the formatted traceback of the exception, produced with `traceback.format_exception` from `self.exc_info` (it contains `Traceback (most recent call last)` and ends with e.g. `ValueError: boom`).
- A `SystemExit` (e.g. from `ctx.exit(3)`) produces no `Exception:` section.

### `assert_success()`
Alias for `assert_exit_code(0)`.

### `reraise()`
- If `self.exception` is set and is not a `SystemExit`, re-raise that same exception object with its original traceback (from `exc_info`).
- Otherwise return `self`.

### General
- Neither method modifies any attribute of the result.
- Existing behaviour is unchanged. Add a short entry to `CHANGES.md` under a new "Unreleased" section and mention the helpers in `docs/testing.md`.

## Example

```python
runner = CliRunner()
result = runner.invoke(cli, ["--flag"]).assert_success()

runner.invoke(cli, ["bad"]).assert_exit_code(2)
# AssertionError: Expected exit code 2, got 1.
# Output:
#   Error: something
# Exception:
# Traceback (most recent call last):
#   ...
# ValueError: boom

runner.invoke(cli, []).reraise()  # raises the original ValueError if the command crashed
```
