# Support aliases for subcommands in groups

## Motivation

Users often want short or alternative names for subcommands (`cli rm` for
`cli remove`). Today this requires subclassing `Group` and overriding
`get_command`. Click should support it directly: a command declares `aliases`,
and its group resolves them, shows them in help, and rejects collisions.

The feature belongs in `click.core` (`Command`, `Group`).

## Requirements

- `Command.__init__` gains a keyword `aliases: Sequence[str] = ()`. It is stored
  as a tuple on the attribute `Command.aliases` (default `()`).
- `@group.command(aliases=[...])` (and `click.command(aliases=...)`) pass it through.
- `Group.add_command` registers the command's aliases.
  `Group.get_command(ctx, name)` returns the command for its canonical name
  or for any of its aliases (`None` if unknown).
  `Group.list_commands(ctx)` still returns canonical names only.
- Registering a command whose alias equals an existing command name or an
  existing alias in the same group raises `ValueError` with exactly:
  `Alias '{alias}' of command '{cmd}' conflicts with existing command '{other}'.`
  where `{cmd}` is the name the new command is being registered under and
  `{other}` is the canonical name of the existing command that owns the name
  or alias.
- When a command is invoked by alias (normal or `chain=True` groups),
  `ctx.invoked_subcommand` (non-chain) and the sub-context's `info_name` are the
  alias exactly as typed (so usage lines such as `Usage: cli rm [OPTIONS] ...`
  show what the user typed), while `ctx.command.name` is the canonical name.
- Help: the commands listing shows `remove (rm, del)` in the name column
  (canonical name, then aliases in declaration order, comma-separated in
  parentheses). Hidden commands and their aliases are not listed.
- "No such command" errors consider aliases when computing "Did you mean"
  suggestions (a typo of an alias can suggest that alias).
- Shell completion of subcommand names offers canonical names only; aliases
  still resolve when used.
- `Command.to_info_dict()` includes `"aliases"` as a list when the command has
  aliases. For a command without aliases the key is omitted, so existing info
  dicts stay exactly as they are today.
- Behaviour without aliases is unchanged.

## Example

```python
@click.group()
def cli():
    pass

@cli.command(aliases=["rm", "del"])
def remove():
    click.echo("removed")
```

`cli rm` and `cli remove` both print `removed`; `cli --help` lists
`remove (rm, del)`.
