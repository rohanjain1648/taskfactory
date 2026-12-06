import pytest

import click
from click.testing import CliRunner


def run(type_, value):
    @click.command()
    @click.option("--size", type=type_)
    def c(size):
        click.echo(repr(size))

    return CliRunner().invoke(c, ["--size", value])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("0", 0),
        ("512", 512),
        ("512B", 512),
        ("10K", 10_000),
        ("10KB", 10_000),
        ("2M", 2_000_000),
        ("2GB", 2 * 1000**3),
        ("1T", 1000**4),
        ("1KiB", 1024),
        ("1Ki", 1024),
        ("1.5MiB", 1536 * 1024),
        ("3Gi", 3 * 1024**3),
        ("1TiB", 1024**4),
        ("1.5K", 1500),
        ("1.5KiB", 1536),
        ("0.9", 0),
        ("1kib", 1024),
        ("1KIB", 1024),
        ("1gb", 1000**3),
        ("  10 K ", 10_000),
        ("10   KiB", 10 * 1024),
    ],
)
def test_conversion(text, expected):
    assert click.ByteSize().convert(text, None, None) == expected


@pytest.mark.parametrize("text", ["abc", "10X", "K", "1.2.3", "10 KB B"])
def test_invalid(text):
    result = run(click.ByteSize(), text)
    assert result.exit_code == 2
    assert f"'{text}' is not a valid byte size." in result.output


@pytest.mark.parametrize("text", ["-1", "-5K", "-0.5MiB"])
def test_negative_string(text):
    result = run(click.ByteSize(), text)
    assert result.exit_code == 2
    assert "is not a valid byte size." in result.output


def test_int_passthrough_and_negative_int():
    t = click.ByteSize()
    assert t.convert(4096, None, None) == 4096
    assert t.convert(0, None, None) == 0
    with pytest.raises(click.BadParameter):
        t.convert(-1, None, None)


def test_default_int():
    @click.command()
    @click.option("--size", type=click.ByteSize(), default=2048)
    def c(size):
        click.echo(repr(size))

    result = CliRunner().invoke(c, [])
    assert result.exit_code == 0
    assert result.output.strip() == "2048"


def test_min_error():
    assert run(click.ByteSize(min=1000), "1K").exit_code == 0
    result = run(click.ByteSize(min=1000), "500")
    assert result.exit_code == 2
    assert "500 is smaller than the minimum size of 1000 bytes." in result.output


def test_max_error():
    assert run(click.ByteSize(max=1024), "1KiB").exit_code == 0
    result = run(click.ByteSize(max=1024), "2K")
    assert result.exit_code == 2
    assert "2K is larger than the maximum size of 1024 bytes." in result.output


def test_end_to_end_value():
    result = run(click.ByteSize(), "1.5MiB")
    assert result.exit_code == 0
    assert result.output.strip() == str(1536 * 1024)


def test_metavar_in_help():
    @click.command()
    @click.option("--size", type=click.ByteSize())
    def c(size):
        pass

    result = CliRunner().invoke(c, ["--help"])
    assert "--size SIZE" in result.output


def test_name_and_info_dict():
    t = click.ByteSize(min=1, max=10)
    assert t.name == "bytesize"
    info = t.to_info_dict()
    assert info["min"] == 1
    assert info["max"] == 10
    assert click.ByteSize().to_info_dict()["min"] is None
