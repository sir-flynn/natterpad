# vibekey

Push-to-talk dictation for the [Ulanzi AU05 VibeKey](https://www.ulanzi.com/) on Linux. Hold the mic key and words appear in the focused window. Release it and the whole phrase is reviewed once, retyping only from the first change onwards. A shorter pause becomes a comma, and a longer one ends the sentence with a full stop. A laugh is written out in full instead of shortened to "Ha". Fillers such as "um" and stuttered words are dropped. Names such as scOS and WhatsApp get their proper spelling. Speech is transcribed locally with [faster-whisper](https://github.com/SYSTRAN/faster-whisper). Audio is not sent anywhere.

## Keys

Program these as single keys, with no modifiers, in Ulanzi Studio on Windows or macOS, then sync them to the keypad. Studio does not run on Linux. The keypad emits whatever was last synced.

| Control | Key | Action |
| --- | --- | --- |
| Mic | F13, held | Dictate while held |
| Cancel | F14 | Delete the previous word (Alt+Backspace in a terminal, Ctrl+Backspace in other apps) |
| Confirm | Enter | Passed through |
| Knob press | Backspace | Passed through |
| Knob clockwise | Right | Passed through |
| Knob anticlockwise | Left | Passed through |

The daemon grabs only the keypad, so a normal keyboard is untouched. F13 and F14 are consumed. The other keys are retyped into the focused window.

## Requirements

- Linux with PipeWire
- Python 3.12
- An NVIDIA GPU is the default. Set `VIBEKEY_DEVICE=cpu` to run without one. CPU is much slower.
- [`uv`](https://docs.astral.sh/uv/) installs the pinned dependencies.

The first run downloads the Whisper model `large-v3-turbo` from Hugging Face.

## Install

```bash
uv sync
./install.sh
```

`install.sh` installs the udev rule, writes a user systemd service pointed at this checkout, and starts it. Log in again, or replug the dongle, if the keypad is still root-only.

Run it in the foreground instead:

```bash
./run.sh
```

It logs `dictation ready` once the model is loaded.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `VIBEKEY_MODEL` | `large-v3-turbo` | faster-whisper model name |
| `VIBEKEY_DEVICE` | `cuda` | `cuda` or `cpu` |
| `VIBEKEY_COMPUTE` | `int8_float16` | CTranslate2 compute type |

Add names you say often to `SPELLINGS` in `vibekey/config.py`, then restart the service.

Language is English. On a machine with more than one GPU, set `CUDA_VISIBLE_DEVICES` in the user service. This repo does not pin a device.

Audio is kept in memory and dropped when the mic key is released. `$XDG_RUNTIME_DIR` must be set. The daemon creates `$XDG_RUNTIME_DIR/vibekey` and checks that it is a private directory. It does not store recordings there.

## License

[MIT](LICENSE)
