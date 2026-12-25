"""Player and mpv settings, default whitelists."""

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Default whitelists.
# Some mpv commands can perform arbitrary actions on the machine, for example:
#   run, subprocess, load-script — start programs;
#   screenshot-to-file, log-file, stream-record — write files;
#   loadlist, sub-add — load files bypassing media_root.
# loadfile is allowed because it always goes through Player.safe_loadfile.
DEFAULT_ALLOWED_COMMANDS: frozenset[str] = frozenset(
    {
        "loadfile",
        "stop",
        "seek",
        "revert-seek",
        "frame-step",
        "frame-back-step",
        "set",
        "add",
        "multiply",
        "cycle",
        "cycle-values",
        "playlist-next",
        "playlist-prev",
        "playlist-clear",
        "sub-seek",
        "sub-step",
    }
)
DEFAULT_ALLOWED_PROPERTIES: frozenset[str] = frozenset(
    {
        "pause",
        "speed",
        "time-pos",
        "percent-pos",
        "chapter",
        "start",
        "end",
        "keep-open",
        "loop-file",
        "loop-playlist",
        "volume",
        "mute",
        "aid",
        "audio-delay",
        "sid",
        "sub-visibility",
        "sub-delay",
        "panscan",
        "video-zoom",
        "video-pan-x",
        "video-pan-y",
        "video-crop",
        "video-aspect-override",
        "brightness",
        "contrast",
        "gamma",
        "saturation",
    }
)

ALL = "all"
# In the config: a list of names or "all" (no filtering)
type WhitelistSetting = frozenset[str] | Literal["all"]
# In the code: a set of names or None (filter disabled)
type Whitelist = frozenset[str] | None


class PlayerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    media_root: Path = Path("/srv/video")
    allowed_commands: WhitelistSetting = DEFAULT_ALLOWED_COMMANDS
    allowed_properties: WhitelistSetting = DEFAULT_ALLOWED_PROPERTIES
    # Named audio outputs for /nmpv/audio <name>: name → mpv audio-device.
    # audio-device itself is not in the property whitelist: arbitrary ALSA device
    # strings can do more than play sound (e.g. the "file" plugin writes files).
    audio_devices: dict[str, str] = {}

    @field_validator("allowed_commands", "allowed_properties", mode="before")
    @classmethod
    def _all_any_case(cls, v: object) -> object:
        # "all" is case-insensitive; names in lists are left as is — mpv names are case-sensitive
        return v.lower() if isinstance(v, str) else v

    @field_validator("media_root")
    @classmethod
    def _resolve(cls, v: Path) -> Path:
        return v.resolve()

    @property
    def commands_whitelist(self) -> Whitelist:
        return None if self.allowed_commands == ALL else self.allowed_commands

    @property
    def properties_whitelist(self) -> Whitelist:
        return None if self.allowed_properties == ALL else self.allowed_properties


class MpvConfig(BaseModel):
    """mpv options as in man mpv (dash-separated names), passed to libmpv unchanged.

    Only the required options are declared: nmpv does not work without them, so
    they cannot be disabled. Any other options are accepted as is.
    """

    model_config = ConfigDict(extra="allow", frozen=True, populate_by_name=True)

    idle: Literal[True] = True  # stay alive with no file loaded
    force_window: Literal[True] = Field(True, alias="force-window")  # keep the screen

    def options(self) -> dict[str, Any]:
        """All options for libmpv, with dash-separated names."""
        return self.model_dump(by_alias=True)
