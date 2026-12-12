"""Bounded, read-only Nginx config parsing. Never executes Nginx or probes a site.

Used to inspect an identified master's on-disk config, not to claim that files
are identical to the config already loaded by its workers.
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Directive:
    name: str
    arguments: tuple[str, ...]
    children: tuple["Directive", ...] | None = None


def tokens(text: str) -> list[tuple[str, bool]]:
    if not isinstance(text, str) or len(text) > 1024 * 1024:
        raise ValueError("BOUNDED_CONFIG_REQUIRED")
    result, word = [], []
    quoted = None
    escaped = False
    comment = False
    started = False

    def flush():
        nonlocal started
        if started:
            result.append(("".join(word), False))
            word.clear()
            started = False

    for char in text:
        if comment:
            if char == "\n":
                comment = False
            continue
        if escaped:
            if char != "\n":
                word.append(char)
            escaped = False
            continue
        if char == "\\":
            escaped = True
            started = True
            continue
        if quoted:
            if char == quoted:
                quoted = None
            else:
                word.append(char)
            continue
        if char in "\"'":
            quoted = char
            started = True
        elif char == "#":
            flush()
            comment = True
        elif char.isspace():
            flush()
        elif char in "{};":
            flush()
            result.append((char, True))
        else:
            word.append(char)
            started = True
        if len(result) > 50000:
            raise ValueError("CONFIG_TOKEN_BUDGET")
    if quoted or escaped:
        raise ValueError("UNTERMINATED_CONFIG_TOKEN")
    flush()
    return result


def parse(text: str) -> tuple[Directive, ...]:
    values = tokens(text)
    cursor, count = 0, 0

    def block(depth, closing):
        nonlocal cursor, count
        if depth > 16:
            raise ValueError("CONFIG_DEPTH_BUDGET")
        result = []
        while cursor < len(values):
            if values[cursor] == ("}", True):
                if not closing:
                    raise ValueError("UNEXPECTED_BLOCK_END")
                cursor += 1
                return tuple(result)
            words = []
            while cursor < len(values) and not values[cursor][1]:
                words.append(values[cursor][0])
                cursor += 1
            if not words or cursor >= len(values):
                raise ValueError("INCOMPLETE_DIRECTIVE")
            terminator = values[cursor][0]
            cursor += 1
            if terminator == "}":
                raise ValueError("DIRECTIVE_TERMINATOR_REQUIRED")
            children = block(depth + 1, True) if terminator == "{" else None
            count += 1
            if count > 10000:
                raise ValueError("CONFIG_DIRECTIVE_BUDGET")
            result.append(Directive(words[0], tuple(words[1:]), children))
        if closing:
            raise ValueError("UNCLOSED_BLOCK")
        return tuple(result)

    return block(0, False)


DOMAIN = re.compile(
    r"(?=.{1,253}\Z)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
    r"[A-Za-z](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\Z"
)


def server_projection(nodes: tuple[Directive, ...]) -> list[dict]:
    """Only direct HTTP server blocks; never export proxy/key/password directives."""
    result = []
    for http in nodes:
        if http.name != "http" or http.children is None:
            continue
        for server in http.children:
            if server.name != "server" or server.children is None:
                continue
            names, listens, public_certificates = [], [], []
            omitted_names = 0
            for item in server.children:
                if item.name == "server_name" and item.children is None:
                    for name in item.arguments:
                        if DOMAIN.fullmatch(name):
                            names.append(name.lower())
                        else:
                            omitted_names += 1
                elif item.name == "listen" and item.children is None:
                    # Listen fields are later validated as addresses/ports before any probe.
                    listens.append(list(item.arguments))
                elif (
                    item.name == "ssl_certificate"
                    and item.children is None
                    and len(item.arguments) == 1
                ):
                    public_certificates.append(item.arguments[0])
            result.append(
                {
                    "serverNames": sorted(set(names)),
                    "unusableNameCount": omitted_names,
                    "listen": listens,
                    "publicCertificatePaths": public_certificates,
                    "verifiedLoadedConfig": False,
                }
            )
    return result


def expand_includes(nodes, current_file, load_include, stack=(), depth=0):
    """Caller enforces real paths, owners and total read budgets in load_include.

    It returns pairs of approved canonical path and bounded text. This function
    follows only explicitly included files, preserves HTTP/stream context and
    refuses cycles; it never scans unrelated config directories.
    """
    if depth > 6 or current_file in stack:
        raise ValueError("INCLUDE_CYCLE_OR_DEPTH_BUDGET")
    stack = (*stack, current_file)
    expanded = []
    for item in nodes:
        if item.name == "include" and item.children is None:
            if len(item.arguments) != 1 or "$" in item.arguments[0]:
                raise ValueError("FIXED_INCLUDE_REQUIRED")
            for path, text in load_include(current_file, item.arguments[0]):
                expanded.extend(
                    expand_includes(parse(text), path, load_include, stack, depth + 1)
                )
        elif item.children is not None:
            # Descending a grammar block does not consume another include depth.
            children = _expand_children(
                item.children, current_file, load_include, stack, depth
            )
            expanded.append(Directive(item.name, item.arguments, children))
        else:
            expanded.append(item)
    return tuple(expanded)


def _expand_children(nodes, current_file, load_include, stack, depth):
    expanded = []
    for item in nodes:
        if item.name == "include" and item.children is None:
            if len(item.arguments) != 1 or "$" in item.arguments[0]:
                raise ValueError("FIXED_INCLUDE_REQUIRED")
            for path, text in load_include(current_file, item.arguments[0]):
                expanded.extend(
                    expand_includes(parse(text), path, load_include, stack, depth + 1)
                )
        elif item.children is not None:
            expanded.append(
                Directive(
                    item.name,
                    item.arguments,
                    _expand_children(
                        item.children, current_file, load_include, stack, depth
                    ),
                )
            )
        else:
            expanded.append(item)
    return tuple(expanded)
