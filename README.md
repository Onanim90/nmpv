# nmpv

Network mpv: OSC control of the mpv player (libmpv) for a theatre media box.

## Requirements

- Python 3.14+
- mpv with libmpv (`pacman -S mpv` on Arch)

## Running from the console

```sh
python -m venv /tmp/nmpv-venv
/tmp/nmpv-venv/bin/pip install .
/tmp/nmpv-venv/bin/nmpv -c config.sample.yml -l logging.sample.yml
```

Or with uv, from the repo: `uv run nmpv -c config.sample.yml -l logging.sample.yml`.

Config paths, in order of priority: `-c` / `-l` arguments, the `NMPV_CONFIG` /
`NMPV_LOGGING_CONFIG` environment variables, `/etc/nmpv/config.yml` /
`/etc/nmpv/logging.yml`. Without a logging config, nmpv logs at INFO level to stderr.

On a headless box with `gpu-context: drm`, only one process can own the screen,
so stop any other player first and run nmpv as the user that has access to
`/dev/dri` and the media:

```sh
sudo systemctl stop mpv.service      # or nmpv.service
sudo -u player /tmp/nmpv-venv/bin/nmpv -c config.sample.yml -l logging.sample.yml
```

`/run/mpv` exists only while the service runs, so for a console run either
comment out `input-ipc-server` in the config or point it to another path.
Stop with Ctrl+C.

Send a test command from another terminal (liblo's `oscsend`, or python-osc):

```sh
oscsend smotrivochko.lan 9000 /mpv/loadfile s theatre/shards/video/guernica.mp4
python -c 'from pythonosc.udp_client import SimpleUDPClient as C; C("smotrivochko.lan", 9000).send_message("/nmpv/fade", ["brightness", -100, 2])'
```

## Running as a service

See `nmpv.sample.service`: the install steps are in its header.

## OSC commands

- `/mpv/<command> args...` — any mpv command allowed by the whitelists,
  e.g. `/mpv/set volume 70`, `/mpv/cycle pause`, `/mpv/stop`.
  `loadfile` works only for files inside `media_root`.
- `/nmpv/fade <property> <target> [seconds]` — smooth change of a numeric property,
  e.g. `/nmpv/fade brightness -100 2` (fade to black).
- `/nmpv/reset` — stop fades, return brightness, volume etc. to their startup values.
  These properties are global in mpv and survive loading the next file.
- `/nmpv/audio <name>` — switch to a named audio output from `player.audio_devices`.

Details are in `src/nmpv/osc/commands.py`.

## MCP server for AI assistants

`tools/nmpv_mcp.py` lets an MCP client (e.g. the Claude desktop app) send OSC
commands to one nmpv instance: only `/mpv/...` and `/nmpv/...` addresses, only to
`NMPV_HOST:NMPV_PORT`. It is a standalone script with inline dependencies, run by uv:

```json
"nmpv": {
  "command": "uv",
  "args": ["run", "--python", "3.14", "C:\\path\\to\\nmpv\\tools\\nmpv_mcp.py"],
  "env": {"NMPV_HOST": "192.168.2.232", "NMPV_PORT": "9000"}
}
```
