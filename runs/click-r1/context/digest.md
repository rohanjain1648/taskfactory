# Repository pallets/click @ 8.5.1 (cf19179e8e2fd54c601378cec9e0d21bb12b6fb1)


## src/click/__init__.py (144 lines)

## src/click/_compat.py (590 lines)
  def is_ascii_encoding(encoding)
  def get_best_encoding(stream)
  def get_binary_stdin()
  def get_binary_stdout()
  def get_binary_stderr()
  def get_text_stdin(encoding, errors)
  def get_text_stdout(encoding, errors)
  def get_text_stderr(encoding, errors)
  def open_stream(filename, mode, encoding, errors, atomic)
  def strip_ansi(value)
  def should_strip_ansi(stream, color)
  def term_len(x)
  def isatty(stream)

## src/click/_termui_impl.py (970 lines)
  class ProgressBar(t.Generic[V]): __init__, render_finish, pct, time_per_iteration, eta, format_eta, format_pos, format_pct, format_bar, format_progress_line, render_progress, make_step, update, finish, generator
  def get_pager_file(color)
  class Editor(): __init__, get_editor, edit_files, edit, edit, edit
  def open_url(url, wait, locate)

## src/click/_textwrap.py (188 lines)
  class TextWrapper(textwrap.TextWrapper): extra_indent, indent_only

## src/click/_utils.py (45 lines)
  class Sentinel(enum.Enum): 

## src/click/_winconsole.py (292 lines)
  class ConsoleStream(): __init__, name, write, writelines, isatty

## src/click/core.py (3825 lines)
  def batch(iterable, batch_size)
  def augment_usage_errors(ctx, param)
  def iter_params_for_processing(invocation_order, declaration_order)
  class ParameterSource(enum.IntEnum): 
  class Context(): __init__, protected_args, to_info_dict, scope, meta, make_formatter, with_resource, call_on_close, close, command_path, find_root, find_object, ensure_object, lookup_default, lookup_default, lookup_default, fail, abort, exit, get_usage, get_help, invoke, invoke, invoke, forward
  class Command(): __init__, to_info_dict, get_usage, get_params, format_usage, collect_usage_pieces, get_help_option_names, get_help_option, make_parser, get_help, get_short_help_str, format_help, format_help_text, format_options, format_arguments, format_epilog, make_context, parse_args, invoke, shell_complete, main, main, main
  class Group(Command): __init__, to_info_dict, add_command, command, command, command, group, group, group, result_callback, get_command, list_commands, collect_usage_pieces, format_options, format_commands, parse_args, invoke, resolve_command, shell_complete
  class CommandCollection(Group): __init__, add_source, get_command, list_commands
  class Parameter(ABC): __init__, to_info_dict, human_readable_name, make_metavar, get_default, get_default, get_default, add_to_parser, consume_value, type_cast_value, value_is_missing, process_value, resolve_envvar_value, value_from_envvar, handle_parse_result, get_help_record, get_usage_pieces, get_error_hint, shell_complete
  class Option(Parameter): __init__, is_bool_flag, flag_activation_value, to_info_dict, get_default, get_error_hint, add_to_parser, get_help_spec, get_help_record, get_help_extra, prompt_for_value, resolve_envvar_value, value_from_envvar, consume_value, process_value
  class Argument(Parameter): __init__, human_readable_name, make_metavar, get_usage_pieces, get_help_record, get_error_hint, add_to_parser

## src/click/decorators.py (625 lines)
  def pass_context(f)
  def pass_obj(f)
  def make_pass_decorator(object_type, ensure)
  def pass_meta_key(key)
  def command(name)
  def command(name, cls)
  def command(name)
  def command(name, cls)
  def command(name, cls)
  def group(name)
  def group(name, cls)
  def group(name)
  def group(name, cls)
  def group(name, cls)
  def argument()
  def option()
  def confirmation_option()
  def password_option()
  def version_option(version)
  def custom_version_option(callback)
  def help_option()

## src/click/exceptions.py (378 lines)
  class ClickException(Exception): __init__, format_message, show
  class UsageError(ClickException): __init__, show
  class BadParameter(UsageError): __init__, format_message
  class MissingParameter(BadParameter): __init__, format_message
  class NoSuchOption(UsageError): __init__, format_message
  class NoSuchCommand(UsageError): __init__, format_message
  class BadOptionUsage(UsageError): __init__
  class BadArgumentUsage(UsageError): 
  class NoArgsIsHelpError(UsageError): __init__, show
  class FileError(ClickException): __init__, format_message
  class Abort(RuntimeError): 
  class Exit(RuntimeError): __init__

## src/click/formatting.py (320 lines)
  def measure_table(rows)
  def iter_rows(rows, col_count)
  def wrap_text(text, width, initial_indent, subsequent_indent, preserve_paragraphs)
  class HelpFormatter(): __init__, write, indent, dedent, write_usage, write_heading, write_paragraph, write_text, write_dl, section, indentation, getvalue
  def join_options(options)

## src/click/globals.py (67 lines)
  def get_current_context(silent)
  def get_current_context(silent)
  def get_current_context(silent)
  def push_context(ctx)
  def pop_context()
  def resolve_color_default(color)

## src/click/parser.py (533 lines)

## src/click/shell_completion.py (796 lines)
  def shell_complete(cli, ctx_args, prog_name, complete_var, instruction)
  class CompletionItem(t.Generic[_ValueT_co]): __init__
  class ShellComplete(): __init__, func_name, source_vars, source, get_completion_args, get_completions, format_completion, complete
  class BashComplete(ShellComplete): source, get_completion_args, format_completion
  class ZshComplete(ShellComplete): get_completion_args, format_completion
  class FishComplete(ShellComplete): get_completion_args, format_completion
  class PowerShellComplete(ShellComplete): get_completion_args, format_completion
  def add_completion_class(cls, name)
  def get_completion_class(shell)
  def get_completion_class(shell)
  def get_completion_class(shell)
  def get_completion_class(shell)
  def get_completion_class(shell)
  def split_arg_string(string)

## src/click/termui.py (1024 lines)
  def hidden_prompt_func(prompt)
  def prompt(text, default, hide_input, confirmation_prompt, type, value_proc, prompt_suffix, show_default, err, show_choices)
  def prompt(text, default, hide_input, confirmation_prompt, type, value_proc, prompt_suffix, show_default, err, show_choices)
  def prompt(text, default, hide_input, confirmation_prompt, type, value_proc, prompt_suffix, show_default, err, show_choices)
  def confirm(text, default, abort, prompt_suffix, show_default, err)
  def get_pager_file(color)
  def echo_via_pager(text_or_generator, color)
  def progressbar()
  def progressbar(iterable, length, label, hidden, show_eta, show_percent, show_pos, item_show_func, fill_char, empty_char, bar_template, info_sep, width, file, color, update_min_steps)
  def progressbar(iterable, length, label, hidden, show_eta, show_percent, show_pos, item_show_func, fill_char, empty_char, bar_template, info_sep, width, file, color, update_min_steps)
  def clear()
  def style(text, fg, bg, bold, dim, underline, overline, italic, blink, reverse, strikethrough, reset)
  def unstyle(text)
  def secho(message, file, nl, err, color)
  def edit(text, editor, env, require_save, extension)
  def edit(text, editor, env, require_save, extension)
  def edit(text, editor, env, require_save, extension, filename)
  def edit(text, editor, env, require_save, extension, filename)
  def launch(url, wait, locate)
  def getchar(echo)
  def raw_terminal()
  def pause(info, err)

## src/click/testing.py (796 lines)
  class EchoingStdin(): __init__, read, read1, readline, readlines
  class BytesIOCopy(io.BytesIO): __init__, flush, write
  class StreamMixer(): __init__
  def make_input_stream(input, charset)
  class Result(): __init__, output, stdout, stderr
  class CliRunner(): __init__, get_default_prog_name, make_env, isolation, invoke, isolated_filesystem

## src/click/types.py (1437 lines)
  class ParamTypeInfoDict(t.TypedDict): 
  class ParamType(t.Generic[_ValueT_co, _InputT_contra], abc.ABC): to_info_dict, get_metavar, get_missing_message, convert, split_envvar_value, fail, shell_complete
  class CompositeParamType(ParamType[_ValueT_co]): arity
  class FuncParamType(ParamType[_ValueT_co], t.Generic[_ValueT_contra, _ValueT_co]): __init__, to_info_dict, convert
  class UnprocessedParamType(ParamType[t.Any]): convert
  class StringParamType(ParamType[str]): convert
  class Choice(ParamType[_ValueT_co], t.Generic[_ValueT_co]): __init__, to_info_dict, normalize_choice, get_metavar, get_missing_message, convert, get_invalid_choice_message, shell_complete
  class DateTimeInfoDict(ParamTypeInfoDict): 
  class DateTime(ParamType[datetime]): __init__, to_info_dict, get_metavar, convert
  class IntParamType(_NumberParamTypeBase[t.SupportsInt | t.SupportsIndex, int]): 
  class IntRange(_NumberRangeBase[int, int], IntParamType): 
  class FloatParamType(_NumberParamTypeBase[t.SupportsFloat | t.SupportsIndex, float]): 
  class FloatRange(_NumberRangeBase[float, float], FloatParamType): __init__
  class BoolParamType(ParamType[bool]): str_to_bool, convert
  class UUIDParameterType(ParamType[uuid.UUID]): convert
  class FileInfoDict(ParamTypeInfoDict): 
  class File(ParamType[t.IO[t.Any]]): __init__, to_info_dict, resolve_lazy_flag, convert, shell_complete
  class PathInfoDict(ParamTypeInfoDict): 
  class Path(ParamType[_PathT_co, str | os.PathLike[str]], t.Generic[_PathT_co]): __init__, to_info_dict, coerce_path_result, convert, shell_complete
  class TupleInfoDict(ParamTypeInfoDict): 
  class Tuple(CompositeParamType[tuple[t.Any, ...]]): __init__, to_info_dict, name, arity, convert
  def convert_type(ty, default)
  def convert_type(ty, default)
  def convert_type(ty, default)
  def convert_type(ty, default)
  class OptionHelpExtra(t.TypedDict): 

## src/click/utils.py (676 lines)
  def make_str(value)
  def echo(message, file, nl, err, color)
  def open_file(filename, mode, encoding, errors, lazy, atomic)
  def format_filename(filename, shorten)
  def get_app_dir(app_name, roaming, force_posix)

## Test files (43)
  tests/test_abort_interrupt.py
  tests/test_arguments.py
  tests/test_basic.py
  tests/test_chain.py
  tests/test_command_decorators.py
  tests/test_commands.py
  tests/test_compat.py
  tests/test_context.py
  tests/test_custom_classes.py
  tests/test_defaults.py
  tests/test_deprecations.py
  tests/test_exceptions/test_FileError.py
  tests/test_formatting.py
  tests/test_imports.py
  tests/test_info_dict.py
  tests/test_normalization.py
  tests/test_options.py
  tests/test_parser.py
  tests/test_shell_completion.py
  tests/test_stream_lifecycle.py
  tests/test_termui.py
  tests/test_testing.py
  tests/test_types/test_Choice.py
  tests/test_types/test_convert_type.py
  tests/test_types/test_File.py
  tests/test_types/test_FloatRange.py
  tests/test_types/test_FuncParamType.py
  tests/test_types/test_IntRange.py
  tests/test_types/test_ParamType.py
  tests/test_types/test_Path.py
  tests/test_utils/test__detect_program_name.py
  tests/test_utils/test__expand_args.py
  tests/test_utils/test_confirm.py
  tests/test_utils/test_echo.py
  tests/test_utils/test_echo_via_pager.py
  tests/test_utils/test_format_filename.py
  tests/test_utils/test_KeepOpenFile.py
  tests/test_utils/test_LazyFile.py
  tests/test_utils/test_make_default_short_help.py
  tests/test_utils/test_open_file.py
  tests/test_utils/test_prompt.py
  tests/test_utils/test_sentinel.py
  tests/test_utils/test_style.py

## CHANGES.md (most recent releases, already implemented)
## Version 8.5.1

Released 2026-11-09

- Fix `copy.deepcopy()` and `pickle` on a `Parameter`, `Option` or `Command`. {pr}`3805`
- A `KeyboardInterrupt` arriving while `Command.main()` reports an abort or an error,
  or while it exits, no longer escapes as an unhandled traceback. The command still
  exits with the intended code; only the message may be lost. {issue}`3802`
- Add {meth}`Option.get_help_spec`, which returns the option's left help
  column even when the option is hidden. {meth}`Option.get_help_record` still
  returns `None` for hidden options, so help screens are unchanged. {pr}`3821`
- The `Positional arguments` help section lists every argument of the command,
  not only the documented ones. An argument with no `help` gets an empty
  description, the same way an option with no `help` does. {pr}`3860`
- {meth}`Argument.get_help_record` always returns a tuple. It used to return
  `None` for an argument with no `help`. {pr}`3860`
- Document which types are inferred from `default`, and what an unrecognized
  `type` callable does to a command-line value. {issue}`3036` {pr}`3808`
- `path_type` narrows the converted value's type for `convert` and `prompt`.
  {issue}`3822` {pr}`3858`
- {class}`Parameter` accepts a new `help` argument and {class}`Option` and {class}`Argument`
  inherits it. {meth}`Parameter.to_info_dict` now reports `help` for every kind of parameter.
  {pr}`3861`
- A command's short help no longer stops at an abbreviation such as `vs.` or `e.g.`
  inside the first sentence. A period ends the sentence only when it closes the text
  or the next word does not start in lowercase. {pr}`3865`
- With `show_envvar=True`, an option's error message now prints all variables of an
  `envvar` sequence instead of the `repr` of the sequence. {pr}`3884`
- An empty `envvar`, such as `[]` or `""`, shows the same help and error message as
  no `envvar` when `show_envvar=True`. The help screen used to show `[env var: ]`.
  {pr}`3884`
- Align command's deprecated help text to options and arguments: do not translate the
  command's own help text, only the `(DEPRECATED)` label. {pr}`3901`

## Version 8.5.0

Released 2026-08-24

- Add built-in shell completion support for PowerShell (Windows PowerShell
  5.1+ and pwsh 7+) alongside the existing `bash`, `zsh`, and `fish`
  completers. Use `_FOO_BAR_COMPLETE=powershell_source foo-bar` to generate
  the completion script. {issue}`2672` {pr}`3637`
- Supported versions of Windows enable ANSI terminal styles by default.
  Colorama is no longer a dependency and is not used. {issue}`2986` {pr}`3505`
- {class}`Argument` accepts a `help` parameter, and help output includes
  a `Positional arguments` section when argument help is available. {issue}`2983` {pr}`3473`
- `confirm()` and `prompt()` strip ANSI color and style codes from the
  prompt when the output stream does not support them, matching `echo()`.
  This stripping was lost in `8.4.0` when {pr}`2969` began writing the
  prompt with `input()` directly. {issue}`3572` {pr}`3653`
- Fix test failures when using pytest >= 9.1. {pr}`3656`
- {class}`Path` with `allow_dash=True` no longer triggers a `BytesWarning`,
  an error under `python -bb`, when checking a value against the `-`
  convention. {issue}`2877` {pr}`3642`
- Add {func}`custom_version_option`, a `--version` option whose output is
  produced by a callback, covering cases {func}`version_option` intentionally
  does not. The feature set of {func}`version_option` is now frozen. {pr}`3581`
- `style()` and `secho()` no longer silently drop the 256-color index `0`
  (black) passed as `fg` or `bg`, and now validate color arguments. Invalid
  colors raise a `ValueError` instead of a `TypeError`. {pr}`3677`
- The automatic help option stores its value under the reserved name
  `_click_default_help` instead of `help`, so a parameter named `help` no
  longer breaks parsing. The new name is visible in
  {meth}`Command.to_info_dict` output. Parameters that overwrite each other's
  value trigger a warning: an argument sharing its name with another
  parameter, or any parameter claiming the reserved name. Options may still
  share a name to compete for the same value (feature switches).
  {issue}`2819` {pr}`3678`
- `unstyle` and the ANSI handling behind help-text wrapping now strip the full
  CSI escape-sequence grammar. {pr}`3681`
- Streamline `Option` flag handling: the flag-kind, type, lazy-default and
  validation steps in `Option.__init__` move into focused helpers, and
  `flag_value` and `default` keep their unset sentinel at construction
  (resolved lazily on read) so `is UNSET` reliably tells a user-supplied value
  from an auto-derived one. Runtime behavior is unchanged, but
  {meth}`Parameter.to_info_dict` now resolves `default=True` on a feature
  switch to its `flag_value`, matching what the function receives at call
  time. {pr}`3641`
- {func}`get_binary_stream` and {func}`get_text_stream` are deprecated and
  will be removed in Click 9.0. {issue}`3481` {pr}`3695`
- The following `click.utils` names were never intentionally public and are
  now private (`_`-prefixed). The old names remain available with a
  `DeprecationWarning` until Click 9.0: `LazyFile`, `KeepOpenFile`,
  `make_default_short_help`, `PacifyFlushWrapper`, and `safecall`.
  {issue}`3099` {pr}`3695`
- Deprecate {meth}`CliRunner.isolated_filesystem`. It relies on
  {func}`os.chdir`, which mutates process-global state and is not
  thread-safe. The helper predates Python 3 and modern pytest: use a
  temporary directory ({class}`tempfile.TemporaryDirectory` or pytest's
  `tmp_path` fixture) with absolute paths instead. For running tests in
  parallel, use process-based isolation (such as `pytest-xdist`) rather
  than threads, since {meth}`CliRunner.invoke` also redirects the
  process-global standard streams. {issue}`3501` {issue}`3700` {pr}`3704`
- `prompt()` is now generically typed and returns the type produced by
  `type`, `value_proc`, or a matching `default` instead of `Any`.
  {class}`ParamType` takes a second optional type parameter describing the
  input value it accepts (`ParamType[int, str]` for a type converting
  strings to integers), defaulting to `Any`. {pr}`3407`
- {meth}`Command.get_help_option_names` returns the help option names in the
  order they were declared. {pr}`3728`
- {func}`get_pager_file` yields a text stream on Windows again. The temporary
  file backend opened its file in binary mode, so writing a `str` to the pager
  raised `TypeError: a bytes-like object is required, not 'str'`, and the
  `color` argument was ignored on that path. Regression introduced in `8.4.0`
  by {pr}`1572`. {issue}`3731` {issue}`3732` {issue}`3740` {pr}`3739`
- {func}`progressbar` settles on its final position when `update_min_steps`
  does not divide the total. Steps below that threshold are applied when the
  bar finishes, so `show_pos` renders `20/20` rather than the last multiple
  it reached. {issue}`3571` {pr}`3769`
- An error raised while writing to the pager no longer gets replaced by
  `PermissionError: [WinError 32]` on Windows. The temporary file backend
  unlinked its file without closing it first, and Windows refuses to remove a
  file the process still holds open, so the cleanup failure masked the real
  exception. {issue}`3731` {pr}`3764`
- The temporary file the pager writes to on Windows is opened with the encoding
  {func}`get_pager_file` picked for the output stream, and with
  `errors="replace"` to match the pipe backend. Any text stdout can encode
  reaches the pager.
- The temporary file pager backend forwards any parameters the user set in
  `PAGER` to the pager command instead of silently dropping them. On Windows,
