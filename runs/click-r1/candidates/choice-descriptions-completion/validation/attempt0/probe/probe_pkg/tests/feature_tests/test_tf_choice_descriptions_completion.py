import enum

import pytest

import click
import click.testing
from click.shell_completion import FishComplete
from click.shell_completion import ZshComplete


def _cli(choice):
    @click.command()
    @click.option("--mode", type=choice)
    def cli(mode):
        pass

    return cli


def _items(choice, incomplete=""):
    cli = _cli(choice)
    ctx = click.Context(cli)
    param = cli.params[0]
    return choice.shell_complete(ctx, param, incomplete)


def test_items_carry_help():
    choice = click.Choice(
        ["fast", "slow", "plain"], descriptions={"fast": "Quick", "slow": "Careful"}
    )
    assert [(i.value, i.help) for i in _items(choice)] == [
        ("fast", "Quick"),
        ("slow", "Careful"),
        ("plain", None),
    ]


def test_prefix_matching_unchanged():
    choice = click.Choice(["fast", "slow"], descriptions={"fast": "Quick"})
    items = _items(choice, "f")
    assert [(i.value, i.help) for i in items] == [("fast", "Quick")]


def test_descriptions_attribute_and_default():
    assert click.Choice(["a"]).descriptions == {}
    assert click.Choice(["a", "b"], descriptions={"b": "Bee"}).descriptions == {
        "b": "Bee"
    }


def test_enum_choices():
    class Color(enum.Enum):
        RED = 1
        BLUE = 2

    choice = click.Choice(Color, descriptions={Color.RED: "Warm", "BLUE": "Cold"})
    assert [(i.value, i.help) for i in _items(choice)] == [
        ("RED", "Warm"),
        ("BLUE", "Cold"),
    ]
    assert choice.descriptions == {"RED": "Warm", "BLUE": "Cold"}


def test_non_str_choice_key():
    choice = click.Choice([1, 2], descriptions={1: "one"})
    assert [(i.value, i.help) for i in _items(choice)] == [("1", "one"), ("2", None)]


def test_case_insensitive():
    choice = click.Choice(
        ["Red", "Green"], case_sensitive=False, descriptions={"Red": "Warm"}
    )
    items = _items(choice, "R")
    assert [(i.value, i.help) for i in items] == [("red", "Warm")]
    assert [i.value for i in _items(choice, "g")] == ["green"]


@pytest.mark.parametrize("key", ["nope", 3, None])
def test_unknown_key_raises(key):
    with pytest.raises(ValueError) as exc_info:
        click.Choice(["a", "b"], descriptions={"a": "ok", key: "bad"})
    assert str(exc_info.value) == f"Description given for unknown choice {key!r}."


def test_zsh_output(monkeypatch):
    cli = _cli(click.Choice(["fast", "slow"], descriptions={"fast": "Quick"}))
    monkeypatch.setenv("COMP_WORDS", "cli --mode ")
    monkeypatch.setenv("COMP_CWORD", "2")
    out = ZshComplete(cli, {}, "cli", "_CLI_COMPLETE").complete()
    assert out == "plain\nfast\nQuick\nplain\nslow\n_"


def test_fish_output(monkeypatch):
    cli = _cli(click.Choice(["fast", "slow"], descriptions={"fast": "Quick"}))
    monkeypatch.setenv("COMP_WORDS", "cli --mode")
    monkeypatch.setenv("COMP_CWORD", "")
    out = FishComplete(cli, {}, "cli", "_CLI_COMPLETE").complete()
    assert out.split("\n") == ["plain,fast\tQuick", "plain,slow"]


def test_info_dict():
    info = click.Choice(["a", "b"], descriptions={"a": "Ay"}).to_info_dict()
    assert info["descriptions"] == {"a": "Ay"}
    assert info["choices"] == ("a", "b")
    assert click.Choice(["a"]).to_info_dict()["descriptions"] == {}


def test_conversion_and_messages_unchanged():
    plain = click.Choice(["a", "b"])
    described = click.Choice(["a", "b"], descriptions={"a": "Ay"})
    cli = _cli(described)
    runner = click.testing.CliRunner()
    assert runner.invoke(cli, ["--mode", "a"]).exit_code == 0
    bad = runner.invoke(cli, ["--mode", "z"])
    assert bad.exit_code == 2
    assert "'z' is not one of 'a', 'b'." in bad.output
    assert repr(plain) == repr(described)
    assert described.convert("b", None, None) == "b"
