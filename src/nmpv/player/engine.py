"""Player: embedded mpv (libmpv) and controlled access to its commands."""

import logging
import threading
import time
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

FADE_RATE = 30  # property updates per second during a fade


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
        self._fades: dict[str, threading.Event] = {}
        self._fades_lock = threading.Lock()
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
        url: str | None = None,
        flags: str = "replace",
        index: int | str = -1,
        options: str = "",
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

    def fade(self, name: str, target: float | str, duration: float | str = 1.0) -> None:
        """Smoothly change a numeric property to target over duration seconds.

        Runs in a background thread. A new fade of the same property cancels the running one.
        """
        name = str(name)
        self._check_property(name)
        target_f = float(target)
        duration_f = float(duration)
        if duration_f < 0:
            raise ValueError(f"fade: negative duration {duration_f}")
        start = self.mpv[name]
        if isinstance(start, bool) or not isinstance(start, int | float):
            raise ValueError(f"fade: property is not numeric: {name} = {start!r}")
        integer = isinstance(start, int)

        cancel = threading.Event()
        with self._fades_lock:
            if running := self._fades.get(name):
                running.set()
            self._fades[name] = cancel
        log.info("fade %s %s -> %s in %ss", name, start, target_f, duration_f)
        threading.Thread(
            target=self._run_fade,
            args=(name, float(start), target_f, duration_f, integer, cancel),
            name=f"fade-{name}",
            daemon=True,
        ).start()

    def _run_fade(
        self,
        name: str,
        start: float,
        target: float,
        duration: float,
        integer: bool,
        cancel: threading.Event,
    ) -> None:
        def put(value: float) -> None:
            self.mpv.command("set", name, str(round(value)) if integer else f"{value:.6g}")

        try:
            t0 = time.monotonic()
            while duration > 0 and not cancel.wait(1 / FADE_RATE):
                progress = (time.monotonic() - t0) / duration
                if progress >= 1:
                    break
                put(start + (target - start) * progress)
            if not cancel.is_set():
                put(target)
                log.info("fade %s done: %s", name, target)
        except Exception:
            log.exception("fade %s failed", name)
        finally:
            with self._fades_lock:
                if self._fades.get(name) is cancel:
                    del self._fades[name]

    def close(self) -> None:
        with self._fades_lock:
            for cancel in self._fades.values():
                cancel.set()
        self.mpv.terminate()
