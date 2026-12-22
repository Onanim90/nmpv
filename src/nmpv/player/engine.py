"""Player: embedded mpv (libmpv) and controlled access to its commands."""

import logging
from pathlib import Path

import mpv

from nmpv.player.config import MpvConfig, PlayerConfig

log = logging.getLogger(__name__)

# Commands whose first argument is a property name: also checked against the property list.
PROPERTY_COMMANDS: frozenset[str] = frozenset({"set", "add", "multiply", "cycle", "cycle-values"})

LOADFILE_FLAGS: frozenset[str] = frozenset(
    {"replace", "append", "append-play", "insert-next", "insert-next-play",
     "insert-at", "insert-at-play"}
)  # fmt: skip


class AccessDenied(PermissionError):
    pass


def mpv_kv(options: dict[str, str]) -> str:
    """key=value option list for loadfile with %length% escaping."""
    return ",".join(f"{k}=%{len(v.encode())}%{v}" for k, v in options.items())


def parse_kv(text: str) -> dict[str, str]:
    """'a=1,b=2' → {'a': '1', 'b': '2'}. Values with commas are not supported."""
    result: dict[str, str] = {}
    for item in filter(None, (s.strip() for s in text.split(","))):
        key, sep, value = item.partition("=")
        if not sep or not key:
            raise ValueError(f"option without value: {item!r}")
        result[key.strip()] = value.strip()
    return result


def _mpv_arg(value: object) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


class Player:
    def __init__(self, config: PlayerConfig, mpv_config: MpvConfig) -> None:
        self.media_root = config.media_root
        self.allowed_commands = config.commands_whitelist
        self.allowed_properties = config.properties_whitelist
        self.mpv = mpv.MPV(log_handler=self._mpv_log, loglevel="warn", **mpv_config.options())

        @self.mpv.property_observer("eof-reached")
        def _on_eof(_name: str, value: bool | None) -> None:
            if value:
                log.info("end of file: %s", self.mpv.path)

        @self.mpv.property_observer("idle-active")
        def _on_idle(_name: str, value: bool | None) -> None:
            if value:
                log.info("idle, screen is black")

    @staticmethod
    def _mpv_log(level: str, prefix: str, text: str) -> None:
        log.log(
            logging.ERROR if level in ("fatal", "error") else logging.WARNING,
            "mpv[%s]: %s",
            prefix,
            text.rstrip(),
        )

    def _check_property(self, name: str) -> None:
        if self.allowed_properties is not None and name not in self.allowed_properties:
            raise AccessDenied(f"property not allowed: {name}")

    def resolve(self, path_str: str) -> Path:
        """Any path (absolute or relative to media_root) → validated absolute path.

        Symlinks and .. are resolved before the check, so escaping media_root is impossible.
        """
        path = (self.media_root / path_str).resolve()
        if not path.is_relative_to(self.media_root):
            raise ValueError(f"path outside {self.media_root}: {path_str!r}")
        if not path.is_file():
            raise FileNotFoundError(f"file not found: {path}")
        return path

    def safe_loadfile(
        self,
        url: object = None,
        flags: object = "replace",
        index: object = -1,
        options: object = "",
    ) -> None:
        """loadfile with the same arguments as in mpv, but the file must be inside media_root.

        Per-file options are checked against the allowed property list.
        """
        if url is None:
            raise ValueError("loadfile: file path required")
        path = self.resolve(str(url))
        flags = str(flags)
        if flags not in LOADFILE_FLAGS:
            raise ValueError(f"loadfile: unknown flags {flags!r}")
        opts = parse_kv(str(options))
        for key in opts:
            self._check_property(key)
        log.info("loadfile %s %s %s %s", path, flags, index, opts or "")
        self.mpv.command("loadfile", str(path), flags, int(index), mpv_kv(opts))

    def command(self, name: str, *args: object) -> None:
        """Any mpv command, if the whitelists allow it."""
        if self.allowed_commands is not None and name not in self.allowed_commands:
            raise AccessDenied(f"command not allowed: {name}")
        if name == "loadfile":
            self.safe_loadfile(*args)
            return
        if name in PROPERTY_COMMANDS:
            if not args:
                raise ValueError(f"{name}: property name required")
            self._check_property(str(args[0]))
        log.info("%s %s", name, " ".join(map(_mpv_arg, args)))
        self.mpv.command(name, *map(_mpv_arg, args))

    def close(self) -> None:
        self.mpv.terminate()
