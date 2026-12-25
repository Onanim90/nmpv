"""Entry point: reads the configs, starts the player and the OSC server."""

import argparse
import logging
import logging.config
import os
import signal
import sys
import threading
from pathlib import Path

import yaml

from nmpv.config import DEFAULT_CONFIG_PATH, load_config
from nmpv.osc import create_server
from nmpv.player import Player

log = logging.getLogger(__name__)

DEFAULT_LOGGING_CONFIG_PATH = "/etc/nmpv/logging.yml"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="nmpv", description="Network mpv: OSC control of mpv")
    p.add_argument(
        "-c",
        "--config",
        type=Path,
        help=f"path to config.yml (otherwise NMPV_CONFIG, otherwise {DEFAULT_CONFIG_PATH})",
    )
    p.add_argument(
        "-l",
        "--logging-config",
        type=Path,
        help=(
            "logging.yml with dictConfig "
            f"(otherwise NMPV_LOGGING_CONFIG, otherwise {DEFAULT_LOGGING_CONFIG_PATH})"
        ),
    )
    return p.parse_args(argv)


def pick_path(cli: Path | None, env_name: str, default: str) -> tuple[Path, str]:
    """Config path and where it came from: argument > environment variable > default."""
    if cli is not None:
        return cli.absolute(), "command-line argument"
    if value := os.environ.get(env_name):
        return Path(value).absolute(), f"environment variable {env_name}"
    return Path(default), "default path"


def setup_logging(path: Path, source: str) -> None:
    """dictConfig from YAML on top of the startup logging from nmpv/__init__.py.

    If the file is missing, the startup setup stays, but with the INFO level.
    """
    if not path.exists():
        logging.getLogger().setLevel(logging.INFO)
        log.warning("logging config %s (%s) not found, using default logging", path, source)
        return
    with path.open(encoding="utf-8") as f:
        logging.config.dictConfig(yaml.safe_load(f))
    log.info("logging config: %s (%s)", path, source)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging_path, logging_source = pick_path(
        args.logging_config, "NMPV_LOGGING_CONFIG", DEFAULT_LOGGING_CONFIG_PATH
    )
    config_path, config_source = pick_path(args.config, "NMPV_CONFIG", DEFAULT_CONFIG_PATH)

    try:
        setup_logging(logging_path, logging_source)
    except (OSError, ValueError, TypeError, yaml.YAMLError) as e:
        print(
            f"nmpv: invalid logging config {logging_path} ({logging_source}): {e}", file=sys.stderr
        )
        return 2
    try:
        cfg = load_config(config_path)
    except (OSError, ValueError, yaml.YAMLError) as e:
        log.error("invalid config %s (%s): %s", config_path, config_source, e)
        return 2
    log.info("config: %s (%s)", config_path, config_source)

    if cfg.player.commands_whitelist is None:
        log.warning("mpv command filter disabled (allowed_commands: all)")
    if cfg.player.properties_whitelist is None:
        log.warning("mpv property filter disabled (allowed_properties: all)")
    if cfg.player.media_root == Path("/"):
        log.warning("media_root is /: loadfile can open any file readable by the service")
    log.info("media root: %s", cfg.player.media_root)

    # systemd stops the service with SIGTERM — turn it into a normal exit
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    player = Player(cfg.player, cfg.mpv)
    server = create_server(cfg.osc, player)

    # If mpv dies, stop serving and exit with an error, so systemd restarts the service.
    core_died = threading.Event()

    def on_core_shutdown() -> None:
        core_died.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    player.on_core_shutdown = on_core_shutdown
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        player.close()
        log.info("stopped")
    return 1 if core_died.is_set() else 0


if __name__ == "__main__":
    sys.exit(main())
