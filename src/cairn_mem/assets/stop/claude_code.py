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
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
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
    return _unquote(token).startswith("CAIRN_DIR=")


def _cairn_dir_override(tokens: list[str]) -> bool | None:
    redirected: bool | None = False
    for token in tokens:
        if not _is_cairn_dir_assignment(token):
            continue
        value = _unquote(token).split("=", 1)[1]
        if not value:
            redirected = False
        elif _expands(token) or value in {".", ".."}:
            redirected = None
        else:
            try:
                root = Path(__file__).resolve().parents[2] / ".cairn"
                target = Path(_unquote(value)).expanduser().resolve()
            except (OSError, RuntimeError):
                redirected = None
            else:
                redirected = target != root.resolve()
    return redirected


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


def _save_index(tokens: list[str]) -> int | None:
    if not tokens:
        return None
    index = 0
    name = _command_name(tokens[index])
    if name in {"uv", "pipx"} and len(tokens) > 1 and _unquote(tokens[1]) == "run":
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


def _save_segment(tokens: list[str]) -> bool | None:
    index = _save_index(tokens)
    if index is None or _expands(tokens[index]) or _expands(tokens[index + 1]):
        return None
    personal = _personal_option(tokens[index + 2 :])
    return None if personal is None else not personal


def _errexit_option(tokens: list[str]) -> bool | None:
    if not tokens or _command_name(tokens[0]) != "set":
        return None
    setting = None
    index = 1
    while index < len(tokens):
        option = _unquote(tokens[index])
        if option == "--":
            break
        if option in {"-o", "+o"} and index + 1 < len(tokens):
            if _unquote(tokens[index + 1]) == "errexit":
                setting = option == "-o"
            index += 2
            continue
        if (
            option.startswith(("-", "+"))
            and not option.startswith("--")
            and "e" in option[1:]
        ):
            setting = option.startswith("-")
        index += 1
    return setting


def _nested_shell_command(tokens: list[str]) -> tuple[str | None, bool, bool] | None:
    if not tokens or _command_name(tokens[0]) not in SHELL_COMMANDS:
        return None
    errexit = False
    lastpipe_uncertain = False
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
                elif option in {"-O", "-o"} and (
                    _unquote(value) == "lastpipe" or _expands(value)
                ):
                    lastpipe_uncertain = True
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
    return command_text, errexit, lastpipe_uncertain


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


def _bash_save(
    command: str, *, errexit: bool = False, lastpipe_uncertain: bool = False
) -> bool | None:
    tokens = _bash_tokens(command)
    if tokens is None:
        return None
    directory_changed = False
    conditional = False
    pipeline = False
    control_flow = False
    shell_control = False
    uncertain = False
    definite_save = False
    definite_non_project = False
    possible_save = False
    terminated = False
    root_redirected = False
    scope_uncertain = False
    scope_stack: list[tuple[bool, bool, bool]] = []
    errexit_uncertain = False
    groups: list[tuple[str, bool, bool]] = []
    segment: list[str] = []
    token_stream = [*tokens, ";"]
    for index, token in enumerate(token_stream):
        closing_group = None
        isolated_group = False
        if token == "(" or (token == "{" and not segment):
            if segment:
                return None
            groups.append((token, conditional, token == "(" or pipeline))
            scope_stack.append((root_redirected, scope_uncertain, lastpipe_uncertain))
            conditional = False
            pipeline = False
            segment = []
            continue
        if token == ")" or (token == "}" and not segment):
            if not groups:
                return None
            expected = ")" if groups[-1][0] == "(" else "}"
            if token != expected:
                return None
            closing_group = token
            isolated_group = groups[-1][2] or (
                index + 1 < len(token_stream)
                and token_stream[index + 1] in {"|", "|&", "&"}
            )
            if (
                index + 1 < len(token_stream)
                and token_stream[index + 1] in {"&&", "||"}
            ):
                scope_uncertain = True
            token = ";"
        if token and set(token) <= COMMAND_SEPARATORS:
            if segment:
                while segment and segment[0] == "!":
                    segment = segment[1:]
                assignments, words = _command_parts(segment)
                while words and _command_name(words[0]) in {"builtin", "command"}:
                    words = words[1:]
                    if words and _unquote(words[0]) == "--":
                        words = words[1:]
                name = _command_name(words[0]) if words else ""
                if name == "shopt" and any(
                    _unquote(item) == "lastpipe" or _expands(item)
                    for item in words[1:]
                ):
                    lastpipe_uncertain = True
                persistent_tokens: list[str] = []
                if name in {"export", "readonly"} or name in {"declare", "typeset"} and any(
                    _unquote(item) in {"-x", "--export"} for item in words[1:]
                ):
                    persistent_tokens = words[1:]
                elif not words:
                    persistent_tokens = assignments
                redirected = _cairn_dir_override(persistent_tokens)
                unconditional = (
                    not conditional
                    and not pipeline
                    and not any(value for _, value, _ in groups)
                    and token not in {"&&", "||", "|", "|&", "&"}
                )
                persistent_scope = not pipeline and token not in {"|", "|&", "&"}
                if (
                    any(_is_cairn_dir_assignment(token) for token in persistent_tokens)
                    and persistent_scope
                ):
                    root_redirected = redirected is True if unconditional else root_redirected
                    scope_uncertain = redirected is None if unconditional else True
                if name == "unset" and "CAIRN_DIR" in words[1:] and persistent_scope:
                    root_redirected = False if unconditional else root_redirected
                    scope_uncertain = True
                local_redirected = _cairn_dir_override(assignments) if words else False
                local_scope_uncertain = (
                    bool(words)
                    and any(_is_cairn_dir_assignment(token) for token in assignments)
                    and local_redirected is None
                )
                setting = _errexit_option(words)
                if name == "set" and setting is not None:
                    if unconditional:
                        errexit = setting
                        errexit_uncertain = False
                    else:
                        errexit_uncertain = True
                        uncertain = True
                        control_flow = True
                    if setting:
                        uncertain = True
                        control_flow = True
                if name in {"exit", "logout"} and unconditional:
                    terminated = True
                elif name in {"cd", "pushd", "popd"}:
                    directory_changed = True
                elif (
                    name == "false"
                    and errexit
                    and not errexit_uncertain
                    and unconditional
                    and not shell_control
                ):
                    terminated = True
                elif (
                    words
                    and errexit
                    and not errexit_uncertain
                    and unconditional
                    and not shell_control
                    and name != "set"
                    and _save_index(words) is None
                ):
                    errexit_uncertain = True
                    uncertain = True
                    control_flow = True
                elif name in SHELL_CONTROL_WORDS:
                    uncertain = True
                    control_flow = True
                    shell_control = shell_control or name not in {
                        "exec",
                        "exit",
                        "logout",
                        "return",
                        "time",
                    }
                    if _save_index(words[1:]) is not None:
                        possible_save = True
                elif words and _expands(words[0]):
                    uncertain = True
                    if _save_index(words) is not None:
                        possible_save = True
                elif words:
                    nested_command = _nested_shell_command(words)
                    if nested_command is not None:
                        nested_text, nested_errexit, nested_lastpipe = nested_command
                        if nested_text is None:
                            saved = (
                                None
                                if any(
                                    item in {"|", "|&", "<", "<&", "<>"}
                                    for item in tokens
                                )
                                else False
                            )
                        else:
                            saved = _bash_save(
                                nested_text,
                                errexit=nested_errexit,
                                lastpipe_uncertain=nested_lastpipe,
                            )
                    elif name == "eval":
                        if errexit_uncertain or any(
                            _expands(item) for item in words[1:]
                        ):
                            saved = None
                        else:
                            saved = _bash_save(
                                " ".join(_unquote(item) for item in words[1:]),
                                errexit=errexit,
                            )
                    else:
                        saved = _save_segment(words)
                    substitution_save = _substitution_may_save(words)
                    if words and any(
                        _is_cairn_dir_assignment(token) for token in assignments
                    ):
                        effective_redirected = local_redirected
                        effective_scope_uncertain = (
                            local_scope_uncertain or lastpipe_uncertain
                        )
                    else:
                        effective_redirected = root_redirected
                        effective_scope_uncertain = scope_uncertain or lastpipe_uncertain
                    if saved is not False and effective_scope_uncertain:
                        saved = None
                    elif saved is True and effective_redirected or saved is None and effective_redirected and not substitution_save:
                        saved = False
                    if substitution_save:
                        uncertain = True
                        possible_save = True
                    if saved is None and (
                        nested_command is not None
                        or name == "eval"
                        or _save_index(words) is not None
                        or effective_scope_uncertain
                    ):
                        uncertain = True
                        possible_save = True
                    if saved is False:
                        definite_non_project = True
                    elif saved is True:
                        inherited_conditional = any(value for _, value, _ in groups)
                        if (
                            control_flow
                            or directory_changed
                            or conditional
                            or inherited_conditional
                        ):
                            possible_save = True
                        else:
                            definite_save = True
            if closing_group:
                _, conditional, _ = groups.pop()
                saved_root, saved_uncertainty, saved_lastpipe = scope_stack.pop()
                if isolated_group:
                    root_redirected = saved_root
                    scope_uncertain = saved_uncertainty
                    lastpipe_uncertain = saved_lastpipe
                pipeline = False
            elif token in {"&&", "||"}:
                conditional = True
            elif token in {";", "&"} or (token == "\n" and segment):
                conditional = False
                pipeline = False
            if token in {"|", "|&"}:
                pipeline = True
            segment = []
            if terminated:
                break
        else:
            segment.append(token)
    if terminated:
        return None if possible_save else definite_save
    if groups:
        return None
    if definite_save and not uncertain:
        return True
    if definite_non_project and not definite_save and not possible_save:
        return False
    return None if possible_save or uncertain or definite_save else False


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
