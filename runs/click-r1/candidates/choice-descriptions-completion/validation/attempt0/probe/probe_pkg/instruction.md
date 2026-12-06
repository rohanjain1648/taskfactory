# Let `click.Choice` carry per-value descriptions shown in shell completion

## Motivation

Shell completion for `click.Choice` options and arguments only offers the bare
values. Zsh, fish and PowerShell can display a short description next to each
candidate (`CompletionItem.help` is already rendered by their formatters), but
`Choice` has no way to supply one. Users want to document each choice so that
tab completion explains what the candidates mean.

## Requirements

The feature belongs in `click.types` (`click.Choice`).

1. New signature:
   `Choice(choices, case_sensitive: bool = True, descriptions: Mapping[Any, str] | None = None)`.
   `descriptions` defaults to `None` (no descriptions); existing calls keep working.
2. `descriptions` maps a choice to a description string. A key may be either the
   original choice object (e.g. an `Enum` member or an `int`) or the choice's
   normalized string (e.g. the enum member name `"RED"`, or the casefolded string
   for case-insensitive choices is not required: a key equal to the original
   choice object or to its normalized string both work).
3. New attribute `Choice.descriptions: dict[str, str]`, keyed by the normalized
   string of each choice (as produced by `normalize_choice` without a context). It is
   an empty dict when no descriptions were given.
4. A key that does not correspond to any choice raises `ValueError` at
   construction time with exactly the message
   `Description given for unknown choice {key!r}.` (e.g.
   `Description given for unknown choice 'nope'.`).
5. `Choice.shell_complete` returns `CompletionItem`s whose `help` is the
   description of that choice, or `None` for choices without one. Which choices
   match the incomplete value, their order, and their `value` (including
   case-folding for `case_sensitive=False`) are unchanged.
6. Because the zsh and fish formatters already print `CompletionItem.help`, output
   produced by `ShellComplete.complete()` for these shells must include the
   description (zsh: help line instead of `_`; fish: value, a tab, then the help).
7. `Choice.to_info_dict()` additionally contains `"descriptions"`: a plain `dict`
   of `str -> str` (empty dict when none were given).
8. Conversion, metavar, `repr` and error messages are unchanged.

Also add an "Unreleased" entry at the top of `CHANGES.md`.

## Example

```python
import click

@click.command()
@click.option(
    "--mode",
    type=click.Choice(
        ["fast", "slow", "auto"],
        descriptions={"fast": "Skip safety checks", "slow": "Verify everything"},
    ),
)
def cli(mode):
    ...
```

Completing `cli --mode ` in zsh or fish now shows `fast` and `slow` with their
descriptions, and `auto` without one.
