# Add a `ByteSize` parameter type that parses human-readable sizes into integers

CLIs that take buffer sizes, upload limits or cache sizes often hand-write a parser for values like `10K` or `1.5MiB`. Add a built-in parameter type for this, following the same pattern as `IntRange` and `DateTime`. It belongs in `src/click/types.py` and must be exported from `src/click/__init__.py`. Add a short "Unreleased" entry at the top of `CHANGES.md` and mention the class in the docs.

## Requirements

Public API: `click.ByteSize(ParamType[int])` with `__init__(self, min: int | None = None, max: int | None = None)`.

- `name` is `"bytesize"`; `get_metavar` returns `SIZE` (so help shows `--size SIZE`).
- `to_info_dict()` includes the usual keys plus `min` and `max`.
- Grammar: `<number>[<unit>]`. The number is a non-negative integer or decimal. Whitespace around the number and between number and unit is allowed. The unit is case-insensitive and one of:
  - none or `B`: x1
  - `K`/`KB`: x1000; `M`/`MB`: x1000**2; `G`/`GB`: x1000**3; `T`/`TB`: x1000**4
  - `KiB`/`Ki`: x1024; `MiB`/`Mi`: x1024**2; `GiB`/`Gi`: x1024**3; `TiB`/`Ti`: x1024**4
- The result is `int(number * multiplier)`, truncated toward zero: `1.5K` -> 1500, `1.5KiB` -> 1536, `0` -> 0.
- An `int` passed directly (e.g. a default) is returned unchanged if it is >= 0. A negative int or any negative string fails.
- Unparseable input fails with `BadParameter` and the message `'{value}' is not a valid byte size.` (value shown with `repr`, e.g. `'abc' is not a valid byte size.`).
- If `min` is set and the result is below it, fail with `{value} is smaller than the minimum size of {min} bytes.`
- If `max` is set and the result is above it, fail with `{value} is larger than the maximum size of {max} bytes.`
  In both, `value` is the original input string. Failures exit with code 2 under a command.

## Example

```python
@click.command()
@click.option("--cache", type=click.ByteSize(min=1024, max=10 * 1024**3), default="64MiB")
def run(cache):
    click.echo(cache)   # --cache 1.5KiB -> 1536
```

Existing behaviour must remain unchanged.
