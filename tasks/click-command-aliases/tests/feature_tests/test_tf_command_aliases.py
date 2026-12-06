import click
import pytest
from click.shell_completion import ShellComplete
from click.testing import CliRunner


def make_cli():
    @click.group()
    @click.pass_context
    def cli(ctx):
        click.echo(f"invoked={ctx.invoked_subcommand}")

    @cli.command(aliases=["rm", "del"])
    @click.pass_context
    def remove(ctx):
        click.echo(f"ran {ctx.command.name} info={ctx.info_name}")

    @cli.command(aliases=("ls",))
    def list_things():
        """List things."""
        click.echo("listing")

    @cli.command(aliases=["sec"], hidden=True)
    def secret():
        click.echo("secret")

    return cli


def test_aliases_stored_as_tuple():
    assert click.Command("x").aliases == ()
    assert click.Command("x", aliases=["a", "b"]).aliases == ("a", "b")


@pytest.mark.parametrize("name", ["remove", "rm", "del"])
def test_invoke_by_canonical_and_alias(name):
    result = CliRunner().invoke(make_cli(), [name])
    assert result.exit_code == 0
    assert f"invoked={name}" in result.output
    assert f"ran remove info={name}" in result.output


def test_get_command_and_list_commands():
    cli = make_cli()
    ctx = click.Context(cli)
    assert cli.get_command(ctx, "rm") is cli.get_command(ctx, "remove")
    assert cli.get_command(ctx, "rm").name == "remove"
    assert cli.get_command(ctx, "nope") is None
    assert cli.list_commands(ctx) == ["list-things", "remove", "secret"]


def test_help_lists_aliases_and_hides_hidden():
    result = CliRunner().invoke(make_cli(), ["--help"])
    assert result.exit_code == 0
    assert "remove (rm, del)" in result.output
    assert "list-things (ls)" in result.output
    assert "secret" not in result.output
    assert "sec" not in result.output


def test_alias_collision_with_command_name():
    cli = make_cli()
    with pytest.raises(ValueError) as exc:
        cli.add_command(click.Command("other", aliases=["remove"]))
    assert str(exc.value) == (
        "Alias 'remove' of command 'other' conflicts with existing command 'remove'."
    )


def test_alias_collision_with_existing_alias():
    cli = make_cli()
    with pytest.raises(ValueError) as exc:
        cli.add_command(click.Command("other", aliases=["rm"]))
    assert str(exc.value) == (
        "Alias 'rm' of command 'other' conflicts with existing command 'remove'."
    )


def test_collision_via_decorator():
    cli = make_cli()
    with pytest.raises(ValueError, match="Alias 'ls' of command 'again'"):

        @cli.command("again", aliases=["ls"])
        def again():
            pass


def test_suggestion_for_alias_typo():
    result = CliRunner().invoke(make_cli(), ["dle"])
    assert result.exit_code == 2
    assert "No such command 'dle'." in result.output
    assert "'del'" in result.output


def test_completion_offers_canonical_names_only():
    cli = make_cli()
    comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    names = [item.value for item in comp.get_completions([], "")]
    assert "remove" in names
    assert "rm" not in names
    assert "del" not in names
    assert "ls" not in names
    assert [i.value for i in comp.get_completions([], "r")] == ["remove"]
    # aliases still resolve when completing nested args
    assert comp.get_completions(["rm"], "") == []


def test_chain_mode_with_aliases():
    @click.group(chain=True)
    def cli():
        pass

    @cli.command(aliases=["a"])
    def alpha():
        click.echo("alpha")

    @cli.command(aliases=["b"])
    def beta():
        click.echo("beta")

    result = CliRunner().invoke(cli, ["a", "beta", "b"])
    assert result.exit_code == 0
    assert result.output.split() == ["alpha", "beta", "beta"]


def test_usage_shows_alias_as_typed():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["rm"])
    @click.argument("target")
    def remove(target):
        pass

    result = CliRunner().invoke(cli, ["rm"])
    assert result.exit_code == 2
    assert "Usage: cli rm [OPTIONS] TARGET" in result.output


def test_info_dict_includes_aliases():
    cli = make_cli()
    ctx = click.Context(cli, info_name="cli")
    info = cli.to_info_dict(ctx)
    assert "aliases" not in info
    assert info["commands"]["remove"]["aliases"] == ["rm", "del"]
    assert info["commands"]["list-things"]["aliases"] == ["ls"]
    assert "rm" not in info["commands"]
