"""OSC commands: address /mpv/<command> → mpv command with the same arguments.

    /mpv/loadfile shards/video/x.mp4              (relative to media_root)
    /mpv/loadfile /srv/video/shards/video/x.mp4   (or absolute inside it)
    /mpv/loadfile shards/video/x.mp4 replace -1 keep-open=no,pause=no
    /mpv/set volume 70
    /mpv/cycle pause
    /mpv/seek 30 absolute
    /mpv/stop

Command reference: man mpv (List of Input Commands section). Only commands and
properties from the whitelists are allowed; loadfile works only inside media_root.
"""

import logging

from pythonosc.dispatcher import Dispatcher

from nmpv.player import Player

logger = logging.getLogger(__name__)

PREFIX = "/mpv/"


def build_dispatcher(player: Player) -> Dispatcher:
    def handle(addr: str, *args: object) -> None:
        name = addr.removeprefix(PREFIX)
        try:
            player.command(name, *args)
        except (ValueError, FileNotFoundError, PermissionError) as e:
            logger.warning("%s %s: %s", addr, args, e)
        except Exception:
            logger.exception("error in %s %s", addr, args)

    d = Dispatcher()
    d.map(PREFIX + "*", handle)
    d.set_default_handler(lambda addr, *a: logger.warning("unknown address %s %s", addr, a))
    return d
