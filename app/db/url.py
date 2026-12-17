import re
import string
from urllib.parse import quote_plus

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

SUPPORTED_DATABASE_BACKENDS = frozenset({"sqlite", "postgresql", "mysql", "mariadb"})

_SCHEME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*://")
_UNRESERVED_CHARACTERS = frozenset(string.ascii_letters + string.digits + "-._~")
_SUBDELIMITERS = frozenset("!$&'()*+,;=")
_HEX_DIGITS = frozenset(string.hexdigits)


def _validate_userinfo_component(value: str, label: str) -> None:
    index = 0
    while index < len(value):
        character = value[index]
        if character == "%":
            escape = value[index + 1 : index + 3]
            if len(escape) != 2 or any(char not in _HEX_DIGITS for char in escape):
                raise ValueError(
                    f"DATABASE_URL {label} contains an invalid percent-encoding; "
                    "use %XX for reserved characters"
                )
            index += 3
            continue
        if character not in _UNRESERVED_CHARACTERS and character not in _SUBDELIMITERS:
            raise ValueError(
                f"DATABASE_URL {label} contains unescaped reserved or unsafe "
                f"character {character!r}; percent-encode it"
            )
        index += 1


def _validate_host_port(hostport: str) -> None:
    if not hostport:
        return
    if hostport.startswith("["):
        closing_bracket = hostport.find("]")
        if closing_bracket == -1:
            raise ValueError("DATABASE_URL has an invalid IPv6 host")
        remainder = hostport[closing_bracket + 1 :]
        if remainder and (not remainder.startswith(":") or not remainder[1:].isdigit()):
            raise ValueError("DATABASE_URL has an invalid port")
        return
    if ":" in hostport:
        host, _, port = hostport.rpartition(":")
        if not host or not port.isdigit():
            raise ValueError(
                "DATABASE_URL has an invalid host or port, or an unescaped "
                "reserved character in credentials; percent-encode reserved characters"
            )


def _validate_authority(normalized: str) -> None:
    scheme_match = _SCHEME_PATTERN.match(normalized)
    if scheme_match is None:
        return
    backend = normalized[: scheme_match.end() - 3].split("+", 1)[0].lower()
    remainder = normalized[scheme_match.end() :]
    path_prefix, slash, path_rest = remainder.partition("/")

    if "@" in path_prefix:
        if path_prefix.count("@") > 1:
            raise ValueError(
                "DATABASE_URL credentials contain an unescaped '@'; "
                "percent-encode it as %40"
            )
        userinfo, hostport_with_query = path_prefix.split("@", 1)
        username, separator, password = userinfo.partition(":")
        _validate_userinfo_component(username, "username")
        if separator:
            _validate_userinfo_component(password, "password")
        hostport = re.split(r"[?#]", hostport_with_query, maxsplit=1)[0]
        _validate_host_port(hostport)
    else:
        authority = re.split(r"[?#]", path_prefix, maxsplit=1)[0]
        _validate_host_port(authority)
        if slash and backend != "sqlite":
            first_segment = re.split(r"[/?#]", path_rest, maxsplit=1)[0]
            if "@" in first_segment:
                raise ValueError(
                    "DATABASE_URL contains an unescaped '@' in credentials or "
                    "an ambiguous path; percent-encode it as %40"
                )


def validate_database_url(database_url: str) -> str:
    """Validate and normalize a SQLAlchemy database URL."""
    if not isinstance(database_url, str):
        raise ValueError("DATABASE_URL must be a string")

    normalized = database_url.strip()
    if not normalized:
        raise ValueError("DATABASE_URL must not be empty")

    _validate_authority(normalized)

    try:
        parsed = make_url(normalized)
    except ArgumentError:
        raise ValueError("DATABASE_URL is not a valid SQLAlchemy URL") from None

    backend = parsed.get_backend_name()
    if backend not in SUPPORTED_DATABASE_BACKENDS:
        supported = ", ".join(sorted(SUPPORTED_DATABASE_BACKENDS))
        raise ValueError(
            f"Unsupported database backend '{backend}' in DATABASE_URL. "
            f"Supported backends: {supported}"
        )

    return normalized


def mask_database_url(database_url: str) -> str:
    """Render a database URL with all credentials and query values masked."""
    try:
        parsed = make_url(validate_database_url(database_url))
    except (TypeError, ValueError, ArgumentError):
        return "<invalid database URL>"

    if parsed.query:
        redacted_parameters: list[str] = []
        for key, value in parsed.query.items():
            occurrences = len(value) if isinstance(value, tuple) else 1
            encoded_key = quote_plus(str(key), safe="")
            redacted_parameters.extend(
                f"{encoded_key}=***" for _ in range(occurrences)
            )
        base_url = parsed.set(query={}).render_as_string(hide_password=True)
        return f"{base_url}?{'&'.join(redacted_parameters)}"

    return parsed.render_as_string(hide_password=True)
