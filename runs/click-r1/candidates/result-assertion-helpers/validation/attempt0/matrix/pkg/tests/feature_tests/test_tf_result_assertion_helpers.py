import traceback

import pytest

import click
from click.testing import CliRunner


@click.command()
@click.argument("mode", default="ok")
@click.pass_context
def cli(ctx, mode):
    if mode == "ok":
        click.echo("hello")
    elif mode == "exit3":
        click.echo("line1\nline2")
        ctx.exit(3)
    elif mode == "silent3":
        ctx.exit(3)
    elif mode == "boom":
        click.echo("before")
        raise ValueError("boom")


def run(mode="ok"):
    return CliRunner().invoke(cli, [mode])


def test_success_returns_self():
    r = run()
    assert r.assert_exit_code() is r
    assert r.assert_success() is r
    assert r.assert_exit_code(0).assert_success() is r


def test_expected_nonzero_matches():
    r = run("exit3")
    assert r.assert_exit_code(3) is r


def test_mismatch_message_prefix_and_indented_output():
    r = run("exit3")
    with pytest.raises(AssertionError) as ei:
        r.assert_exit_code()
    msg = str(ei.value)
    assert msg.startswith("Expected exit code 0, got 3.")
    assert "Output:\n  line1\n  line2" in msg
    assert "Exception:" not in msg


def test_assert_success_failure_message():
    with pytest.raises(AssertionError) as ei:
        run("exit3").assert_success()
    assert str(ei.value).startswith("Expected exit code 0, got 3.")


def test_empty_output():
    with pytest.raises(AssertionError) as ei:
        run("silent3").assert_exit_code(0)
    msg = str(ei.value)
    assert "Output: <empty>" in msg
    assert "Output:\n" not in msg


def test_exception_traceback_included():
    r = run("boom")
    with pytest.raises(AssertionError) as ei:
        r.assert_exit_code(0)
    msg = str(ei.value)
    assert msg.startswith("Expected exit code 0, got 1.")
    assert "  before" in msg
    assert "Exception:" in msg
    assert "Traceback (most recent call last)" in msg
    assert msg.rstrip().endswith("ValueError: boom")


def test_system_exit_has_no_exception_section():
    r = run("exit3")
    assert isinstance(r.exception, SystemExit)
    with pytest.raises(AssertionError) as ei:
        r.assert_exit_code(1)
    assert "Exception:" not in str(ei.value)


def test_reraise_original_exception_and_traceback():
    r = run("boom")
    with pytest.raises(ValueError, match="boom") as ei:
        r.reraise()
    assert ei.value is r.exception
    frames = [f.name for f in traceback.extract_tb(ei.value.__traceback__)]
    assert "cli" in frames


def test_reraise_returns_self_without_exception():
    r = run()
    assert r.reraise() is r


def test_reraise_ignores_system_exit():
    r = run("exit3")
    assert r.reraise() is r


def test_methods_do_not_change_attributes():
    r = run("boom")
    before = dict(vars(r))
    with pytest.raises(AssertionError):
        r.assert_exit_code(5)
    with pytest.raises(ValueError):
        r.reraise()
    assert vars(r) == before
