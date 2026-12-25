"""OSC commands.

/mpv/<command> → mpv command with the same arguments:

    /mpv/loadfile shards/video/x.mp4              (relative to media_root)
    /mpv/loadfile /srv/video/shards/video/x.mp4   (or absolute inside it)
    /mpv/loadfile shards/video/x.mp4 replace -1 keep-open=no,pause=no
    /mpv/set volume 70
    /mpv/cycle pause
    /mpv/seek 30 absolute
    /mpv/stop

Command reference: man mpv (List of Input Commands section). Only commands and
properties from the whitelists are allowed; loadfile works only inside media_root.

/nmpv/<command> → commands of nmpv itself:

    /nmpv/fade <property> <target> [seconds]    smooth change of a numeric property
    /nmpv/fade brightness -100 2                fade to black in 2 s
    /nmpv/fade brightness 0 1.5                 and back
    /nmpv/fade volume 0 2                       fade the sound out
    /nmpv/reset                                 stop fades, picture and sound back to startup values
    /nmpv/audio rode                            switch to a named audio output from the config

fade is limited by the property whitelist; a new fade of the same property
cancels the running one.
brightness, volume etc. are global in mpv and survive loading the next file:
send /nmpv/reset before a new cue if a fade could have changed them.
"""

import logging
from collections.abc import Callable

from pythonosc.dispatcher import Dispatcher

from nmpv.player import Player

logger = logging.getLogger(__name__)

MPV_PREFIX = "/mpv/"
NMPV_PREFIX = "/nmpv/"


def build_dispatcher(player: Player) -> Dispatcher:
    nmpv_commands: dict[str, Callable[..., None]] = {
        "fade": player.fade,
        "reset": player.reset,
        "audio": player.audio,
    }

    def run(addr: str, args: tuple[object, ...], call: Callable[[], None]) -> None:
        try:
            call()
        except (ValueError, TypeError, FileNotFoundError, PermissionError) as e:
            logger.warning("%s %s: %s", addr, args, e)
        except Exception:
            logger.exception("error in %s %s", addr, args)

    def handle_mpv(addr: str, *args: object) -> None:
        run(addr, args, lambda: player.command(addr.removeprefix(MPV_PREFIX), *args))

    def handle_nmpv(addr: str, *args: object) -> None:
        command = nmpv_commands.get(addr.removeprefix(NMPV_PREFIX))
        if command is None:
            logger.warning("unknown nmpv command %s %s", addr, args)
            return
        run(addr, args, lambda: command(*args))

    d = Dispatcher()
    d.map(MPV_PREFIX + "*", handle_mpv)
    d.map(NMPV_PREFIX + "*", handle_nmpv)
    d.set_default_handler(lambda addr, *a: logger.warning("unknown address %s %s", addr, a))
    return d
