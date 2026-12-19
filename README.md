<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.svg">
  <img src="docs/images/hero-light.svg" width="830" alt="VibeKey Linux Dictation: offline push-to-talk voice typing. A drawing of a small keypad with its mic key held, sending speech into a text window that reads: Words appear here as you speak.">
</picture>
</p>

# VibeKey Linux Dictation

**Offline push-to-talk voice typing for Linux, using the [Ulanzi Vibe Key (AU05)](https://www.ulanzi.com/products/ulanzi-au05-vibe-key-ai-voice-input-keypad-i018) keypad and Whisper speech-to-text.**

Hold the mic key and talk. Words appear in the focused window as you speak, whether that is a terminal, a code editor, a browser or a chat with an AI assistant. Release the key and the phrase is checked once more, with only the changed ending retyped. Speech is transcribed on your own computer with [faster-whisper](https://github.com/SYSTRAN/faster-whisper), so your audio never leaves it.

<p>
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/demo-still.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/demo-dark.svg">
  <img src="docs/images/demo-light.svg" width="830" alt="Animated illustration of push-to-talk dictation on Linux. While the mic key is held, the spoken words Move lunch to, um, Friday then tell Sam are typed live without the um. On release, only the ending is retyped, giving: Move lunch to Friday, then tell Sam.">
</picture>
</p>

*An illustration, not a screen recording. Timing is simplified.*

## Features

- **Types into the focused window.** Text arrives through a virtual keyboard, so apps need no plugin.
- **Punctuates from your pauses.** A short pause becomes a comma and a longer one a full stop.
- **Tidies as you talk.** Fillers such as "um" and stuttered words are dropped.
- **Spells your names properly.** List names such as WhatsApp once and they are always written that way.
- **Leaves your other keyboards alone.** Only the keypad is captured.

## Requirements

- The Ulanzi Vibe Key AU05 (USB ID `fff1:00dd`) with its USB dongle. Other keypads and microphones are not supported.
- Linux with systemd and PipeWire (`pw-record` and `pw-cli`). Developed on Ubuntu 26.04 with GNOME on Wayland; other setups are untested.
- **A UK (GB) keyboard layout.** With another layout, some symbols come out wrong.
- An NVIDIA GPU with about 1.3 GB of free memory. It can run on the [CPU](#configuration), but much more slowly.
- About 4.5 GB of disk space for the dependencies and the speech model.
- [uv](https://docs.astral.sh/uv/), which also provides Python 3.12.
- Optional: the system packages `python3-gi` and `gir1.2-atspi-2.0` (Ubuntu names), so the Cancel key can tell terminals from other apps.

Dictation is in English only.

## Set up the Ulanzi Vibe Key

Ulanzi Studio runs on Windows and macOS, not Linux, so do this step there once. Program each control as a single key with no modifiers, then sync it to the keypad.

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/keypad-dark.svg">
  <img src="docs/images/keypad-light.svg" width="830" alt="Labelled diagram of the Ulanzi Vibe Key AU05 controls, top to bottom. Knob: turn to move the cursor left or right, press for Backspace. Mic: hold to dictate. Confirm: presses Enter. Cancel: deletes the previous word.">
</picture>
</p>

| Control | Program as | What it does |
| --- | --- | --- |
| Mic | F13 | Dictates while held |
| Cancel | F14 | Deletes the previous word |
| Confirm | Enter | Enter |
| Knob press | Backspace | Backspace |
| Knob clockwise | Right | Moves the cursor right |
| Knob anticlockwise | Left | Moves the cursor left |

Only F13 and F14 are special. Any other key you program is passed through unchanged.

## Install on Linux

```bash
git clone https://github.com/sir-flynn/vibekey-linux-dictation.git
cd vibekey-linux-dictation
uv sync --locked
./install.sh
```

`install.sh` asks for your password to add a udev rule, then installs and starts a user service. The service runs from this folder, so run `./install.sh` again if you move it.

The first start downloads the speech model (about 1.6 GB) from Hugging Face. Watch the log until it says `dictation ready`:

```bash
journalctl --user -u vibekey -f
```

## Your stats

```bash
vibekey stats           # words, time saved, streaks and more
vibekey stats --wpm 60  # set your typing speed, remembered from then on
vibekey stats --json    # the saved counts, for scripts
vibekey stats --reset   # delete them
```

Only counts are kept, such as words per day and which hours you dictate in. What you said is never saved. They stay on your computer, in `~/.local/state/vibekey/stats.json`. Set `VIBEKEY_STATS=0` to turn them off.

If the command isn't found, add `~/.local/bin` to your `PATH`.

## Configuration

**Names:** add them to `SPELLINGS` in `vibekey/config.py`.

**Model and device:** run `systemctl --user edit vibekey` and set any of these variables:

| Variable | Default | Meaning |
| --- | --- | --- |
| `VIBEKEY_MODEL` | pinned `large-v3-turbo` | faster-whisper model name or Hugging Face repo |
| `VIBEKEY_DEVICE` | `cuda` | `cuda` or `cpu` |
| `VIBEKEY_COMPUTE` | `int8_float16` | CTranslate2 compute type |
| `VIBEKEY_STATS` | `1` | `0` stops counting usage |
| `CUDA_VISIBLE_DEVICES` | not set | Which GPU to use, if you have several |

For example, to run on the CPU:

```ini
[Service]
Environment=VIBEKEY_DEVICE=cpu VIBEKEY_COMPUTE=int8
```

Restart to apply any change:

```bash
systemctl --user restart vibekey
```

## Troubleshooting

- **Keys do nothing:** replug the dongle, or log out and back in, so the new permissions apply.
- **`AU05 microphone not present` in the log:** check that the dongle's microphone appears in your sound settings.
- **Cancel doesn't delete a word:** it sends Alt+Backspace to terminals and Ctrl+Backspace to other apps. If your terminal isn't recognised, add its name to `_TERMINALS` in `vibekey/focus.py`.

## FAQ

### Does the Ulanzi Vibe Key work on Linux?

Yes. Linux sees it as a USB keyboard and microphone. This project adds hold-to-talk dictation. You still need Windows or macOS once, to [set up the keys](#set-up-the-ulanzi-vibe-key).

### Does it work offline?

Yes, once the speech model has downloaded. There is no account, API key or subscription.

### Does it work on Wayland?

Yes, it was developed on GNOME with Wayland. It types through a kernel-level virtual keyboard (uinput) and doesn't rely on X11.

### Can I dictate to Claude Code, ChatGPT or my code editor?

Yes. It types like a normal keyboard, so it works wherever you can type.

### Can I use it without an NVIDIA GPU?

Yes, on the [CPU](#configuration), but words appear much more slowly. AMD and Intel GPUs are not supported.

### Can I use another microphone or keypad?

Not at the moment. It looks for the AU05 specifically.

## Privacy and security

- Audio is held in memory while a phrase is transcribed and is never saved to a file. The microphone closes a quarter of a second after you release the key, or after 10 minutes if a key sticks.
- [Usage stats](#your-stats) are numbers only, and are never sent anywhere.
- The network is used only to download the speech model from Hugging Face. The default model is pinned to one version.
- If you switch to another window mid-phrase, typing pauses and nothing goes into the other window. Come back within a minute of releasing the key and the missing words are typed. The final correction then happens only in terminals, because clicking back into other apps can move the cursor. Starting a new phrase in another window drops the rest of the old one.
- If you use the keypad, keyboard or mouse just before the final correction, for example by pressing Enter early, the correction is skipped and your text stays as it was typed, plus a space. For the keyboard and mouse this needs GNOME, which tells vibekey when they were last used but not what was pressed.
- It can't tell if you press Enter, move the cursor or change browser tabs while you are still talking or while the correction is being typed, so the correction could then edit the wrong text.
- Window switching is noticed only in apps that report focus through the desktop's accessibility service.
- The udev rule lets programs run by the logged-in user read the keypad and create virtual keyboards. Any of that user's programs could then send keystrokes.

Please report security problems [privately](SECURITY.md).

## Uninstall

```bash
systemctl --user disable --now vibekey
rm -r ~/.config/systemd/user/vibekey.service*
rm ~/.local/bin/vibekey
rm -r ~/.local/state/vibekey  # your stats
sudo rm /etc/udev/rules.d/70-vibekey.rules
```

Then delete this folder and restart the computer, which removes the remaining keypad permission. The speech model is in `~/.cache/huggingface/hub`.

## Development

```bash
./run.sh                                  # run in the foreground (stop the service first)
uv run python -m unittest discover tests  # run the tests
```

Issues and pull requests are welcome. [IDEAS.md](IDEAS.md) lists things worth trying.

## License

[MIT](LICENSE). This is an independent project, not affiliated with Ulanzi.
