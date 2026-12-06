# Add `conflicts_with` to `click.Option` to declare mutually exclusive parameters

## Motivation

Today, making `--json` and `--yaml` mutually exclusive requires a custom callback.
Options should be able to declare, declaratively, which other parameters they cannot be
combined with. The feature belongs in `src/click/core.py` (`Option` and
`Command.parse_args`).

## Requirements

- `Option.__init__` accepts a new keyword `conflicts_with: str | Sequence[str] = ()`,
  also usable as `@click.option(..., conflicts_with=...)`.
- The values are parameter *names* (Python identifiers such as `"yaml"`, i.e.
  `Parameter.name`, not option strings). A single string is treated as a one-element
  tuple. The attribute `Option.conflicts_with` is a `tuple[str, ...]`, default `()`.
- After all parameters are processed (in `Command.parse_args`, so also via
  `make_context`), for each option with conflicts: if its `ParameterSource` is
  `COMMANDLINE`, `ENVIRONMENT` or `PROMPT`, and any listed parameter also has one of
  those three sources, raise a `UsageError` (exit code 2 via the normal CLI path).
- `DEFAULT` and `DEFAULT_MAP` sources never trigger a conflict, for either side.
- Error message, exactly: `Option '{a}' cannot be used together with '{b}'.`
  `a` and `b` are the first long option (e.g. `--json`) of each parameter, or, if it
  has none, its first option string; for an argument, its metavar. `a` is the option
  that declares the conflict.
- Naming a parameter that does not exist on the command raises `TypeError` when the
  context is created (e.g. `cmd.make_context(...)`); the message contains the unknown
  name.
- The rule is symmetric in effect: declaring it on either option is enough. If both
  declare it, only one error is raised.
- With `resilient_parsing=True` (shell completion) no conflict error is raised.
- `Option.to_info_dict()` includes a `conflicts_with` key holding a list of the names
  when the option declares any conflicts. When it declares none, the key is omitted so
  the info dict of existing options is unchanged (an existing test compares it exactly).
- Backwards compatible: nothing changes for options that do not use the argument.
- Add a `CHANGES.md` entry under a new "Unreleased" section and document the parameter
  in the `Option` docstring.

## Example

```python
@click.command()
@click.option("--json", "json_", is_flag=True, conflicts_with="yaml_")
@click.option("--yaml", "yaml_", is_flag=True)
def export(json_, yaml_): ...
```

`export --json --yaml` fails with exit code 2 and
`Option '--json' cannot be used together with '--yaml'.`; `export --json` succeeds.
