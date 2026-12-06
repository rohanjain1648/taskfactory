import click
import pytest
from click.testing import CliRunner

MSG = "Option '--json' cannot be used together with '--yaml'."


def make_cmd(json_kw=None, yaml_kw=None, **ctx_settings):
    @click.command(context_settings=ctx_settings)
    @click.option("--json", "json_", is_flag=True, **(json_kw or {}))
    @click.option("--yaml", "yaml_", is_flag=True, **(yaml_kw or {}))
    def cli(json_, yaml_):
        click.echo(f"{json_} {yaml_}")

    return cli


def test_both_given_errors():
    cli = make_cmd(json_kw={"conflicts_with": ["yaml_"]})
    result = CliRunner().invoke(cli, ["--json", "--yaml"])
    assert result.exit_code == 2
    assert MSG in result.output


@pytest.mark.parametrize("args", [[], ["--json"], ["--yaml"]])
def test_one_or_none_given_ok(args):
    cli = make_cmd(json_kw={"conflicts_with": ["yaml_"]})
    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 0


def test_single_string_accepted_and_attribute():
    opt = click.Option(["--json"], conflicts_with="yaml")
    assert opt.conflicts_with == ("yaml",)
    assert click.Option(["--x"]).conflicts_with == ()
    assert click.Option(["--x"], conflicts_with=["a", "b"]).conflicts_with == (
        "a",
        "b",
    )


def test_symmetric_declared_on_other_side():
    cli = make_cmd(yaml_kw={"conflicts_with": "json_"})
    result = CliRunner().invoke(cli, ["--json", "--yaml"])
    assert result.exit_code == 2
    assert "Option '--yaml' cannot be used together with '--json'." in result.output


def test_both_declare_single_error():
    cli = make_cmd(
        json_kw={"conflicts_with": "yaml_"}, yaml_kw={"conflicts_with": "json_"}
    )
    result = CliRunner().invoke(cli, ["--json", "--yaml"])
    assert result.exit_code == 2
    assert result.output.count("cannot be used together") == 1
    assert MSG in result.output


def test_envvar_and_cli_conflict():
    cli = make_cmd(yaml_kw={"envvar": "TF_YAML"}, json_kw={"conflicts_with": "yaml_"})
    result = CliRunner().invoke(cli, ["--json"], env={"TF_YAML": "1"})
    assert result.exit_code == 2
    assert MSG in result.output


def test_defaults_do_not_conflict():
    @click.command()
    @click.option("--json", "json_", default="a", conflicts_with="yaml_")
    @click.option("--yaml", "yaml_", default="b")
    def cli(json_, yaml_):
        click.echo(f"{json_}{yaml_}")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.output.strip() == "ab"


def test_default_map_does_not_conflict():
    cli = make_cmd(
        json_kw={"conflicts_with": "yaml_"},
        default_map={"json_": True, "yaml_": True},
    )
    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    # a default_map value plus a real command line value is also fine
    result = CliRunner().invoke(cli, ["--json"])
    assert result.exit_code == 0


def test_default_map_plus_cli_other_side_ok():
    cli = make_cmd(
        json_kw={"conflicts_with": "yaml_"}, default_map={"json_": True}
    )
    result = CliRunner().invoke(cli, ["--yaml"])
    assert result.exit_code == 0


def test_unknown_name_raises_type_error():
    cli = make_cmd(json_kw={"conflicts_with": ["nope"]})
    with pytest.raises(TypeError, match="nope"):
        cli.make_context("cli", [])


def test_resilient_parsing_no_error():
    cli = make_cmd(json_kw={"conflicts_with": "yaml_"})
    ctx = cli.make_context("cli", ["--json", "--yaml"], resilient_parsing=True)
    assert ctx.params["json_"] is True


def test_prompt_counts_as_supplied():
    @click.command()
    @click.option("--json", "json_", is_flag=True, conflicts_with="name")
    @click.option("--name", prompt=True)
    def cli(json_, name):
        pass

    result = CliRunner().invoke(cli, ["--json"], input="bob\n")
    assert result.exit_code == 2
    assert "Option '--json' cannot be used together with '--name'." in result.output


def test_info_dict():
    opt = click.Option(["--json"], conflicts_with="yaml")
    assert opt.to_info_dict()["conflicts_with"] == ["yaml"]
    opt = click.Option(["--json"], conflicts_with=["a", "b"])
    assert opt.to_info_dict()["conflicts_with"] == ["a", "b"]
