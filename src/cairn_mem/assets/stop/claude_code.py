"""Hook de Claude Code (S28.1): una sesión, como máximo un empujón.

SessionStart fija los saves iniciales y el offset del transcript de cada sesión. Stop
exige una herramienta de guardado de proyecto y un evento nuevo en ese proyecto; la
línea base de instalación es el fallback para sesiones ya en marcha.
"""

import json
import os
import re
import shlex
import sys
import time
from pathlib import Path
from typing import NamedTuple

NUDGE = "Al cerrar: si esta conversación te dio una razón que no está en el código (por qué el usuario quiere el cambio, una restricción, quién consume el dato), guárdala ahora en la memoria del proyecto con `cairn save`, con ese porqué en `--why` y un `--topic` estable. Una sola memoria. Si no hay ninguna razón así, no hagas nada."
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,200}")
# Los ficheros por sesión no se borraban nunca y `.cairn-nudge/` crecía sin tope.
PRUNE_AFTER = 7 * 24 * 60 * 60
PRUNE_SUFFIXES = (".baseline", ".offset", ".seen")
COMMAND_SEPARATORS = {";", "&", "&&", "|", "||", "|&", "\n"}
REDIRECTION_OPERATORS = {
    "<",
    "<<",
    "<<<",
    "<>",
    "<&",
    ">",
    ">>",
    ">|",
    ">&",
    "&>",
    "&>>",
}
CAIRN_COMMANDS = {"cairn", "cairn-mem", "cairn.exe", "cairn-mem.exe"}
SHELL_COMMANDS = {"bash", "sh", "bash.exe", "sh.exe"}
MAX_EVAL_DEPTH = 32
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\+?=")
VARIABLE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
SAVE_VALUE_OPTIONS = {
    "--anchor",
    "--body",
    "--id",
    "--kind",
    "--keywords",
    "--source",
    "--title",
    "--topic",
    "--why",
}
SHELL_WORD_BREAKS = set(" \t\r\n;&|<>()")
SHELL_CONTROL_WORDS = {
    "case",
    "coproc",
    "do",
    "done",
    "elif",
    "else",
    "esac",
    "exec",
    "exit",
    "fi",
    "for",
    "function",
    "if",
    "logout",
    "return",
    "select",
    "then",
    "time",
    "until",
    "while",
}
SET_SHORT_OPTIONS = frozenset("abefhkmnptuvxBCEHPT")
SET_LONG_OPTIONS = frozenset(
    {
        "allexport",
        "braceexpand",
        "emacs",
        "errexit",
        "errtrace",
        "functrace",
        "hashall",
        "histexpand",
        "history",
        "ignoreeof",
        "interactive-comments",
        "keyword",
        "monitor",
        "noclobber",
        "noexec",
        "noglob",
        "nologin",
        "notify",
        "onecmd",
        "physical",
        "pipefail",
        "posix",
        "privileged",
        "verbose",
        "vi",
        "xtrace",
    }
)


class _BashState(NamedTuple):
    redirected: bool = False
    scope_uncertain: bool = False
    lastpipe_uncertain: bool = False
    errexit: bool = False
    errexit_uncertain: bool = False
    pipefail: bool = False
    pipefail_uncertain: bool = False
    directory_changed: bool = False
    terminated: bool = False
    control_flow: bool = False
    shell_control: bool = False
    cairn_dir_readonly: bool = False
    cairn_dir_refs: frozenset[tuple[str, str]] = frozenset()
    cairn_dir_exported: bool = False
    cairn_dir_unexported: bool = False
    cairn_dir_retained: bool | None = None
    cairn_dir_array: bool = False
    uv_working_dir: str | None = None
    uv_working_dir_uncertain: bool = False
    uv_working_dir_exported: bool = False
    uv_working_dir_readonly: bool = False


class _BashAnalysis(NamedTuple):
    saved: bool | None
    state: _BashState


def _saves(directory: Path) -> int:
    try:
        text = (directory / ".cairn" / "events.jsonl").read_text(
            encoding="utf-8", errors="replace"
        )
    except OSError:
        return 0
    count = 0
    for line in text.split("\n"):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("op") == "save":
            count += 1
    return count


def _read_count(path: Path) -> int | None:
    try:
        count = int(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    return count if count >= 0 else None


def _unquote(token: str) -> str:
    try:
        words = shlex.split(token, posix=True)
    except ValueError:
        return token
    return words[0] if len(words) == 1 else token


def _command_name(token: str) -> str:
    command = _unquote(token).replace("\\", "/")
    command = command.removeprefix("$(").removeprefix("(")
    return command.rsplit("/", 1)[-1].lower()


def _command_parts(tokens: list[str]) -> tuple[list[str], list[str]]:
    index = 0
    while index < len(tokens) and ASSIGNMENT.match(tokens[index]):
        index += 1
    return tokens[:index], tokens[index:]


def _is_cairn_dir_assignment(token: str) -> bool:
    name, separator, _ = _unquote(token).partition("=")
    return bool(separator) and name.removesuffix("+") == "CAIRN_DIR"


def _is_uv_working_dir_assignment(token: str) -> bool:
    name, separator, _ = _unquote(token).partition("=")
    return bool(separator) and name.removesuffix("+") == "UV_WORKING_DIR"


def _builtin_option_flags(tokens: list[str]) -> set[str]:
    flags: set[str] = set()
    for token in tokens:
        option = _unquote(token)
        if option == "--" or re.fullmatch(r"[-+][A-Za-z]+", option) is None:
            break
        flags.update(option[0] + character for character in option[1:])
    return flags


def _valid_scope_builtin(name: str, flags: set[str]) -> bool:
    if name in {"declare", "typeset"}:
        return all(
            flag[1:] in "aAfFgiIlnrtux"
            and not (flag[0] == "+" and flag[1] == "r")
            for flag in flags
        )
    if name == "export":
        return all(flag in {"-f", "-n", "-p"} for flag in flags)
    if name == "readonly":
        return all(flag in {"-a", "-A", "-f", "-p"} for flag in flags)
    return True


def _nameref_target(name: str, refs: frozenset[tuple[str, str]]) -> str | None:
    targets = dict(refs)
    seen: set[str] = set()
    while name in targets and name not in seen:
        seen.add(name)
        name = targets[name]
    return None if name in seen else name


def _cairn_dir_shell_scope(state: _BashState) -> bool | None:
    if state.cairn_dir_array:
        return None
    if state.cairn_dir_unexported:
        return state.cairn_dir_retained
    return state.redirected


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _cairn_dir_override(tokens: list[str]) -> bool | None:
    redirected: bool | None = False
    for token in tokens:
        if not _is_cairn_dir_assignment(token):
            continue
        name, _, value = _unquote(token).partition("=")
        if name.endswith("+"):
            redirected = None
        elif not value:
            redirected = False
        elif _expands(token) or value in {".", ".."}:
            redirected = None
        else:
            try:
                root = _project_root() / ".cairn"
                target = Path(_unquote(value)).expanduser().resolve()
            except (OSError, RuntimeError):
                redirected = None
            else:
                redirected = target != root.resolve()
    return redirected


def _printf_mutates_cairn_dir(
    tokens: list[str], refs: frozenset[tuple[str, str]]
) -> bool:
    if not tokens or _command_name(tokens[0]) != "printf":
        return False
    index = 1
    while index < len(tokens):
        option = _unquote(tokens[index])
        if option == "--":
            index += 1
            break
        if option == "-v" and index + 1 < len(tokens):
            target = tokens[index + 1]
            return (
                _unquote(target) == "CAIRN_DIR"
                or _nameref_target(_unquote(target), refs) == "CAIRN_DIR"
                or _expands(target)
            )
        if option.startswith("-v") and len(option) > 2:
            target = option[2:]
            return (
                target == "CAIRN_DIR"
                or _nameref_target(target, refs) == "CAIRN_DIR"
                or _expands(target)
            )
        if not option.startswith("-") or option == "-":
            break
        index += 1
    return False


def _expands(token: str) -> bool:
    single_quoted = False
    double_quoted = False
    escaped = False
    for character in token:
        if single_quoted:
            if character == "'":
                single_quoted = False
            continue
        if escaped:
            escaped = False
        elif character == "\\":
            escaped = True
        elif character == "'" and not double_quoted:
            single_quoted = True
        elif character == '"':
            double_quoted = not double_quoted
        elif character in "$`" or (not double_quoted and character in "*?[{"):
            return True
    return False


def _command_substitution(token: str) -> bool:
    return _expands(token) and ("`" in token or "$(" in token)


def _substitution_may_save(tokens: list[str]) -> bool:
    for dollar, backtick in re.findall(r"\$\((.*)\)|`([^`]*)`", " ".join(tokens)):
        command = dollar or backtick
        if command and _bash_save(command) is not False:
            return True
    return False


def _personal_option(tokens: list[str]) -> bool | None:
    ambiguous = False
    index = 0
    while index < len(tokens):
        token = tokens[index]
        option = _unquote(token).split("=", 1)[0]
        if option in SAVE_VALUE_OPTIONS:
            if "=" in token:
                if _expands(token) and _unquote(token) == token:
                    ambiguous = True
            else:
                index += 1
                if index < len(tokens):
                    value = tokens[index]
                    if _expands(value) and _unquote(value) == value:
                        ambiguous = True
            index += 1
            continue
        if _expands(token):
            ambiguous = True
        elif (
            option.startswith("--")
            and len(option) > 2
            and "--personal".startswith(option)
        ):
            return True
        index += 1
    return None if ambiguous else False


def _directory_value(token: str) -> tuple[str | None, bool]:
    if _expands(token):
        return None, True
    value = _unquote(token)
    return (value, False) if value else (None, True)


def _uv_run_command(tokens: list[str]) -> tuple[int, str | None, bool] | None:
    if not tokens or _command_name(tokens[0]) != "uv":
        return None
    index = 1
    directory: str | None = None
    directory_uncertain = False
    while index < len(tokens) and _unquote(tokens[index]) != "run":
        option = _unquote(tokens[index])
        if option == "--directory":
            if index + 1 >= len(tokens):
                return None
            directory, directory_uncertain = _directory_value(tokens[index + 1])
            index += 2
        elif option.startswith("--directory="):
            directory, directory_uncertain = _directory_value(option.split("=", 1)[1])
            index += 1
        elif option.startswith("-"):
            index += 1
        else:
            return None
    if index >= len(tokens):
        return None
    index += 1
    while index < len(tokens):
        option = _unquote(tokens[index])
        if option == "--":
            index += 1
            break
        if option == "--directory":
            if index + 1 >= len(tokens):
                return None
            directory, directory_uncertain = _directory_value(tokens[index + 1])
            index += 2
        elif option.startswith("--directory="):
            directory, directory_uncertain = _directory_value(option.split("=", 1)[1])
            index += 1
        elif option.startswith("-"):
            index += 1
        else:
            break
    return (index, directory, directory_uncertain) if index < len(tokens) else None


def _malformed_uv_directory(tokens: list[str]) -> bool:
    if not tokens or _command_name(tokens[0]) != "uv":
        return False
    return any(
        _unquote(token) == "--directory" and index + 1 == len(tokens)
        for index, token in enumerate(tokens)
    )


def _uv_assignment_value(
    tokens: list[str],
) -> tuple[bool, str | None, bool]:
    for token in reversed(tokens):
        name, separator, value = _unquote(token).partition("=")
        if not separator or name.removesuffix("+") != "UV_WORKING_DIR":
            continue
        if name.endswith("+") or _expands(token) or not value:
            return True, None, True
        return True, value, False
    return False, None, False


def _uv_working_directory(
    assignments: list[str],
    run: tuple[int, str | None, bool],
    inherited: tuple[str | None, bool] | None = None,
) -> tuple[str | None, bool]:
    _, directory, uncertain = run
    if directory is not None or uncertain:
        return directory, uncertain
    found, value, assignment_uncertain = _uv_assignment_value(assignments)
    if found:
        return value, assignment_uncertain
    if inherited is not None:
        return inherited
    return os.environ.get("UV_WORKING_DIR") or None, False


def _uv_project_scope(directory: str) -> bool | None:
    try:
        root = _project_root()
        target = Path(directory).expanduser()
        if not target.is_absolute():
            target = Path.cwd() / target
        target = target.resolve()
    except (OSError, RuntimeError):
        return None
    return target == root or root in target.parents


def _save_index(tokens: list[str]) -> int | None:
    if not tokens:
        return None
    index = 0
    name = _command_name(tokens[index])
    if name == "uv":
        run = _uv_run_command(tokens)
        if run is None:
            return None
        index = run[0]
        name = _command_name(tokens[index])
    elif name == "pipx" and len(tokens) > 1 and _unquote(tokens[1]) == "run":
        index = 2
        while index < len(tokens) and _unquote(tokens[index]).startswith("-"):
            index += 1
        if index >= len(tokens):
            return None
        name = _command_name(tokens[index])
    if name not in CAIRN_COMMANDS and not _expands(tokens[index]):
        return None
    if index + 1 >= len(tokens):
        return None
    if _expands(tokens[index + 1]):
        return index
    return index if _unquote(tokens[index + 1]) == "save" else None


def _save_segment(
    tokens: list[str],
    assignments: list[str] | None = None,
    uv_directory: tuple[str | None, bool] | None = None,
) -> bool | None:
    index = _save_index(tokens)
    if index is None or _expands(tokens[index]) or _expands(tokens[index + 1]):
        return None
    personal = _personal_option(tokens[index + 2 :])
    saved = None if personal is None else not personal
    if saved is False or _command_name(tokens[0]) != "uv":
        return saved
    run = _uv_run_command(tokens)
    if run is None:
        return None
    directory, uncertain = _uv_working_directory(assignments or [], run, uv_directory)
    if uncertain:
        return None
    if directory is None:
        return saved
    if any(_is_cairn_dir_assignment(token) for token in assignments or []):
        return None
    scoped = _uv_project_scope(directory)
    return None if scoped is None else saved and scoped


def _set_options(
    tokens: list[str],
) -> tuple[bool, bool | None, bool | None, bool] | None:
    if not tokens or _command_name(tokens[0]) != "set":
        return None
    valid = True
    uncertain = False
    errexit: bool | None = None
    pipefail: bool | None = None
    index = 1
    while index < len(tokens):
        option = _unquote(tokens[index])
        if option == "--" or option in {"-", "+"}:
            break
        if not option.startswith(("-", "+")) or option.startswith("--"):
            break
        if _expands(tokens[index]):
            uncertain = True
            index += 1
            continue
        flags = option[1:]
        if flags == "o":
            if index + 1 >= len(tokens):
                index += 1
                continue
            value_token = tokens[index + 1]
            value = _unquote(value_token)
            if _expands(value_token):
                uncertain = True
            elif value == "errexit":
                errexit = option.startswith("-")
            elif value == "pipefail":
                pipefail = option.startswith("-")
            elif value not in SET_LONG_OPTIONS:
                valid = False
            index += 2
            continue
        if any(flag not in SET_SHORT_OPTIONS for flag in flags):
            valid = False
        if "e" in flags:
            errexit = option.startswith("-")
        index += 1
    return valid, errexit, pipefail, uncertain


def _nested_shell_command(
    tokens: list[str],
) -> tuple[str | None, bool, bool, bool, bool] | None:
    if not tokens or _command_name(tokens[0]) not in SHELL_COMMANDS:
        return None
    errexit = False
    lastpipe_uncertain = False
    pipefail = False
    pipefail_uncertain = False
    stdin_mode = False
    command_text: str | None = None
    index = 1
    while index < len(tokens):
        option = _unquote(tokens[index])
        if option == "--":
            index += 1
            break
        if option in {"--rcfile", "--init-file"}:
            index += 2
            continue
        if option in {"-O", "+O", "-o", "+o"}:
            if index + 1 < len(tokens):
                value = tokens[index + 1]
                if _unquote(value) == "errexit":
                    errexit = option == "-o"
                elif _unquote(value) == "pipefail" and option in {"-o", "+o"}:
                    pipefail = option == "-o"
                    pipefail_uncertain = _command_name(tokens[0]) not in {
                        "bash",
                        "bash.exe",
                    }
                elif option in {"-O", "-o"} and (
                    _unquote(value) == "lastpipe" or _expands(value)
                ):
                    lastpipe_uncertain = True
                    if _expands(value):
                        pipefail_uncertain = True
            index += 2
            continue
        if not option.startswith("-") or option == "-":
            break
        if not option.startswith("--"):
            flags = option[1:]
            if "e" in flags:
                errexit = not option.startswith("+")
            stdin_mode = stdin_mode or "s" in flags
            if "c" in flags:
                index += 1
                command_text = _unquote(tokens[index]) if index < len(tokens) else None
                break
        index += 1
    if command_text is None and not stdin_mode:
        return None
    return command_text, errexit, lastpipe_uncertain, pipefail, pipefail_uncertain


def _project_tool_save(name: object, tool_input: object) -> bool | None:
    if name == "mcp__cairn__save":
        if not isinstance(tool_input, dict):
            return None
        return tool_input.get("scope", "project") == "project"
    if name != "Bash":
        return False
    if not isinstance(tool_input, dict):
        return None
    command = tool_input.get("command")
    return _bash_save(command) if isinstance(command, str) else None


def _remove_line_continuations(command: str) -> str:
    result: list[str] = []
    single_quoted = False
    double_quoted = False
    escaped = False
    index = 0
    while index < len(command):
        character = command[index]
        if single_quoted:
            result.append(character)
            if character == "'":
                single_quoted = False
        elif escaped:
            result.append(character)
            escaped = False
        elif character == "\\":
            if index + 1 < len(command) and command[index + 1] == "\n":
                index += 2
                continue
            result.append(character)
            escaped = True
        elif character == "'" and not double_quoted:
            result.append(character)
            single_quoted = True
        else:
            result.append(character)
            if character == '"':
                double_quoted = not double_quoted
        index += 1
    return "".join(result)


def _has_quote_adjacency(command: str) -> bool:
    single_quoted = False
    double_quoted = False
    escaped = False
    in_word = False
    after_quote = False
    index = 0
    while index < len(command):
        character = command[index]
        if single_quoted:
            if character == "'":
                single_quoted = False
                after_quote = True
            index += 1
            continue
        if double_quoted:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                double_quoted = False
                after_quote = True
            index += 1
            continue
        if after_quote and character not in SHELL_WORD_BREAKS:
            return True
        if escaped:
            escaped = False
            in_word = True
            after_quote = False
        elif character == "\\":
            escaped = True
            in_word = True
            after_quote = False
        elif character in "'\"":
            if in_word:
                return True
            in_word = True
            after_quote = False
            single_quoted = character == "'"
            double_quoted = character == '"'
        elif character in SHELL_WORD_BREAKS:
            in_word = False
            after_quote = False
        elif character == "#" and not in_word:
            newline = command.find("\n", index)
            if newline < 0:
                return False
            index = newline + 1
            in_word = False
            after_quote = False
            continue
        else:
            in_word = True
            after_quote = False
        index += 1
    return False


def _join_escaped_punctuation(tokens: list[str]) -> list[str] | None:
    joined: list[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        trailing_backslashes = len(token) - len(token.rstrip("\\"))
        if trailing_backslashes % 2 and index + 1 < len(tokens):
            following = tokens[index + 1]
            if following == "\n":
                return None
            if following in {"<", ">", "&", ";", "|", "(", ")"} or following.startswith(
                "#"
            ):
                joined.append(token + following)
                index += 2
                continue
            if following and set(following) <= SHELL_WORD_BREAKS:
                return None
        joined.append(token)
        index += 1
    return joined


def _split_punctuation(tokens: list[str]) -> list[str]:
    split: list[str] = []
    for token in tokens:
        if (
            token
            and set(token) <= SHELL_WORD_BREAKS
            and token not in REDIRECTION_OPERATORS
            and not token.startswith("((")
        ):
            split.extend(
                re.findall(
                    r"&&|\|\||\|&|&>>|&>|>&|<<<|<<|<>|<&|>\||>>|[();&|<>\n]",
                    token,
                )
            )
        else:
            split.append(token)
    return split


def _join_command_substitutions(tokens: list[str]) -> list[str] | None:
    joined: list[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.endswith("$") and index + 1 < len(tokens) and tokens[index + 1] == "(":
            depth = 1
            index += 2
            inner: list[str] = []
            while index < len(tokens) and depth:
                item = tokens[index]
                if item == "(":
                    depth += 1
                elif item == ")":
                    depth -= 1
                    if depth == 0:
                        break
                inner.append(item)
                index += 1
            if depth:
                return None
            joined.append(token[:-1] + "$(" + " ".join(inner) + ")")
        else:
            joined.append(token)
        index += 1
    return joined


def _bash_tokens(command: str) -> list[str] | None:
    command = _remove_line_continuations(command)
    if _has_quote_adjacency(command):
        return None
    try:
        lexer = shlex.shlex(command, posix=False, punctuation_chars="();&|<>\n")
        lexer.whitespace = " \t\r"
        lexer.whitespace_split = True
        lexer.commenters = ""
        raw_tokens = list(lexer)
    except ValueError:
        return None
    tokens = _join_escaped_punctuation(_split_punctuation(raw_tokens))
    if tokens is None:
        return None
    tokens = _join_command_substitutions(tokens)
    if tokens is None:
        return None
    normalized: list[str] = []
    comment = False
    redirection_target = False
    for token in tokens:
        if token.startswith("(("):
            return None
        if comment:
            if token == "\n":
                comment = False
                normalized.append(token)
            continue
        if redirection_target:
            if (
                token == "\n"
                or token.startswith("#")
                or token in COMMAND_SEPARATORS
                or token in REDIRECTION_OPERATORS
                or token in {"(", ")"}
            ):
                return None
            redirection_target = False
            continue
        if token == "\n":
            normalized.append(token)
            continue
        if token.startswith("#"):
            comment = True
            continue
        if token in REDIRECTION_OPERATORS:
            if token.startswith("<<"):
                return None
            if normalized and normalized[-1].isdigit():
                normalized.pop()
            redirection_target = True
            continue
        if token and set(token) <= SHELL_WORD_BREAKS:
            normalized.extend(
                re.findall(r"&&|\|\||\|&|&>>|&>|>&|<<<|<<|<>|<&|>\||>>|[();&|<>\n]", token)
            )
            continue
        normalized.append(token)
    return None if redirection_target else normalized


class _Loop:
    """Estado mutable del recorrido por tokens: grupos, tuberías y veredicto."""

    __slots__ = (
        "conditional",
        "definite_non_project",
        "definite_save",
        "group_statuses",
        "groups",
        "pipeline",
        "pipeline_failed",
        "pipeline_last_failed",
        "pipeline_negated",
        "pipeline_seen",
        "pipeline_uncertain",
        "possible_save",
        "scope_stack",
        "segment",
        "uncertain",
    )

    def __init__(self) -> None:
        self.conditional = False
        self.definite_non_project = False
        self.definite_save = False
        self.group_statuses: list[bool | None] = []
        self.groups: list[tuple[str, bool, bool]] = []
        self.pipeline = False
        self.pipeline_failed = False
        self.pipeline_last_failed: bool | None = None
        self.pipeline_negated = False
        self.pipeline_seen = False
        self.pipeline_uncertain = False
        self.possible_save = False
        self.scope_stack: list[_BashState] = []
        self.segment: list[str] = []
        self.uncertain = False

    def inherited_conditional(self) -> bool:
        return any(value for _, value, _ in self.groups)


class _Command(NamedTuple):
    """Comando simple ya normalizado: prefijos, opciones y ámbito del segmento."""

    name: str
    words: list[str]
    assignments: list[str]
    persistent_tokens: list[str]
    flags: set[str]
    valid_scope_builtin: bool
    display_only: bool
    export_removed: bool
    names_cairn_dir: bool
    unconditional: bool
    persistent_scope: bool
    local_cairn_scope: bool
    local_redirected: bool | None
    local_scope_uncertain: bool
    printf_scope: bool


class _CairnFacts(NamedTuple):
    """Atributos de `CAIRN_DIR` que describe el comando, sin tocar el estado."""

    direct_assignment: bool
    persistent_attribute: bool
    command_local_mutation: bool
    attribute_assignment: bool
    assignment_tokens: list[str]
    value_redirected: bool | None
    integer_declaration: bool
    invalid_readonly_assignment: bool
    redirected: bool | None
    nameref_declaration: bool
    array_declaration: bool
    array_state: bool
    readonly_declaration: bool
    export_added: bool


class _UvFacts(NamedTuple):
    """Atributos de `UV_WORKING_DIR` que describe el comando."""

    local_scope: bool
    tokens: list[str]
    named: bool
    builtin: bool
    mutation: bool
    export_added: bool
    export_removed: bool
    readonly: bool
    indirect: bool


def _initial_bash_state(
    errexit: bool,
    lastpipe_uncertain: bool,
    pipefail: bool,
    pipefail_uncertain: bool,
) -> _BashState:
    exported = "CAIRN_DIR" in os.environ
    redirected = (
        _cairn_dir_override([f"CAIRN_DIR={shlex.quote(os.environ['CAIRN_DIR'])}"])
        if exported
        else False
    )
    return _BashState(
        redirected=redirected is True,
        scope_uncertain=redirected is None,
        lastpipe_uncertain=lastpipe_uncertain,
        errexit=errexit,
        pipefail=pipefail,
        pipefail_uncertain=pipefail_uncertain,
        cairn_dir_exported=exported,
        uv_working_dir=os.environ.get("UV_WORKING_DIR") or None,
        uv_working_dir_exported="UV_WORKING_DIR" in os.environ,
    )


def _exhausted_state(state: _BashState) -> _BashState:
    return state._replace(
        scope_uncertain=True,
        errexit_uncertain=True,
        pipefail_uncertain=True,
        directory_changed=True,
        control_flow=True,
    )


def _open_group(state: _BashState, loop: _Loop, token: str) -> _BashState | None:
    if loop.segment:
        return None
    if loop.pipeline and state.errexit:
        state = state._replace(control_flow=True)
        loop.uncertain = True
    loop.groups.append((token, loop.conditional, token == "(" or loop.pipeline))
    loop.group_statuses.append(None)
    loop.scope_stack.append(state)
    loop.conditional = False
    loop.pipeline = False
    loop.segment = []
    return state


def _accept_group_closer(
    state: _BashState, loop: _Loop, token: str, next_token: str | None
) -> tuple[_BashState, bool, bool] | None:
    if not loop.groups:
        return None
    expected = ")" if loop.groups[-1][0] == "(" else "}"
    if token != expected:
        return None
    isolated_group = loop.groups[-1][2] or next_token in {"|", "|&", "&"}
    closing_segment = bool(loop.segment)
    if next_token in {"&&", "||"}:
        state = state._replace(scope_uncertain=True)
    return state, isolated_group, closing_segment


def _strip_prefixes(segment: list[str]) -> tuple[bool, list[str], list[str], list[str]]:
    negated = False
    while segment and segment[0] == "!":
        negated = not negated
        segment = segment[1:]
    assignments, words = _command_parts(segment)
    while words and _command_name(words[0]) in {"builtin", "command"}:
        prefix = _command_name(words[0])
        words = words[1:]
        if prefix == "command":
            while words and _unquote(words[0]) == "-p":
                words = words[1:]
        if words and _unquote(words[0]) == "--":
            words = words[1:]
    return negated, segment, assignments, words


def _command(
    state: _BashState,
    loop: _Loop,
    token: str,
    assignments: list[str],
    words: list[str],
) -> _Command:
    name = _command_name(words[0]) if words else ""
    persistent_tokens: list[str] = []
    if name in {"export", "readonly", "declare", "typeset"}:
        persistent_tokens = words[1:]
    elif not words:
        persistent_tokens = assignments
    flags = _builtin_option_flags(words[1:])
    valid_scope_builtin = _valid_scope_builtin(name, flags)
    export_removed = valid_scope_builtin and (
        name in {"declare", "typeset"} and "+x" in flags or name == "export" and "-n" in flags
    )
    names_cairn_dir = any(
        _unquote(item).partition("=")[0].removesuffix("+") == "CAIRN_DIR"
        for item in words[1:]
    )
    unconditional = (
        not loop.conditional
        and not loop.pipeline
        and not loop.inherited_conditional()
        and token not in {"|", "|&", "&"}
    )
    persistent_scope = not loop.pipeline and token not in {"|", "|&", "&"}
    local_cairn_scope = bool(words) and any(
        _is_cairn_dir_assignment(item) for item in assignments
    )
    local_redirected = _cairn_dir_override(assignments) if words else False
    return _Command(
        name=name,
        words=words,
        assignments=assignments,
        persistent_tokens=persistent_tokens,
        flags=flags,
        valid_scope_builtin=valid_scope_builtin,
        display_only=any(flag in {"-p", "-f", "-F"} for flag in flags),
        export_removed=export_removed,
        names_cairn_dir=names_cairn_dir,
        unconditional=unconditional,
        persistent_scope=persistent_scope,
        local_cairn_scope=local_cairn_scope,
        local_redirected=local_redirected,
        local_scope_uncertain=local_cairn_scope and local_redirected is None,
        printf_scope=(
            name == "printf" and _printf_mutates_cairn_dir(words, state.cairn_dir_refs)
        ),
    )


def _cairn_facts(state: _BashState, command: _Command) -> _CairnFacts:
    name = command.name
    flags = command.flags
    valid = command.valid_scope_builtin
    display_only = command.display_only
    names_cairn_dir = command.names_cairn_dir
    direct_assignment = any(
        _is_cairn_dir_assignment(item) for item in command.persistent_tokens
    )
    persistent_attribute = command.local_cairn_scope and not display_only and (
        name == "readonly" and valid and names_cairn_dir
        or name == "export" and names_cairn_dir and not command.export_removed
        or name in {"declare", "typeset"}
        and names_cairn_dir
        and any(flag in {"-r", "-x"} for flag in flags)
    )
    command_local_mutation = command.local_cairn_scope and (
        name == "unset"
        or name in {"declare", "typeset"}
        and not persistent_attribute
        or name == "export"
        and command.export_removed
    )
    assignment_tokens = (
        command.persistent_tokens
        if direct_assignment
        else command.assignments
        if persistent_attribute
        else []
    )
    value_redirected = _cairn_dir_override(assignment_tokens)
    integer_declaration = valid and name in {"declare", "typeset"} and "-i" in flags
    invalid_readonly_assignment = (
        name == "readonly" and not valid and direct_assignment and "-x" not in flags
    )
    if invalid_readonly_assignment:
        redirected: bool | None = False
    elif integer_declaration and direct_assignment:
        values = [
            _unquote(item).partition("=")[2]
            for item in command.persistent_tokens
            if _is_cairn_dir_assignment(item)
        ]
        redirected = (
            True
            if all(not value or re.fullmatch(r"[+-]?\d+", value) for value in values)
            else None
        )
    else:
        redirected = (
            False
            if command.export_removed
            else None
            if command.printf_scope
            else value_redirected
        )
    array_declaration = (
        valid
        and name in {"declare", "typeset"}
        and any(flag in {"-a", "-A"} for flag in flags)
    )
    return _CairnFacts(
        direct_assignment=direct_assignment,
        persistent_attribute=persistent_attribute,
        command_local_mutation=command_local_mutation,
        attribute_assignment=direct_assignment or persistent_attribute,
        assignment_tokens=assignment_tokens,
        value_redirected=value_redirected,
        integer_declaration=integer_declaration,
        invalid_readonly_assignment=invalid_readonly_assignment,
        redirected=redirected,
        nameref_declaration=valid and name in {"declare", "typeset"} and "-n" in flags,
        array_declaration=array_declaration,
        array_state=state.cairn_dir_array or array_declaration,
        readonly_declaration=not display_only
        and names_cairn_dir
        and (
            valid
            and (name == "readonly" or name in {"declare", "typeset"} and "-r" in flags)
            or invalid_readonly_assignment
        ),
        export_added=valid
        and not display_only
        and names_cairn_dir
        and (
            name == "export"
            and not command.export_removed
            or name in {"declare", "typeset"} and "-x" in flags and "+x" not in flags
        ),
    )


def _uv_facts(command: _Command) -> _UvFacts:
    flags = command.flags
    name = command.name
    tokens = command.words[1:] if command.words else command.assignments
    named = any(
        _unquote(item).partition("=")[0].removesuffix("+") == "UV_WORKING_DIR"
        for item in tokens
    )
    builtin = (
        command.valid_scope_builtin
        and not command.display_only
        and name in {"export", "readonly", "declare", "typeset"}
    )
    return _UvFacts(
        local_scope=any(
            _is_uv_working_dir_assignment(item) for item in command.assignments
        ),
        tokens=tokens,
        named=named,
        builtin=builtin,
        mutation=named and (not command.words or builtin or name == "unset"),
        export_added=builtin
        and (
            name == "export"
            and not command.export_removed
            or name in {"declare", "typeset"} and "-x" in flags and "+x" not in flags
        ),
        export_removed=builtin and command.export_removed,
        readonly=builtin
        and (name == "readonly" or name in {"declare", "typeset"} and "-r" in flags),
        indirect=builtin
        and name in {"declare", "typeset"}
        and ("-n" in flags or any(flag in {"-a", "-A"} for flag in flags)),
    )


def _apply_uv_scope(state: _BashState, command: _Command, uv: _UvFacts) -> _BashState:
    if not (uv.mutation and command.persistent_scope):
        return state
    if not command.unconditional or (
        state.uv_working_dir_readonly and not uv.readonly
    ):
        return state._replace(uv_working_dir_uncertain=True)
    if command.name == "unset":
        return state._replace(
            uv_working_dir=None,
            uv_working_dir_uncertain=False,
            uv_working_dir_exported=False,
            uv_working_dir_readonly=False,
        )
    if uv.indirect:
        return state._replace(uv_working_dir_uncertain=True)
    found, value, value_uncertain = _uv_assignment_value(uv.tokens)
    return state._replace(
        uv_working_dir=value if found else state.uv_working_dir,
        uv_working_dir_uncertain=value_uncertain if found else state.uv_working_dir_uncertain,
        uv_working_dir_exported=(
            True
            if uv.export_added
            else False
            if uv.export_removed
            else state.uv_working_dir_exported
        ),
        uv_working_dir_readonly=state.uv_working_dir_readonly or uv.readonly,
    )


def _apply_cairn_scope(
    state: _BashState, command: _Command, cairn: _CairnFacts
) -> _BashState:
    if (
        cairn.array_declaration
        and command.names_cairn_dir
        and command.persistent_scope
        and not cairn.command_local_mutation
        and not state.cairn_dir_readonly
    ):
        if command.unconditional:
            state = state._replace(
                redirected=False,
                scope_uncertain=False,
                cairn_dir_exported=False,
                cairn_dir_unexported=True,
                cairn_dir_retained=None,
                cairn_dir_array=True,
            )
        else:
            state = state._replace(scope_uncertain=True, cairn_dir_retained=None)
    if (
        not command.display_only
        and not cairn.nameref_declaration
        and (
            command.valid_scope_builtin
            and (
                command.printf_scope
                or command.export_removed
                and command.names_cairn_dir
                or cairn.export_added
            )
            or cairn.attribute_assignment
            and (command.valid_scope_builtin or cairn.invalid_readonly_assignment)
        )
        and command.persistent_scope
        and not cairn.command_local_mutation
    ):
        if state.cairn_dir_readonly:
            if not command.unconditional:
                state = state._replace(scope_uncertain=True)
        elif command.unconditional:
            if cairn.array_state:
                state = state._replace(
                    redirected=False,
                    scope_uncertain=False,
                    cairn_dir_exported=False,
                    cairn_dir_unexported=True,
                    cairn_dir_retained=None,
                    cairn_dir_array=True,
                )
            elif command.export_removed:
                retained = (
                    cairn.value_redirected
                    if cairn.direct_assignment or cairn.persistent_attribute
                    else _cairn_dir_shell_scope(state)
                )
                state = state._replace(
                    redirected=False,
                    scope_uncertain=False,
                    cairn_dir_exported=False,
                    cairn_dir_unexported=True,
                    cairn_dir_retained=retained,
                )
            elif cairn.export_added:
                retained = (
                    cairn.redirected
                    if cairn.direct_assignment or cairn.persistent_attribute
                    else _cairn_dir_shell_scope(state)
                )
                state = state._replace(
                    redirected=retained is True,
                    scope_uncertain=retained is None,
                    cairn_dir_exported=True,
                    cairn_dir_unexported=False,
                    cairn_dir_retained=None,
                )
            elif state.cairn_dir_exported:
                state = state._replace(
                    redirected=cairn.redirected is True,
                    scope_uncertain=cairn.redirected is None,
                    cairn_dir_exported=True,
                    cairn_dir_unexported=False,
                    cairn_dir_retained=None,
                )
            else:
                state = state._replace(
                    redirected=False,
                    scope_uncertain=False,
                    cairn_dir_exported=False,
                    cairn_dir_unexported=True,
                    cairn_dir_retained=cairn.redirected,
                )
        else:
            state = state._replace(scope_uncertain=True)
    if (
        cairn.readonly_declaration
        and command.names_cairn_dir
        and command.persistent_scope
        and not cairn.command_local_mutation
    ):
        state = state._replace(cairn_dir_readonly=True)
        if not command.unconditional:
            state = state._replace(scope_uncertain=True)
    if (
        cairn.nameref_declaration
        and command.persistent_scope
        and not cairn.command_local_mutation
    ):
        refs: set[tuple[str, str]] = set()
        cairn_dir_ref = False
        for item in command.words[1:]:
            ref, separator, value = _unquote(item).partition("=")
            if (
                separator
                and VARIABLE_NAME.fullmatch(ref)
                and VARIABLE_NAME.fullmatch(value)
            ):
                if ref == "CAIRN_DIR":
                    cairn_dir_ref = True
                else:
                    refs.add((ref, value))
        state = state._replace(cairn_dir_refs=state.cairn_dir_refs | frozenset(refs))
        if cairn_dir_ref:
            state = state._replace(scope_uncertain=True)
    if (
        command.name == "unset"
        and "CAIRN_DIR" in command.words[1:]
        and command.persistent_scope
        and not cairn.command_local_mutation
        and not state.cairn_dir_readonly
    ):
        if command.unconditional:
            state = state._replace(
                redirected=False,
                scope_uncertain=True,
                cairn_dir_exported=False,
                cairn_dir_unexported=False,
                cairn_dir_retained=None,
                cairn_dir_array=False,
            )
        else:
            state = state._replace(scope_uncertain=True)
    return state


def _record_status(
    loop: _Loop, segment: list[str], name: str, negated: bool
) -> bool | None:
    status_failed = False if name == "true" else True if name == "false" else None
    command_failed = status_failed
    if any(item in REDIRECTION_OPERATORS for item in segment):
        command_failed = None
    if status_failed is not None and negated:
        status_failed = not status_failed
        command_failed = status_failed
    if not loop.pipeline_seen:
        loop.pipeline_negated = negated
    loop.pipeline_seen = True
    loop.pipeline_last_failed = status_failed
    if status_failed is True:
        loop.pipeline_failed = True
    elif status_failed is None:
        loop.pipeline_uncertain = True
    return command_failed


def _apply_control_flow(
    state: _BashState,
    loop: _Loop,
    command: _Command,
    negated: bool,
    command_failed: bool | None,
) -> tuple[_BashState, bool | None, bool]:
    name = command.name
    words = command.words
    options = _set_options(words)
    if name == "set" and options is not None:
        valid, setting, pipefail_setting, option_uncertain = options
        command_failed = None if option_uncertain else not valid
        if option_uncertain:
            state = state._replace(
                errexit_uncertain=True, pipefail_uncertain=True, control_flow=True
            )
            loop.uncertain = True
        elif not valid:
            if (
                state.errexit
                and not state.errexit_uncertain
                and command.unconditional
                and not negated
                and not state.shell_control
            ):
                state = state._replace(terminated=True)
            elif not command.unconditional or negated:
                state = state._replace(errexit_uncertain=True, control_flow=True)
                loop.uncertain = True
        else:
            if setting is not None:
                if command.unconditional:
                    state = state._replace(errexit=setting, errexit_uncertain=False)
                else:
                    state = state._replace(errexit_uncertain=True, control_flow=True)
                    loop.uncertain = True
            if pipefail_setting is not None:
                if command.unconditional:
                    state = state._replace(
                        pipefail=pipefail_setting, pipefail_uncertain=False
                    )
                else:
                    state = state._replace(pipefail_uncertain=True, control_flow=True)
                    loop.uncertain = True
    if name in {"exit", "logout"} and command.unconditional:
        return state._replace(terminated=True), command_failed, False
    if name in {"cd", "pushd", "popd"}:
        return state._replace(directory_changed=True), command_failed, False
    if (
        name == "false"
        and state.errexit
        and not state.errexit_uncertain
        and command.unconditional
        and not negated
        and not state.shell_control
    ):
        return state._replace(terminated=True), command_failed, False
    if (
        words
        and state.errexit
        and not state.errexit_uncertain
        and command.unconditional
        and not negated
        and not state.shell_control
        and name not in {"eval", "set", "true"}
        and _save_index(words) is None
    ):
        loop.uncertain = True
        return (
            state._replace(errexit_uncertain=True, control_flow=True),
            command_failed,
            False,
        )
    if name in SHELL_CONTROL_WORDS:
        loop.uncertain = True
        state = state._replace(
            control_flow=True,
            shell_control=state.shell_control
            or name not in {"exec", "exit", "logout", "return", "time"},
        )
        if _save_index(words[1:]) is not None:
            loop.possible_save = True
        return state, command_failed, False
    if words and _expands(words[0]):
        loop.uncertain = True
        if _save_index(words) is not None:
            loop.possible_save = True
        return state, command_failed, False
    return state, command_failed, bool(words)

def _resolve_save(
    state: _BashState,
    loop: _Loop,
    command: _Command,
    uv: _UvFacts,
    tokens: list[str],
    depth: int,
) -> tuple[_BashState, bool | None, tuple[str | None, bool, bool, bool, bool] | None]:
    nested_command = _nested_shell_command(command.words)
    if nested_command is not None:
        (
            nested_text,
            nested_errexit,
            nested_lastpipe,
            nested_pipefail,
            nested_pipefail_uncertain,
        ) = nested_command
        if nested_text is None:
            saved = (
                None
                if any(item in {"|", "|&", "<", "<&", "<>"} for item in tokens)
                else False
            )
        else:
            uv_assignments = [
                item
                for item in command.assignments
                if _is_uv_working_dir_assignment(item)
            ]
            if state.uv_working_dir_uncertain:
                uv_assignments.insert(0, "UV_WORKING_DIR=$UV_WORKING_DIR")
            elif state.uv_working_dir_exported:
                uv_assignments.insert(
                    0, "UV_WORKING_DIR=" + shlex.quote(state.uv_working_dir or "")
                )
            if uv_assignments:
                nested_text = " ".join([*uv_assignments, nested_text])
            saved = _bash_save(
                nested_text,
                errexit=nested_errexit,
                lastpipe_uncertain=nested_lastpipe,
                pipefail=nested_pipefail,
                pipefail_uncertain=nested_pipefail_uncertain,
            )
    elif command.name == "eval":
        saved = None
        eval_words = command.words[1:]
        if eval_words and _unquote(eval_words[0]) == "--":
            eval_words = eval_words[1:]
        if state.errexit_uncertain or any(_expands(item) for item in eval_words):
            if uv.local_scope or any(
                "UV_WORKING_DIR" in _unquote(item) for item in eval_words
            ):
                state = state._replace(uv_working_dir_uncertain=True)
        else:
            eval_state = state
            if command.local_cairn_scope and not state.cairn_dir_readonly:
                eval_state = eval_state._replace(
                    redirected=command.local_redirected is True,
                    scope_uncertain=command.local_scope_uncertain,
                    cairn_dir_exported=True,
                    cairn_dir_unexported=False,
                    cairn_dir_retained=None,
                )
            if uv.local_scope:
                _, uv_value, uv_uncertain = _uv_assignment_value(command.assignments)
                eval_state = eval_state._replace(
                    uv_working_dir=uv_value,
                    uv_working_dir_uncertain=uv_uncertain,
                    uv_working_dir_exported=True,
                    uv_working_dir_readonly=False,
                )
            analysis = _bash_analysis(
                " ".join(_unquote(item) for item in eval_words),
                state=eval_state,
                depth=depth + 1,
            )
            saved = analysis.saved
            if command.unconditional and command.persistent_scope:
                if saved is None:
                    state = state._replace(
                        scope_uncertain=True,
                        errexit_uncertain=True,
                        directory_changed=True,
                        control_flow=True,
                    )
                elif (
                    command.local_cairn_scope and not state.cairn_dir_readonly
                    or uv.local_scope
                ):
                    state = analysis.state._replace(
                        redirected=state.redirected,
                        scope_uncertain=state.scope_uncertain,
                        cairn_dir_readonly=state.cairn_dir_readonly,
                        cairn_dir_refs=state.cairn_dir_refs,
                        cairn_dir_exported=state.cairn_dir_exported,
                        cairn_dir_unexported=state.cairn_dir_unexported,
                        cairn_dir_retained=state.cairn_dir_retained,
                        cairn_dir_array=state.cairn_dir_array,
                        uv_working_dir=state.uv_working_dir,
                        uv_working_dir_uncertain=state.uv_working_dir_uncertain,
                        uv_working_dir_exported=state.uv_working_dir_exported,
                        uv_working_dir_readonly=state.uv_working_dir_readonly,
                    )
                else:
                    state = analysis.state
            elif (
                loop.conditional or loop.inherited_conditional()
            ) and analysis.state != eval_state:
                state = state._replace(
                    scope_uncertain=True,
                    errexit_uncertain=True,
                    directory_changed=True,
                    control_flow=True,
                    uv_working_dir_uncertain=True,
                )
                loop.uncertain = True
    else:
        saved = _save_segment(
            command.words,
            command.assignments,
            (
                state.uv_working_dir if state.uv_working_dir_exported else None,
                state.uv_working_dir_uncertain,
            ),
        )
    return state, saved, nested_command


def _arbitrate(
    state: _BashState,
    loop: _Loop,
    command: _Command,
    saved: bool | None,
    nested_command: tuple[str | None, bool, bool, bool, bool] | None,
) -> None:
    substitution_save = _substitution_may_save(command.words)
    if (
        command.words
        and any(_is_cairn_dir_assignment(item) for item in command.assignments)
        and not state.cairn_dir_readonly
    ):
        effective_redirected = command.local_redirected
        effective_scope_uncertain = (
            command.local_scope_uncertain or state.lastpipe_uncertain
        )
    else:
        effective_redirected = state.redirected
        effective_scope_uncertain = state.scope_uncertain or state.lastpipe_uncertain
    if command.name != "eval" and saved is not False and effective_scope_uncertain:
        saved = None
    elif command.name != "eval" and (
        saved is True
        and effective_redirected
        or saved is None
        and effective_redirected
        and not substitution_save
    ):
        saved = False
    if substitution_save:
        loop.uncertain = True
        loop.possible_save = True
    if saved is None and (
        nested_command is not None
        or command.name == "eval"
        or _malformed_uv_directory(command.words)
        or _save_index(command.words) is not None
        or effective_scope_uncertain
    ):
        loop.uncertain = True
        loop.possible_save = True
    if saved is False:
        loop.definite_non_project = True
    elif saved is True:
        if (
            state.control_flow
            or state.directory_changed
            or loop.conditional
            or loop.inherited_conditional()
        ):
            loop.possible_save = True
        else:
            loop.definite_save = True


def _process_segment(
    state: _BashState, loop: _Loop, token: str, tokens: list[str], depth: int
) -> tuple[_BashState, bool | None]:
    negated, segment, assignments, words = _strip_prefixes(loop.segment)
    loop.segment = segment
    command = _command(state, loop, token, assignments, words)
    if command.name == "shopt" and any(
        _unquote(item) == "lastpipe" or _expands(item) for item in command.words[1:]
    ):
        state = state._replace(lastpipe_uncertain=True)
    uv = _uv_facts(command)
    state = _apply_uv_scope(state, command, uv)
    state = _apply_cairn_scope(state, command, _cairn_facts(state, command))
    command_failed = _record_status(loop, segment, command.name, negated)
    state, command_failed, resolve = _apply_control_flow(
        state, loop, command, negated, command_failed
    )
    if resolve:
        state, saved, nested_command = _resolve_save(
            state, loop, command, uv, tokens, depth
        )
        _arbitrate(state, loop, command, saved, nested_command)
    return state, command_failed


def _finish_statement(
    state: _BashState,
    loop: _Loop,
    token: str,
    next_token: str | None,
    command_failed: bool | None,
    closing_group: str | None,
    closing_segment: bool,
    isolated_group: bool,
) -> _BashState:
    if (
        loop.groups
        and not closing_group
        and not loop.pipeline
        and token not in {"|", "|&"}
    ):
        loop.group_statuses[-1] = False if token == "&" else command_failed
    if not closing_group:
        if token in {"&&", "||"}:
            loop.conditional = True
        elif token in {";", "&"} or (token == "\n" and loop.segment):
            loop.conditional = False
        return state
    if closing_segment and not loop.pipeline:
        loop.group_statuses[-1] = command_failed
    group_status = loop.group_statuses.pop()
    _, conditional, _ = loop.groups.pop()
    saved_state = loop.scope_stack.pop()
    group_uncertain = (
        state.terminated
        or state.errexit_uncertain
        or group_status is None
        or saved_state.errexit_uncertain
        and group_status is not False
    )
    # Un grupo `{ }` no aísla: sus mutaciones de ámbito persisten.
    if not isolated_group:
        return state
    if next_token in {"|", "|&"}:
        loop.pipeline_seen = True
        loop.pipeline_last_failed = group_status
        if group_status is True:
            loop.pipeline_failed = True
        elif group_status is None:
            loop.pipeline_uncertain = True
        return saved_state
    if (
        group_status is True
        and next_token not in {"&&", "||", "&"}
        and saved_state.errexit
        and not saved_state.errexit_uncertain
        and not conditional
    ):
        return saved_state._replace(terminated=True)
    if (
        group_uncertain
        and next_token not in {"&&", "||", "&"}
        and (saved_state.errexit or saved_state.errexit_uncertain)
        and not conditional
    ):
        loop.uncertain = True
        return saved_state._replace(errexit_uncertain=True, control_flow=True)
    return saved_state


def _finish_pipeline(
    state: _BashState, loop: _Loop, token: str, next_token: str | None
) -> tuple[_BashState, bool, bool | None]:
    if token in {"|", "|&"}:
        loop.pipeline = True
        return state, False, None
    if not loop.pipeline:
        return state, False, None
    suppressed = (
        loop.pipeline_negated
        or state.shell_control
        or token in {"&&", "||", "&"}
        or next_token in {"&&", "||", "&"}
    )
    pipeline_status = (
        loop.pipeline_last_failed
        if not state.pipefail
        else True
        if loop.pipeline_failed
        else None
        if loop.pipeline_uncertain
        else False
    )
    if state.pipefail_uncertain and pipeline_status is not True:
        pipeline_status = (
            True
            if loop.pipeline_last_failed is True
            else None
            if loop.pipeline_failed or loop.pipeline_uncertain
            else False
        )
    if state.errexit and not state.errexit_uncertain:
        if loop.conditional or loop.inherited_conditional():
            state = state._replace(errexit_uncertain=True, control_flow=True)
            loop.uncertain = True
        elif not suppressed:
            if pipeline_status is True:
                state = state._replace(terminated=True)
            elif pipeline_status is None:
                state = state._replace(errexit_uncertain=True, control_flow=True)
                loop.uncertain = True
    loop.pipeline = False
    loop.pipeline_failed = False
    loop.pipeline_last_failed = None
    loop.pipeline_uncertain = False
    loop.pipeline_negated = False
    loop.pipeline_seen = False
    return state, True, pipeline_status


def _verdict(state: _BashState, loop: _Loop) -> _BashAnalysis:
    if state.terminated:
        return _BashAnalysis(None if loop.possible_save else loop.definite_save, state)
    if loop.groups:
        return _BashAnalysis(None, state)
    if loop.definite_save and not loop.uncertain:
        return _BashAnalysis(True, state)
    if loop.definite_non_project and not loop.definite_save and not loop.possible_save:
        return _BashAnalysis(False, state)
    saved = None if loop.possible_save or loop.uncertain or loop.definite_save else False
    return _BashAnalysis(saved, state)


def _bash_analysis(
    command: str,
    *,
    errexit: bool = False,
    lastpipe_uncertain: bool = False,
    pipefail: bool = False,
    pipefail_uncertain: bool = False,
    state: _BashState | None = None,
    depth: int = 0,
) -> _BashAnalysis:
    if state is None:
        state = _initial_bash_state(
            errexit, lastpipe_uncertain, pipefail, pipefail_uncertain
        )
    if depth >= MAX_EVAL_DEPTH:
        return _BashAnalysis(None, _exhausted_state(state))
    tokens = _bash_tokens(command)
    if tokens is None:
        return _BashAnalysis(None, state)
    loop = _Loop()
    token_stream = [*tokens, ";"]
    for index, token in enumerate(token_stream):
        next_token = token_stream[index + 1] if index + 1 < len(token_stream) else None
        closing_group = None
        closing_segment = False
        isolated_group = False
        command_failed: bool | None = None
        if token == "(" or (token == "{" and not loop.segment):
            opened = _open_group(state, loop, token)
            if opened is None:
                return _BashAnalysis(None, state)
            state = opened
            continue
        if token == ")" or (token == "}" and not loop.segment):
            accepted = _accept_group_closer(state, loop, token, next_token)
            if accepted is None:
                return _BashAnalysis(None, state)
            state, isolated_group, closing_segment = accepted
            closing_group = token
            token = ";"
        if token and set(token) <= COMMAND_SEPARATORS:
            if loop.segment:
                state, command_failed = _process_segment(
                    state, loop, token, tokens, depth
                )
            state = _finish_statement(
                state,
                loop,
                token,
                next_token,
                command_failed,
                closing_group,
                closing_segment,
                isolated_group,
            )
            state, completed, status = _finish_pipeline(state, loop, token, next_token)
            if loop.groups and completed:
                loop.group_statuses[-1] = status
            loop.segment = []
            if state.terminated:
                break
        else:
            loop.segment.append(token)
    return _verdict(state, loop)

def _bash_save(
    command: str,
    *,
    errexit: bool = False,
    lastpipe_uncertain: bool = False,
    pipefail: bool = False,
    pipefail_uncertain: bool = False,
) -> bool | None:
    return _bash_analysis(
        command,
        errexit=errexit,
        lastpipe_uncertain=lastpipe_uncertain,
        pipefail=pipefail,
        pipefail_uncertain=pipefail_uncertain,
    ).saved


def _transcript_save(value: object, offset: int | None = None) -> bool | None:
    if not isinstance(value, str) or not value:
        return None
    pending: dict[str, bool | None] = {}
    parsed = False
    uncertain = False
    try:
        with Path(value).expanduser().open("rb") as handle:
            if offset is not None:
                size = os.fstat(handle.fileno()).st_size
                if offset < 0 or offset > size:
                    return None
                if offset == size:
                    return False
                handle.seek(offset)
            for raw in handle:
                if not raw.strip():
                    continue
                try:
                    record = json.loads(raw.decode("utf-8", errors="replace"))
                except ValueError:
                    continue
                if not isinstance(record, dict):
                    continue
                event = record.get("type")
                message = record.get("message")
                if event not in {"assistant", "user"} or not isinstance(message, dict):
                    continue
                content = message.get("content")
                if not isinstance(content, list):
                    continue
                parsed = True
                for block in content:
                    if not isinstance(block, dict):
                        continue
                    if event == "assistant" and block.get("type") == "tool_use":
                        identifier = block.get("id")
                        if not isinstance(identifier, str):
                            uncertain = True
                            continue
                        pending[identifier] = _project_tool_save(
                            block.get("name"), block.get("input")
                        )
                    elif event == "user" and block.get("type") == "tool_result":
                        identifier = block.get("tool_use_id")
                        if not isinstance(identifier, str) or identifier not in pending:
                            uncertain = True
                            continue
                        is_save = pending.pop(identifier)
                        if is_save is None:
                            uncertain = True
                        elif is_save and not block.get("is_error", False):
                            return True
    except (OSError, RuntimeError, ValueError):
        return None
    return None if uncertain or not parsed else False


def _session_transcript_save(
    state_dir: Path, session: str, value: object
) -> bool | None:
    offset_path = state_dir / f"{session}.offset"
    if offset_path.is_symlink():
        return None
    if not offset_path.exists():
        return None
    offset = _read_count(offset_path)
    if offset is None or offset < 0:
        return None
    return _transcript_save(value, offset)


def _transcript_size(value: object) -> int | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return Path(value).expanduser().stat().st_size
    except (OSError, RuntimeError, ValueError):
        return None


def _prune_state(state_dir: Path, session: str, now: float) -> None:
    """Borra los ficheros por sesión de más de 7 días; el de la sesión activa no se toca."""
    try:
        entries = list(state_dir.iterdir())
    except OSError:
        return
    for entry in entries:
        # `baseline` es el del momento de instalar, no de una sesión.
        if entry.name == "baseline" or entry.suffix not in PRUNE_SUFFIXES:
            continue
        # Un resume tardío no debe perder el baseline de la sesión que está empezando.
        if entry.name.startswith(f"{session}."):
            continue
        try:
            if entry.is_symlink() or not entry.is_file():
                continue
            if now - entry.stat().st_mtime > PRUNE_AFTER:
                entry.unlink(missing_ok=True)
        except OSError:
            continue


def _start_session(
    root: Path,
    state_dir: Path,
    session: str,
    transcript: object,
    source: object,
) -> None:
    try:
        if state_dir.is_symlink():
            return
        state_dir.mkdir(parents=True, exist_ok=True)
        _prune_state(state_dir, session, time.time())
        baseline = state_dir / f"{session}.baseline"
        if baseline.is_symlink():
            return
        # Un resume o compact no debe convertir los saves previos en línea base.
        if not baseline.exists():
            baseline.write_text(f"{_saves(root)}\n", encoding="utf-8", newline="\n")
        if source == "compact":
            return
        offset = state_dir / f"{session}.offset"
        if offset.is_symlink():
            return
        size = _transcript_size(transcript)
        if size is None:
            offset.unlink(missing_ok=True)
            return
        offset.write_text(f"{size}\n", encoding="utf-8", newline="\n")
    except OSError:
        return


def _append_log(path: Path, session: str) -> None:
    try:
        if path.is_symlink():
            return
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        flags |= getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(path, flags, 0o666)
        try:
            os.write(descriptor, (session + "\n").encode("utf-8"))
        finally:
            os.close(descriptor)
    except OSError:
        # El log es evidencia del banco, no una condición para empujar.
        pass


def main() -> None:
    try:
        state = json.load(sys.stdin)
    except (OSError, ValueError):
        return
    if not isinstance(state, dict):
        return
    session = state.get("session_id")
    if not isinstance(session, str) or SESSION_ID.fullmatch(session) is None:
        return

    root = Path(__file__).resolve().parents[2]
    state_dir = root / ".cairn-nudge"
    event = state.get("hook_event_name")
    if event == "SessionStart":
        _start_session(
            root, state_dir, session, state.get("transcript_path"), state.get("source")
        )
        return
    if event != "Stop" or state.get("stop_hook_active"):
        return

    marker = state_dir / f"{session}.seen"
    try:
        if state_dir.is_symlink() or marker.is_symlink() or marker.exists():
            return
        saved = _session_transcript_save(
            state_dir, session, state.get("transcript_path")
        )
        session_baseline = state_dir / f"{session}.baseline"
        if session_baseline.is_symlink():
            return
        baseline = _read_count(session_baseline)
        if baseline is None:
            global_baseline = state_dir / "baseline"
            if global_baseline.is_symlink():
                return
            baseline = _read_count(global_baseline)
        if baseline is None:
            baseline = 0
        project_saved = _saves(root) > baseline
        if project_saved and saved is not False:
            return
        state_dir.mkdir(parents=True, exist_ok=True)
        with marker.open("x", encoding="utf-8", newline="\n"):
            pass
    except OSError:
        return

    _append_log(root / ".cairn-nudge.log", session)
    print(json.dumps({"decision": "block", "reason": NUDGE}))


if __name__ == "__main__":
    main()
