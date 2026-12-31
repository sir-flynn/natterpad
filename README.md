<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.svg">
  <img src="docs/images/hero-light.svg" width="830" alt="Natterpad: offline push-to-talk dictation on Linux, Windows and Mac, with your own microphone and a key you choose, or the Ulanzi Vibe Key AU05. A drawing of that keypad with its mic key held, sending speech into a text window that reads: Words appear here as you speak. A green natterjack toad with a puffed-up throat looks over the top of the window.">
</picture>
</p>

# Natterpad: offline dictation with your own microphone or the Ulanzi Vibe Key (AU05)

**Free, open-source, push-to-talk voice typing for Linux, [Windows](#install-on-windows) and [Mac](#install-on-a-mac). Hold a key, talk, and your words are typed into whatever window you are using.**

Use your own microphone and a key you choose, or the [Ulanzi Vibe Key AU05](https://www.ulanzi.com/products/ulanzi-au05-vibe-key-ai-voice-input-keypad-i018), a small keypad with a microphone:

- **No Vibe Key?** [Start with your own microphone](#start-without-a-vibe-key).
- **Have a Vibe Key?** [Set up its keys](#set-up-the-ulanzi-vibe-key) first.

Speech is turned into text on your own computer with [faster-whisper](https://github.com/SYSTRAN/faster-whisper), so your voice never leaves it. There is no account, API key or subscription.

Natterpad is an independent project, not affiliated with or endorsed by Ulanzi.

[![Watch the Natterpad demo](https://img.youtube.com/vi/q_KQPLMfnRg/maxresdefault.jpg)](https://youtu.be/q_KQPLMfnRg)

[Watch the official demo on YouTube](https://youtu.be/q_KQPLMfnRg)

[Many AI agents](#working-with-many-ai-agents) · [Features](#features) · [Time saved](#how-much-time-can-dictation-save) · [Whispering](#can-i-dictate-by-whispering) · [Requirements](#requirements) · [Without a Vibe Key](#start-without-a-vibe-key) · [Vibe Key setup](#set-up-the-ulanzi-vibe-key) · [Linux](#install-on-linux) · [Windows](#install-on-windows) · [Mac](#install-on-a-mac) · [Settings](#settings) · [Stats](#your-stats) · [Mind](#your-mind) · [Troubleshooting](#troubleshooting) · [FAQ](#faq) · [Privacy](#privacy-and-security)

Use it in a terminal, a code editor, a browser or a chat with an AI assistant. Your words appear in [a small box](#the-pop-up) while you hold the key. Let go and the phrase is checked once more, then typed. If you would rather have the words typed as you talk, choose [live typing](#live-typing), which is how it works on a Mac.

<p>
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/demo-still.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/demo-dark.svg">
  <img src="docs/images/demo-light.svg" width="830" alt="Animated illustration of push-to-talk dictation with live typing. While the mic key is held, the spoken words Move lunch to, um, Friday then tell Sam are typed live without the um. On release, only the ending is retyped, giving: Move lunch to Friday, then tell Sam.">
</picture>
</p>

*An illustration of [live typing](#live-typing), not a screen recording. Timing is simplified. The pop-up shows the words first, and types them when you let go.*

## Working with many AI agents

> Dictating with Natterpad has made it easier for me to work with many agents, like 10 to 20 at the same time. I can just speak, get the thoughts off my mind directly, and have them acted on.
>
> *Flynn, who makes Natterpad*

You can dictate in Claude, ChatGPT and Grok too, but each has its own button to find and its own way of doing it. Natterpad is one key that works the same in all of them, and in your other apps as well.

Go to an agent's window, hold your talk key and say what it should do. When your words are there, press Enter, or Confirm on the Vibe Key, and go to the next one. If you leave too early, [the words wait up to a minute](#privacy-and-security) for you to come back. That needs a window for each agent: tabs and panes of one window aren't told apart, so wait there until your words are typed. With [live typing](#live-typing), always wait, as starting a phrase in another window drops what is left of the last one.

## Features

**Typing**

- **A pop-up first.** [The pop-up](#the-pop-up) shows your words, highlights what it corrected, and then types them once. It is solid while you talk and see-through afterwards. As the words are typed they fade out of it, and it closes when they are done.
- **Or live typing.** With [live typing](#live-typing), words arrive in the window as you speak. Either way they are typed as if on a keyboard, so apps need no plugin.
- **No waiting between phrases.** In the pop-up, new phrases stack up and are typed in order.
- **Stays with your window.** A phrase goes to the window you started it in. If you switch away, it [waits for you to come back](#privacy-and-security).
- **Leaves your clipboard alone.** It is never used.

**Keys**

- **Your own microphone or the Vibe Key.** Hold [a key you choose](#start-without-a-vibe-key) on your keyboard, or the mic key of the [Ulanzi Vibe Key](#set-up-the-ulanzi-vibe-key). You can use both.
- **Confirm can be early.** Press it before the words have arrived, and Enter is sent after them.
- **Cancel takes back the last word,** and an Enter that is still waiting.

**Emails**

- **Lays out an email.** In an email program, or Gmail or Outlook in a browser, [the greeting and the sign-off](#emails) go on lines of their own.

**Words**

- **Hears whispering.** Hold the microphone close and [whisper](#can-i-dictate-by-whispering).
- **Punctuates from your pauses.** A short pause becomes a comma and a longer one a full stop. With correction on, a sentence gets a question mark if its words ask something, as in "Can you…", or if your voice clearly rises at the end. It gets an exclamation mark if you sound higher and louder than you usually do, once it has heard a few sentences. It remembers that after a restart.
- **Tidies as you talk.** Fillers such as "um" and stuttered words are dropped. What people usually mean to say twice stays, such as "hello, hello" or "very, very good", and you can [add your own](#keep-what-you-say-twice).
- **Writes British or American English.** [British spelling](#which-languages-can-i-dictate-in) is the default, and American is one click away.
- **Writes times as times.** Say "tomorrow at eighteen forty-nine" and you get 18:49. That needs a day before "at", an event such as a meeting or a train, or "p.m." after the time. Any other number is meant to stay as it was heard, as it could be a year or a price. To turn this off, run `natterpad settings set times off`.
- **Spells your names properly.** List names such as WhatsApp once and they are always written that way. You can also say [how a name is misheard](#teach-it-your-project-names), or let your AI agent suggest it.
- **Writes to each person your way.** On Linux with GNOME, a [writing style](#writing-styles) can leave out the last full stop in a chat app, or end a message to Mum with xx.

**Everyday use**

- **Works offline,** once the speech model has downloaded.
- **Shows the Vibe Key's battery.** The icon in the pop-up has a lightning bolt while it charges, and says about how long that will take. There is [a warning](#battery) when it is low, and the toad's eyes are crossed out.
- **Knows your screen.** With several screens on GNOME, the pop-up appears on [the one in use](#the-pop-up).
- **Changes settings without a restart.**
- **Counts the time you save.** [Your stats](#your-stats) keep numbers, never words.
- **Shows your pace as you talk.** A live graph says how many words behind your keyboard would be.
- **Shows how your thoughts flow.** If you turn it on, [Mind](#your-mind) gives each day a score next to your own usual, and says in plain words what changes.
- **Leaves your other keys alone.** On Linux only the keypad is captured, and the desktop passes on the one key you agreed to. On a Mac only F13, F14 and your keyboard key are taken, and on Windows also Enter while a phrase is on its way.

| | Linux | Windows | Mac |
| --- | --- | --- | --- |
| Live typing, names, spelling, stats and Mind | Yes | Yes | Yes |
| Confirm waits for your words | Yes | Yes | Not yet |
| Pop-up, battery icon, warnings and milestones | Yes | Yes | Not yet |
| Used with a real Vibe Key | Yes | Yes | Not yet |
| A key on your keyboard, with your own microphone | Yes, on GNOME 50 with a webcam | Not tried on a real computer yet | Not tried on a real Mac yet |

## How much time can dictation save?

In one person's first two days with Natterpad, it saved about 81 minutes.

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/time-back-dark.svg">
  <img src="docs/images/time-back-light.svg" width="830" alt="Bar chart, drawn to scale: 81 minutes back in two days. Typing 8,069 words at about 60 words a minute takes about 2 h 17 min. Saying them took 56 min 32 s. In the 81 minutes between, a toad rests with a hot drink, marked: yours again. One person's first two days.">
</picture>
</p>

That was 19 and 20 December 2026, before the second day was over. They dictated 8,069 words in 386 phrases, and held the mic key for 56 min 32 s, pauses included. Typing the same text at their own speed, about 60 words a minute, would have taken about 2 h 17 min. The average phrase was 21 words, and the longest 203.

At the same pace, 1,000 words work out like this:

| Your typing speed | Typing | Talking | Saved |
| --- | --- | --- | --- |
| 60 words a minute, about that person's speed | 17 min | 7 min | 10 min |
| 40 words a minute, the app's starting guess | 26 min | 7 min | 19 min |

This is arithmetic from two days, not a promise. It assumes you talk at the same pace and use words of similar length. Typing speed counts five characters as a word, as typing tests do. Waiting for the last words to appear, and fixing mistakes, are not counted. The faster you type, the less you save.

Your own figures are in [your stats](#your-stats).

## Can I dictate by whispering?

Yes. Hold the talk key with the microphone about 3 to 5 cm from your mouth, and whisper. This was tried with the Vibe Key. It is for the shared office, or the room where somebody is asleep.

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/whisper-dark.svg">
  <img src="docs/images/whisper-light.svg" width="830" alt="Someone asleep? Just whisper. One toad whispers into the keypad, held 3 to 5 cm from its mouth, and the words Home by six are typed in a window. Beside it another toad sleeps under a blanket.">
</picture>
</p>

Quiet speech is kept by a more sensitive speech filter. A voiceless whisper from too far away can still be missed, so if words go missing, move the microphone closer first. Whispering is new and still being tuned.

The Whisper in "Whisper speech-to-text" is only the name of the speech model. It hears normal speech too.

## Requirements

One of these, on every system:

- **Your own microphone** and a free key on your keyboard. On Linux the desktop has to support this, as GNOME 48 or later should. It has been tried on GNOME 50.
- **The Ulanzi Vibe Key AU05** (USB ID `fff1:00dd`) with its USB dongle. Other keypads are not supported.

[Windows](#install-on-windows) needs nothing else, and a [Mac](#install-on-a-mac) needs Apple silicon. The rest of this list is for Linux:

- Linux with systemd and PipeWire (`pw-record` and `pw-cli`). Developed on Ubuntu 26.04 with GNOME on Wayland. Recording has also been tried with the older PipeWire of Ubuntu 24.04, but other setups are untested.
- **A UK (GB) keyboard layout.** With another layout, some symbols come out wrong.
- An NVIDIA GPU with about 1.3 GB of free memory. Without one, Natterpad uses the processor and a smaller speech model, which is slower and less accurate.
- About 4.5 GB of disk space for the dependencies and the speech model.
- [uv](https://docs.astral.sh/uv/), which also provides Python 3.12.
- For [the pop-up](#the-pop-up) and the [icon in the top bar](#install-on-linux): the system packages `python3-gi` and `gir1.2-gtk-3.0` (Ubuntu names). Without the first there is no icon, and without either, words are typed live.
- Optional, with `python3-gi`: `gir1.2-gtk-4.0` for the window with the stats and settings, and `gir1.2-atspi-2.0` so the Cancel key can tell terminals from other apps.

Dictation is in English only.

## Start without a Vibe Key

1. Install Natterpad on [Linux](#install-on-linux), [Windows](#install-on-windows) or a [Mac](#install-on-a-mac).
2. When it is ready it asks once: **No Vibe Key found. Use** your microphone **while you hold F9?** Choose **Yes, use it**. Nothing is recorded before you do.
3. On Linux, your desktop then asks whether Natterpad may use the key. Agree there too. You can pick any shortcut in that window, and Natterpad shows the one you picked. For [writing styles](#writing-styles), it has to be a single key such as F9, not a combination such as Ctrl+J.
4. Hold the key, talk, and let go. The first time, Natterpad may only say which microphone it is. Hold the key again to talk.

If you closed the question or chose No, open **Settings** from the toad's menu and choose a key beside **Hold to talk on my keyboard**. For other keys than F8, F9 and F10, use the command, such as `natterpad settings set keyboard-key F7`. Choose one that you don't need in other apps, as they no longer get it.

Natterpad listens to the microphone chosen in your computer's sound settings, and [tells you when that changes](#privacy-and-security). To always use the same one, choose it beside **Its microphone** in the settings. A recording ends after 3 minutes.

**Tried so far:** on Linux, one person has dictated with F9 and a webcam on GNOME 50 (Ubuntu 26.04): about 25 phrases, the longest just over a minute. That was with the microphone from the sound settings, not one chosen in Natterpad. KDE Plasma has the same feature but is untested. On Windows and the Mac it has only been tested automatically, not on a real computer.

**If Linux says that the desktop can't pass a key on:** it lacks the GlobalShortcuts portal, so only a Vibe Key works there. Natterpad never reads your keyboard itself instead.

## Set up the Ulanzi Vibe Key

Ulanzi Studio runs on Windows and macOS, not Linux, so do this step there once. Program each control as a single key with no modifiers, then sync it to the keypad.

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/keypad-dark.svg">
  <img src="docs/images/keypad-light.svg" width="830" alt="Labelled diagram of the Ulanzi Vibe Key AU05 controls, top to bottom. Knob: turn to move the cursor left or right, press for Backspace. Mic: hold to dictate. Confirm: presses Enter, after any words still being typed. Cancel: deletes the previous word.">
</picture>
</p>

| Control | Program as | What it does |
| --- | --- | --- |
| Mic | F13 | Dictates while held |
| Cancel | F14 | Deletes the previous word |
| Confirm | Enter | Enter, once your words are typed |
| Knob press | Backspace | Backspace |
| Knob clockwise | Right | Moves the cursor right, on Linux by a whole word |
| Knob anticlockwise | Left | Moves the cursor left, on Linux by a whole word |

Only F13 and F14 are special, and you can [choose other keys](#settings). Any other key you program is passed through unchanged.

You can press Confirm as soon as you let go of the mic key, or even before. On Linux and Windows it waits until your words are in the window, and then sends them. If you start another phrase first, that one is typed after it is sent. Cancel takes it back. On Windows the same goes for Enter on any keyboard, as Natterpad can't tell them apart. On a Mac, Enter is sent at once, so wait for your words to appear.

## Install on Linux

```bash
git clone https://github.com/sir-flynn/natterpad.git
cd natterpad
uv sync --locked
./install.sh
```

`install.sh` asks for your password to add a udev rule, then installs and starts a user service. The service runs from this folder, so run `./install.sh` again if you move it.

The first start downloads the speech model from Hugging Face: about 1.6 GB, or 0.5 GB without an NVIDIA GPU. Watch the log until it says `dictation ready`:

```bash
journalctl --user -u natterpad -f
```

**Icon in the top bar:** the toad is grey and asleep while starting or waiting for a Vibe Key, and green and awake when ready. Its throat puffs up while it listens, and a red exclamation mark is a problem. Its eyes are crossed out when the keypad's battery is at 10% or less, and it holds a lightning bolt while that is charging. Click it for the status, the keypad's battery, updates, your stats, settings, the log, Restart and Quit. After Quit, `natterpad restart` or your next login starts it again. To hide the icon, run `natterpad settings set tray off`.

Ubuntu and KDE show such icons by themselves. On GNOME elsewhere, install the [AppIndicator extension](https://extensions.gnome.org/extension/615/appindicator-support/). Without anything to show it, dictation works as usual. The icon has been tried on GNOME, but not on KDE or other desktops yet.

### Update from VibeKey

Natterpad was called VibeKey until December 2026. Update the folder you installed from:

```bash
git remote set-url origin https://github.com/sir-flynn/natterpad.git
git pull
uv sync --locked
./install.sh
```

This replaces the old service and `vibekey` command, and moves your settings, names, stats and `systemctl --user edit` changes. If you set `VIBEKEY_` variables anywhere else, rename them to `NATTERPAD_`.

## Install on Windows

For Windows 10 (1809 or later) or 11, 64-bit. It is tested automatically on Windows Server 2025, and used with a real keypad on one computer so far. That one has an NVIDIA GPU, which it used.

1. If you have a Vibe Key, [set it up](#set-up-the-ulanzi-vibe-key) with Ulanzi Studio. [Without one](#start-without-a-vibe-key), Natterpad asks about your own microphone once it is ready.
2. From the [latest release](https://github.com/sir-flynn/natterpad/releases/latest), download `Natterpad-Setup-<version>.exe`.
3. Run it. It needs no administrator rights. The installer is unsigned, so SmartScreen may warn you: choose **More info**, then **Run anyway**. It looks for an NVIDIA GPU and tells you how much Natterpad will download.
4. Wait for the toad near the clock to turn green and open its eyes. The first start downloads what your computer needs:

| | With an NVIDIA GPU | Without |
| --- | --- | --- |
| Speech model | `large-v3-turbo`, 1.6 GB | `small.en`, 0.5 GB, less accurate but faster |
| NVIDIA libraries | 1.2 GB, or 1.8 GB on disk | none |

If the GPU doesn't work, Natterpad uses the CPU instead. Words then lag behind your voice: on our 4-thread test machine, each update took 1 to 3 seconds.

**Tray icon:** the toad is grey and asleep while starting, and green and awake when ready. Its throat puffs up while it listens, and a red exclamation mark is a problem. Its eyes are crossed out when the keypad's battery is at 10% or less, and it holds a lightning bolt while that is charging. Click it for [your stats](#your-stats), or right-click it for the status, your stats, settings, the log, Restart and Quit.

**Settings:** choose **Settings** from the tray icon for the [most used ones](#settings), or use the [`natterpad` command](#settings) in a new terminal. Natterpad starts when you sign in, which you can turn off in Windows Settings > Apps > Startup. If words appear too slowly without a GPU, try `natterpad settings set model base.en`.

**Limits:**

- It can't type into programs running as administrator, or notice its keys while one is focused. If you let go of the mic key there, recording stops within about two seconds.
- The talk and cancel keys are captured from every keyboard, because Windows doesn't say which one sent them. For the keypad's keys, those sent by other programs count too, as Ulanzi Studio may send them itself while it is open.
- [A key on your keyboard](#start-without-a-vibe-key) has to be pressed for real, so that no program can start your microphone. On-screen keyboards, key remappers and remote desktop may count as programs, and then don't work for it.
- If Windows misses the moment you let go of the mic key, the toad's throat stays puffed up. Press and release the key again to stop. Recording always ends after 10 minutes, or 3 with another microphone than the Vibe Key's.
- In Windows Terminal, Cancel deletes the exact word that was typed. Once you have pressed another key or clicked, it sends Ctrl+Backspace, which some shells treat as one character.

**Nothing happens when you hold the Vibe Key's mic key:** choose **Open log** from the tray icon and look at its end.

- No `talk key went down`, which the log says from version 0.4.0: the key most likely didn't reach Natterpad. Check that the mic key is set to F13 in Ulanzi Studio and synced, then try with Ulanzi Studio closed.
- `talk key went down`, but no `recording from`: the key works, but recording didn't start. The lines after it may say why.
- `no words were heard`: the key works. At 0% of full volume the microphone was silent, so check the setting below.

**Microphone not available:** replug the dongle, and check that Settings > Privacy & security > Microphone lets desktop apps use the microphone.

**Uninstall:** use Windows Settings > Apps. This also deletes the models, NVIDIA libraries and log, but keeps your settings, names and stats. To remove those too, delete `%APPDATA%\Natterpad`.

## Install on a Mac

For Macs with Apple silicon (M1 or later) and macOS 14 or later. It is tested automatically on macOS 15 and 26, not 14, with simulated keys and a virtual microphone, but **not yet with a real keypad**. Intel Macs are not supported.

1. If you have a Vibe Key, [set it up](#set-up-the-ulanzi-vibe-key) with Ulanzi Studio. [Without one](#start-without-a-vibe-key), Natterpad asks about your own microphone once it is ready.
2. From the [latest release](https://github.com/sir-flynn/natterpad/releases/latest), download `Natterpad-<version>-Apple-silicon.dmg`.
3. Open the `.dmg` file and drag Natterpad to **Applications**.
4. Open Natterpad from Applications. macOS blocks it, because it isn't signed by a registered Apple developer. Close the message, go to **System Settings > Privacy & Security**, scroll down and choose **Open Anyway**. The button is there for about an hour.
5. Allow the two permissions below when asked. Natterpad restarts itself after the second one.
6. Wait for the toad in the menu bar to turn green and open its eyes. The first start downloads the speech model (about 150 MB).

| Permission | Why |
| --- | --- |
| Microphone | To hear you while you hold your talk key. The Vibe Key's button only ever records the Vibe Key, and another microphone is used only if you turn that on. |
| Accessibility | To type for you, see which window is in use, and notice that another key was pressed. |

If macOS also asks for **Input Monitoring**, that is for noticing that you let go of the talk key, or pressed another one. The menu always lists any permission that is missing.

macOS 27 is untested. It calls the second permission **Device Control and Data Access**, or **System & App Protection Override** from 27.3.

**Menu bar icon:** the toad is grey and asleep while starting, and green and awake when ready. Its throat puffs up while it listens, and a red exclamation mark is a problem. Click it for the status, your stats, settings, the log, **Start at Login**, Restart and Quit.

**Settings:** choose **Settings** from the menu for the [most used ones](#settings). **Advanced**, at the bottom right of that window, opens a Terminal window where the `natterpad` command works. To use it in every terminal, choose **Add the natterpad Command to Terminal**, which asks for an administrator's password. Never run `natterpad` with `sudo`: any program you run could replace the file behind it.

**After an [update](#updates):** without an Apple developer signature, macOS treats each version as a new app. Expect to allow the permissions again, and perhaps to choose **Open Anyway**. If the Accessibility switch is on but Natterpad still asks for it, remove Natterpad from that list, then choose **Allow Accessibility** in its menu. Natterpad asks for each permission once per version, and after that only from its menu.

**Limits:**

- The talk and cancel keys are captured from every keyboard, because macOS doesn't say which one sent them. Print Screen, Scroll Lock and Pause on a PC keyboard count as F13, F14 and F15.
- On an Apple keyboard, F1 to F12 need the Fn key held too, unless you turn on **Use F1, F2, etc. keys as standard function keys** in System Settings > Keyboard.
- Another program could send your [keyboard key](#start-without-a-vibe-key) and so start a recording, which the toad shows as usual. Windows can tell such keys apart, and Natterpad ignores them there.
- macOS can use F14 and F15 for screen brightness. Natterpad's keys come first while it runs, but Cancel may dim the screen when it doesn't.
- It uses the `base.en` speech model on the processor, which is less accurate than the model used with an NVIDIA GPU. On our test machine, a 3-core virtual M1, each update took about 0.7 to 1.6 seconds. On a faster Mac, you could try `natterpad settings set model small.en`.
- It doesn't type your words into password fields, and stops listening if you move to one. If it says the keyboard is protected when you are not in one, another app has left that protection on. Terminals are the exception: a password prompt there, such as `sudo`, looks like any other line, so don't dictate into it.
- With Secure Keyboard Entry on in Terminal, phrases are typed but not corrected at the end, and Cancel deletes one character instead of a word.
- In Apple's Terminal, Cancel deletes the exact word that was typed. Once you have pressed another key or clicked, it deletes one character.

**Uninstall:** turn off **Start at Login**, quit Natterpad and move it to the Bin. To remove its permissions, settings, names, stats, speech model and log too:

```bash
tccutil reset All io.github.sir-flynn.natterpad
rm -r ~/Library/Application\ Support/Natterpad ~/Library/Logs/Natterpad
sudo rm -f /usr/local/bin/natterpad
```

## Settings

Choose **Settings** from the toad's menu, or the cog in the window with your stats. One click changes a setting, and it is used straight away. On Linux without `gir1.2-gtk-4.0`, it opens a terminal instead.

The rest is changed with the `natterpad` command, which works the same on Linux, Windows and Mac. **Advanced**, at the bottom right of the settings window, opens a terminal for it:

```bash
natterpad settings                        # show every setting
natterpad settings set talk-key F15       # change one
natterpad settings reset talk-key         # back to the default
natterpad names                           # show your names
natterpad names add "WhatsApp"            # always spell a name this way
natterpad names add "scOS" --heard "scoss" --heard "es cos"  # also when it is misheard
natterpad names remove "scOS" --heard "scoss"                # forget one mishearing
natterpad names remove "WhatsApp"         # forget a name
natterpad styles                          # show your writing styles (Linux)
natterpad styles look                     # see which app and person Natterpad can tell (Linux)
```

Changes are used straight away, without a restart. A new speech model takes a little longer to load, and the old one is used until it is ready.

| Setting | Default | Meaning |
| --- | --- | --- |
| `talk-key` | `F13` | Hold to dictate |
| `cancel-key` | `F14` | Deletes the previous word. `none` turns it off |
| `keyboard-key` | `none` | Hold this key on your keyboard to dictate into [another microphone](#start-without-a-vibe-key). `none` means that only the Vibe Key is ever recorded |
| `correction` | `on` | Check each phrase again when the key is released |
| `display` | `popup` | `popup` shows your words in a [pop-up](#the-pop-up) first. `live` types them into the window [as you talk](#live-typing), and is the only choice on the Mac |
| `language` | `english` | `english` for [British spelling](#which-languages-can-i-dictate-in), such as colour and organise, or `american` |
| `email` | `on` | Put the greeting and sign-off of an [email](#emails) on lines of their own |
| `times` | `on` | Write [times](#features) such as "tomorrow at 1849" as 18:49 |
| `learn` | `off` | Ask about a word that you [often say twice](#keep-what-you-say-twice) |
| `stats` | `on` | Count words and time |
| `mind` | `off` | Also measure your [hesitation and word variety](#your-mind), which needs `stats` to be on |
| `updates` | `on` | Ask GitHub about once a day if there is a [new version](#updates) |
| `device` | `automatic` | `cuda` for an NVIDIA GPU, or `cpu` |
| `model` | `automatic` | faster-whisper model name or Hugging Face repo |
| `compute` | `automatic` | CTranslate2 compute type, such as `int8` |
| `gpu-sleep` | `5` | Minutes without dictation until the speech model leaves the GPU, which frees about 1 GB there. It moves to ordinary memory, and is back a fraction of a second after you press the mic key. `off` keeps it on the GPU |
| `lights` | `on` | `on` keeps the dial and keys lit, `keys` lights each key only when it is used, and `off` turns them all off. `unchanged` leaves the keypad as it is. The keypad remembers your choice. If it has no effect on Linux, run `./install.sh` again to allow it. Not on the Mac yet |
| `light-level` | `high` | Brightness when `lights` is `on`: `low`, `high` or `max`, which is far brighter and uses more of the battery. Not on the Mac yet |
| `talk-light` | `on` | `on` makes the lights as bright as `max` when you start to dictate, and sets them back a minute after your last phrase, when `lights` is `on`. `off` keeps them as they are. The keypad seems to store each change, which could wear out its memory for good, and nobody knows how soon. If Natterpad stops while they are bright, they stay so until it next starts. Not on the Mac yet |
| `dial` | `word` | How far one click of the knob moves the cursor: `word` or `letter`. The arrow keys on your keyboard are not changed. On Windows it moves by a letter first and then by the word, so choose `letter` if a list or a video player jumps back. While Ulanzi Studio is open, arrow keys sent by other programs, such as an on-screen keyboard, move by words too. Not on the Mac yet |
| `tray` | `on` | Linux only. Show the toad in the [top bar](#install-on-linux) |
| `typing-speed` | `normal` | Linux only. `fast` types over twice as quickly, but a slow app or a busy desktop could lose letters |

**Names** with symbols such as `&` are safer added with **My names** in the settings window than from PowerShell.

**Writing styles** have [a file of their own](#writing-styles), which **My styles** in the settings window opens. That button is only on Linux.

**Keys** can be F1 to F24, Pause, ScrollLock or Insert, and on Linux also Escape or PrintScreen. On a Mac they can be F1 to F20 or Insert. Set the keypad to send the same key in Ulanzi Studio. `keyboard-key` can't be F13, F14, Escape or PrintScreen, or a key that already has another job. Settings that only matter with the keypad say **no keypad connected** while it is away.

On Linux and Windows, `automatic` means an NVIDIA GPU if there is one with a working driver, and otherwise the CPU. On Linux, `cuda` never falls back to the CPU. The CPU uses `small.en`, a smaller model. If words still appear too slowly, try `natterpad settings set model base.en`.

Environment variables such as `NATTERPAD_MODEL` or `NATTERPAD_TALK_KEY` override these settings. A valid `NATTERPAD_KEYBOARD_KEY` counts as choosing that key, so you are not asked the question. Natterpad still tells you which microphone it is before it records with it, and again when that changes. `CUDA_VISIBLE_DEVICES` picks one of several GPUs. On Linux, set them with `systemctl --user edit natterpad` and then run `natterpad restart`; `natterpad settings` can't see variables set there.

If the command isn't found on Linux, add `~/.local/bin` to your `PATH`.

### Teach it your project names

If Natterpad writes "es cos" when you say scOS, tell it once. Use the command above, or choose **My names** in the settings window and write a line such as `scOS = scoss, es cos`. Only those whole words change, in any mix of capitals, from your next phrase.

**Let your AI agent do it.** Natterpad has a small [MCP](https://modelcontextprotocol.io) server that AI apps on your computer can start. Then you can say: "Natterpad wrote es cos, but I meant scOS. Teach it that." To set it up in Claude Code, run one of these:

```bash
# Linux
claude mcp add --scope user natterpad ~/.local/bin/natterpad mcp
# Mac
claude mcp add --scope user natterpad /Applications/Natterpad.app/Contents/MacOS/natterpad-command mcp
# Windows, in PowerShell
claude mcp add --scope user natterpad "$env:LOCALAPPDATA\Programs\Natterpad\NatterpadCommand.exe" mcp
```

Other apps usually take JSON such as this. Use the full path to the command, as many apps don't know `~` or your `PATH`:

```json
{"mcpServers": {"natterpad": {"command": "/home/you/.local/bin/natterpad", "args": ["mcp"]}}}
```

On Windows, write each `\` in the path twice. So far, connecting has been tried with Claude Code on Linux only. If you update Natterpad on Windows, the server stops, so reconnect it in your AI app.

**You decide.** The agent can read your list of names and suggest a change to it, and on Linux [suggest a writing style](#let-your-ai-agent-suggest-a-style), and nothing else. Nothing is used until you say yes in Natterpad's own window, so a web page that misleads the agent can't change what you type. Natterpad tells you when there is a suggestion, but opens no window by itself. Click the toad and choose **Answer a question**, or use the yellow button in the settings. (On Linux this window needs `gir1.2-gtk-4.0`.) Then you see exactly what would be typed and for which words, the British and American spelling of them included. At most 5 suggestions wait, for a day each, and what you said no to isn't asked again that day.

A change works everywhere, also in the middle of a sentence or a command. If you say yes to typing ObjektOn for "object on", then "the object on screen" becomes "the ObjektOn screen". So look closely, above all at commands and web addresses. Natterpad says what differs between the two, points out everyday words and web addresses, and refuses single everyday words and "do not". You can still add those yourself with the command or in the file, without a question.

This protects you from what an agent asks through Natterpad. An agent or program that may change your files or run commands could edit `names.txt` or `styles.txt` itself, so only allow that to those that you trust.

### Keep what you say twice

Natterpad takes most words that come twice in a row for a stutter, and types them once. Greetings, "bye bye", "very very" and "really really" stay, and so do answers such as "no, no" when a pause or the end follows.

To keep something else, write it twice on a line of its own under **My names** in the settings, such as `Perfect perfect`. If the line ends in a mark, as in `Hello hello!`, it is also typed exactly like that wherever it opens a sentence and stands alone. Don't list small words such as "no no" or "the the", as your stutters would then stay too. To undo it, delete the line.

**Natterpad can notice them for you.** Turn on **Ask about my repeats** in the settings, or run `natterpad settings set learn on`. Once you have said the same word twice in a row in three phrases, or opened three with a doubled greeting, it asks if you want to keep that. It never asks about small words such as "I" and "the". Click the toad and choose **Answer a question** to say yes or no. This needs the `correction` setting to be on.

The counts are only in memory, and are gone when Natterpad stops. The question itself, which holds that one word, is saved on your computer. It is deleted when you answer it, after a day, or if you turn the setting off, and at the next start if Natterpad isn't running then. If you say yes, it goes into your list of names, which an [AI agent you connect](#teach-it-your-project-names) can read. If you say no, it stays in `suggestions.json` next to your [settings](#settings), so that you aren't asked again. An AI agent can see only how many questions about names wait, not what they ask or what you refused.

### The pop-up

Linux and Windows only. It is not on the Mac yet.

Your words appear in a small window at the bottom of the screen instead of where you are typing. When you release the key the phrase is corrected there, with the corrected words highlighted, and then typed once into the window where you started. The words fade out of the pop-up as they are typed, and it closes as soon as the last one is. While you speak it is solid, and afterwards you can see through it. It never takes the focus, and the clipboard is not used. What was typed is only changed by your keys, with one exception: if a [writing style](#writing-styles) added an ending such as xx, the next phrase deletes that ending when it carries on the message.

- With another microphone, the pop-up says **Listening:** and its name until your first words appear.
- The Cancel key removes the last word from the pop-up. When it is empty, the key deletes a word in the window, as usual.
- On GNOME, a phrase that carries on a sentence starts with a small letter, such as after you deleted a word. It keeps its capital if you have typed or used the mouse since, or if it starts with a name. With a key on your keyboard, this works only in an app or website that has a [writing style](#writing-styles), as elsewhere Natterpad doesn't tell that key from your typing. Some names are also ordinary words, such as Brave, so [add those to your names](#settings).
- On GNOME, you can also turn the dial back into what you just dictated and speak more words into the middle of a sentence. They get no capital and no full stop of their own. To add to the end of an earlier sentence, turn back to the start of its last word and then one click forward, which stops just before its full stop. This needs `dial` to be `word`.
- If you press Confirm early, the phrase is marked with `[Enter]` and sent once it is typed. On Linux, Enter on another keyboard is not held back, so the phrase is typed after it.
- If you switch windows, the phrase waits for a minute for you to come back and the pop-up says so, even if you dictate somewhere else meanwhile. On Linux this needs the apps to report focus through the accessibility service. If neither the window you started in nor the one you switch to does, the phrase is typed into the one you are using, so stay put until the words appear. If your computer was too slow to say where you started, the pop-up says so and the phrase is not typed.
- It waits up to 5 seconds for you to stop using the keyboard and mouse, so that a shortcut doesn't mix with the typing. On Linux it can't tell if you are still holding a key such as Ctrl, Shift or Alt, so let go of those.
- On Linux it needs X11 support (XWayland) and the system package `gir1.2-gtk-3.0`. Without them, words are typed live.
- With several screens, Windows shows it on the one you are typing on. On Linux it is shown on all of them, because Wayland doesn't say which one is in use. On GNOME 49 or later, `install.sh` adds a small extension that does, so there it appears only on yours once you have logged out and back in. The extension shares the screen's name and nothing about your windows. To add it by itself, run `gnome/install.sh`.
- You can start the next phrase while the last one is still being typed. It is stacked above it, and they are typed in order. The toad's throat has a yellow edge while it listens, which swells with your voice so that you can see it hears you, even in a whisper, and meanwhile the phrases waiting are lighter green.
- The battery below the microphone shows how full the keypad is. It is red at 10% or less. While charging it is green with a lightning bolt, and the time until it is full is under it.

Nobody has confirmed yet that the pop-up works well with a real keypad on Windows.

### Live typing

After `natterpad settings set display live`, words are typed into the window as you talk. Let go and the phrase is checked once more, with only the changed ending retyped. This is the only way on a Mac. To go back to the pop-up, use `natterpad settings set display popup`.

### Emails

In an email, say the greeting first and the sign-off last, in one go or in several:

> Hi Jo, the file is attached. Kind regards, Sam.

Natterpad types it as:

> Hi Jo,
>
> The file is attached.
>
> Kind regards,<br>
> Sam

- Nothing is added that you didn't say, so your signature stays as it is.
- It does this only where it can tell that the window is for email: Outlook, Thunderbird, Apple Mail and a few other programs, or a browser tab whose title says that it is Gmail, Outlook or another known webmail. Anywhere else, and in an email without a greeting or sign-off, your words are typed as usual.
- It needs the comma or full stop that a short pause after the greeting gives. If it isn't sure, it changes nothing.
- It can't tell the message from the subject line or a search box in the same window, so don't begin those with a greeting. New lines are typed with Shift+Enter, as in most chat apps that doesn't send anything. On Linux, don't hold Ctrl or Alt meanwhile, as that could turn it into a shortcut.
- On Linux, the app has to report its window title through the desktop's accessibility service.
- With live typing, a sign-off that you say on its own stays on the line that you are on.

To turn it off, run `natterpad settings set email off`.

### Writing styles

Linux with GNOME only, in [the pop-up](#the-pop-up). It isn't on Windows or the Mac yet. It works with the Vibe Key and with [a key on your keyboard](#start-without-a-vibe-key), whichever microphone you use. Without a `styles.txt`, nothing changes.

You may write to your mum in another way than to your friends. Choose **My styles** in the settings window, which opens a text file with examples, and write a line for an app or website, or for one person there:

```text
WhatsApp = no full stop
WhatsApp, Mum = no full stop, end with xx
```

| You say | To | Natterpad types |
| --- | --- | --- |
| See you at six. | Mum | See you at six xx |
| then: Bring the wine. | Mum | See you at six. Bring the wine xx |
| Is that ok? | Mum | Is that ok? xx |
| See you at six. | anybody else | See you at six |

`no full stop` leaves out only one full stop at the very end. An ending needs a person, and has up to 10 characters: letters without accents, digits and spaces. A person's own line is used instead of the one for the app, which counts for every other chat there, groups and work included. To keep the full stop for one person where the app has none, write `WhatsApp, Sam = full stop`. Changes are used from the next phrase.

Nobody can know if your message is complete, so every phrase gets the ending. If the next one carries on the same message, Natterpad deletes the ending that it typed itself, puts back the full stop it left out, and goes on. After you send with Enter or a click, the next phrase starts a new message.

**To set it up:**

1. Turn on the desktop's accessibility switch, then close your browser and open it again. Without it, browsers don't say which page or chat is open. Read [what else it does](#the-accessibility-switch) first.

   ```bash
   gsettings set org.gnome.desktop.interface toolkit-accessibility true
   ```

2. Run `natterpad styles look` and click into the message box within 5 seconds. It prints the app and the person it sees and the lines to copy, or why it sees nothing.
3. Put a line into **My styles**. `natterpad styles` shows your styles, and says which lines it doesn't understand.
4. If you talk with a key on your keyboard, it has to be a single key such as F9. With a combination such as Ctrl+J, what you say gets no style.
5. Try it in a chat where a mistake doesn't matter, and look at the words before you send them.

It hasn't been tried with the real WhatsApp yet, only in automatic tests. For a key on the keyboard, those included F9, Chrome and a page that looks like a chat to Natterpad, on GNOME 50 in a virtual machine.

**Limits:**

- **An ending can appear twice.** If you use a key or the mouse between two phrases, even without sending, Natterpad can't know if it is still the same message. It then deletes nothing, so the first ending stays, or a full stop is missing between two sentences. The same happens after about two minutes.
- **With a key on your keyboard, it happens a little more often.** GNOME counts that key as activity too, so Natterpad compares each activity with what the desktop says about the talk key. If they don't match, it deletes nothing. That can also happen when your computer is very busy.
- **A click on Send can be missed while you hold that key,** if you don't move the mouse at all and the computer is very busy. The next phrase then starts with a stray full stop. An Enter is hardly ever missed: only if you let go of both keys at the same moment, or if the computer hangs while you press both within about a tenth of a second.
- **Wait for the words before you press Enter, any other key or the mouse.** If you use one while the last word is being typed, or within a few hundredths of a second after it, Natterpad can take it for its own typing. After Enter, part of the ending can then stay in the empty box, and the next phrase starts with a stray full stop. After a letter, the next phrase can delete that letter. For the same reason, don't use them while an ending is being deleted, which takes up to about a quarter of a second. As many letters as the ending has, and two more, can be lost then (4 for xx), also in another chat that you click on.
- **The person has to match exactly,** but for capitals and extra spaces. Mum isn't "Mum 2" or a group called Mum. Two contacts with the same name can't be told apart.
- **The person is known only in web pages** that call the text box something like "Type a message to Mum", in English. If Natterpad isn't sure, there is no ending.
- **Any website can call itself WhatsApp.** Natterpad knows a website only by its title. If you dictate into a page that copies WhatsApp and the name of somebody in your list, it gets that person's ending too.
- The last line for a person counts.
- A phrase with several lines, such as an [email](#emails) that was laid out, gets no style. Neither does one that you speak into the middle of existing words after turning the keypad's dial. If you go there with the mouse or your keyboard, or more than two minutes pass, Natterpad can't know, and types the ending there too.

#### Let your AI agent suggest a style

Linux only. If you have [connected an AI agent](#teach-it-your-project-names), you can say: "In Natterpad, end my WhatsApp messages to Mum with xx and no full stop." The agent then suggests that style, for one person in one app at a time. Nothing is used until you say yes in Natterpad's window, under **Answer a question**. There you see the app and the person, the style, an example, and which of your styles it replaces. A yes writes it into `styles.txt`. It has no effect until the steps above are done, and `natterpad styles` tells you what is missing.

- **It can't see your styles.** The agent can't list, change or remove them, and isn't told whether you have a style for that person. If any agent suggests something for the same person again within a day, it can work out how you answered.
- **It may suggest less than you can write yourself:** only a few x and o, and closings such as "love" and "thank you", as other words could change what your message says. Names of apps and people can only hold what [names](#teach-it-your-project-names) can.
- At most 5 of these wait, for a day each. After a no, the agent can't ask about that person in that app again that day, whatever the ending.

Suggestions are kept in `style_suggestions.json` next to your [settings](#settings), which only you can read. One that you said no to, or didn't answer, is deleted after a day, or at the next start if Natterpad isn't running then.

#### The accessibility switch

It is a setting of GNOME for screen readers and similar programs, and Natterpad never changes it by itself. While it is on:

- Any program that you run can ask your apps what they show, so also read your chats and emails.
- Browsers can need more power. On a busy test page, Chrome used 24% of one processor core instead of 11% once it had been asked about the page.
- Natterpad can also see your browser's windows, so [laying out emails](#emails), [waiting for the right window](#the-pop-up) and joining phrases can start to work there. Cancel then sends Ctrl+Backspace to the browser instead of Alt+Backspace.

To turn it off again, run the same command with `false` at the end, and restart the browser.

### Battery

Linux and Windows only. It is not on the Mac yet.

While the keypad charges, the battery in the pop-up has a lightning bolt, with about how long it will take under it. The toad near the clock holds one too. At 10% or less, its eyes are crossed out. On one keypad, charging from 10% to 100% took about three hours.

A pop-up warns you when the keypad's battery reaches 10%, and again at 5%. `natterpad battery` shows the level, and so does the menu of Natterpad's icon. You are warned once at each level until you charge it. The level is read when Natterpad starts and then after a phrase or every ten minutes, or every minute while charging. The keypad doesn't say when it will be full, so that time is an estimate: from a charge that we measured, corrected by how fast yours goes. If the keypad doesn't answer, it is asked again after the next phrase.

If you installed on Linux before this was added, run `./install.sh` again to allow it. Reading the level has worked with a real keypad on Linux and Windows. The way to talk to the keypad was worked out by [OpenVibeKey](https://github.com/palaemonboy/OpenVibeKey).

### Milestones

Linux and Windows only. When you reach 1,000 words in a day, a small pop-up congratulates you with a hop. It does so again at 2,500 and 5,000, and then at every 5,000. It waits until you have finished a phrase, and it needs the `stats` setting to be on, which is how words are counted.

## Updates

Natterpad tells you once about each new version, and installs nothing until you ask for it:

- **Linux:** run `natterpad update`, or click the toad in the top bar and choose **Update to** the new version, which runs it in a terminal. It moves this folder to the new release, runs `uv sync --locked` and restarts Natterpad. If that fails, the old version is put back. If Natterpad runs as a service, that includes a new version that doesn't start. It refuses to touch a folder with your own changes in it, and asks for your password only if the release changes what `install.sh` sets up.
- **Windows and Mac:** click Natterpad's icon and choose **Update to** the new version. If it isn't there, choose **Check for updates** first. On a Mac you then have to [allow the permissions again](#install-on-a-mac).

Dictation pauses while the new version is put in place. Your settings, names, stats and speech model are kept.

Every release is signed, and an update that isn't signed by Natterpad's own key is refused. [SECURITY.md](SECURITY.md) says what that protects you from.

**What is contacted:** about once a day, Natterpad fetches one small file from this project's releases on `github.com`, which passes the request on to `githubusercontent.com`. It asks again after an hour if there is no answer. As with any web request, GitHub sees your IP address, and it sees that the request is from Natterpad. Nothing else is sent, not even your version. To turn it off:

```bash
natterpad settings set updates off
```

`natterpad update` and the menu item still work then, and contact GitHub only when you use them.

### Update by hand

Your settings, names, stats and speech model are kept.

- **Linux:** in the folder you installed from, run `git pull`, `uv sync --locked`, `./install.sh` and `natterpad restart`.
- **Windows:** download and run the [new installer](#install-on-windows).
- **Mac:** quit Natterpad, then [download it](#install-on-a-mac) and replace it in Applications.

If the power goes during an update:

- **Linux:** run `natterpad update`. It puts the old version back first, then updates again.
- **Windows:** Natterpad may not start. Run the installer again.

## Your stats

`natterpad stats` shows what dictation gives you back. **Stats** in the toad's menu shows it in a window, where the numbers go up as you talk. A graph of your pace appears there while you do, with how many words behind your keyboard would be. Point at a speed, a day or an hour there for more about it. On Linux without `gir1.2-gtk-4.0`, it opens a terminal instead.

<img src="docs/images/stats-window.png" width="830" alt="The Stats page while somebody talks, with made-up numbers: 3 hours 32 minutes saved, speaking at 136 words a minute and typing at 60. A graph of the last 30 seconds says: Your keyboard would be 48 words behind. Below are the words by hour of the day, the phrases and the habits.">

*The numbers in the picture are made up.*

- **Time saved,** today, over seven days and in total. Set your own typing speed first, as below or in the settings, where you can click the number and type it, or it assumes 40 words a minute.
- **Speed:** how fast you speak next to how fast you type.
- **Habits:** your streak of days in a row, best day and busiest hour, so you can see whether talking is becoming natural.
- **Words by day and by hour,** with your longest and average phrase.
- **Tidying:** how many fillers were cut and phrases corrected.

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/thought-dark.svg">
  <img src="docs/images/thought-light.svg" width="830" alt="Say it before it slips away. Two rows of blocks, one block for each word: ten seconds of talking is about 24 words, and ten seconds of typing is about 10. One person spoke at 143 words a minute on their first two days, and types at about 60.">
</picture>
</p>

On the days [described above](#how-much-time-can-dictation-save), one person spoke at 143 words a minute, and they type at about 60. In ten seconds that is about 24 words against about 10, so more of a thought is down before it slips away.

```bash
natterpad stats           # time saved, charts, streaks and more
natterpad stats --wpm 60  # set your typing speed, remembered from then on
natterpad stats --json    # all that is saved, for scripts, with your answers on how your mind feels
natterpad stats --reset   # delete them
```

Only counts are kept, such as words per day and which hours you dictate in, and your answers if you tell [Mind](#your-mind) how your mind feels. What you said is never saved with them. They stay on your computer, in `~/.local/state/natterpad/stats.json`, `%APPDATA%\Natterpad\stats.json` or `~/Library/Application Support/Natterpad/stats.json`. While you talk, `talking.json` beside it holds only the counts of that phrase and how many words were in each second, and is emptied a few seconds later. If Natterpad quits or crashes before then, that happens at its next start. To stop counting, run `natterpad settings set stats off`.

### Your mind

**Mind**, the page between the stats and the settings, shows how your thoughts flow. It gives each day a score from your pace, how much you say in one go, how little you pause inside sentences and how varied your words are. 50 is a usual day for you. In the shape, outside the ring is more flow than usual and inside is less. Neither is good or bad: short phrases can just be quick instructions, and a pause can be a thought. It needs three days with ten phrases or more to know what is usual. It says in plain words what stands out, and over two weeks if you are rising or falling and what is behind that. It takes a clear change to be called a trend, but it can still be chance. It compares you with yourself, and says nothing about your health.

<img src="docs/images/mind-window.png" width="830" alt="The Mind page, with made-up numbers. The score is 64, where 50 is a usual day, inside a shape that is wider where the day was above the usual. Its corners are pace, flow, few pauses and variety. Beside it: You paused less, 13% silence in sentences against 19% usually. A line of the last two weeks is rising by about 17 points a week. At the top it asks: How does your mind feel today?">

*The numbers in the picture are made up.*

**Hesitation, pace without it, and word variety** are measured too if you turn that page on, or run `natterpad settings set mind on`. It is off unless you want it, because it says more about you than counting words does: how you hesitate and vary your words can hint at how you are feeling. A hesitation is a silence of at least 0.3 seconds between two words of a sentence. The silence after a sentence doesn't count. The page shows the hesitation as **Few pauses**, and a small difference from your usual day hardly changes the score. Pace and pauses are left out for a day on which less than half of your words were timed. With the page on, five more numbers are saved for each day: how many words were timed, how long you talked, how long you were silent in between, how many stretches of 50 words were looked at, and how many different words were in them. Hesitation and pace need the `correction` setting to be on.

**How your mind feels** is for you to say: foggy, normal or sharp, with one click a day, and another click takes it back. Only you can know that, and a high score need not be a good day. After 14 rated days within three months, each with at least ten phrases, Mind says which of the four goes with your answers, or that none does. Your answers are saved with your stats, and `natterpad stats --json` shows them too.

To compare your last 50 words, they are kept in memory as numbers, which could be worked back into words by a program that can read Natterpad's memory. They are gone after a minute without talking. Turning `mind` off stops the measuring but keeps what was saved, your answers too. `natterpad stats --reset` deletes it, with all your other stats.

## Troubleshooting

- **Keys do nothing:** replug the dongle, or log out and back in, so the new permissions apply.
- **`AU05 microphone not present` in the log:** check that the dongle's microphone appears in your sound settings.
- **Cancel doesn't delete a word:** it sends Alt+Backspace to terminals and Ctrl+Backspace to other apps. If your terminal isn't recognised, add its name to `_TERMINALS` in `natterpad/linux/focus.py`.

## FAQ

### Do I need an Ulanzi Vibe Key?

No. Your own microphone and [a key you choose](#start-without-a-vibe-key) are enough. The Vibe Key adds a microphone you can hold close, and buttons for Enter and for deleting the last word.

### Does the Ulanzi Vibe Key work on Linux?

Yes. Linux sees it as a USB keyboard and microphone, and Natterpad adds hold-to-talk dictation. Ulanzi itself [lists only Windows and macOS](https://www.ulanzi.com/products/au05-vibe-key-ai-voice-input-keypad-i018). You still need Windows or macOS once, to [set up the keys](#set-up-the-ulanzi-vibe-key).

### Does the Ulanzi Vibe Key turn speech into text by itself?

No. It is a microphone with keys and a knob, and [needs voice typing software](https://www.ulanzi.com/products/au05-vibe-key-ai-voice-input-keypad-i018) on the computer. Natterpad is a free, offline choice.

### Does it work on Windows?

Yes, there is [an installer](#install-on-windows) for Windows 10 and 11. It has been used with a real keypad on one computer so far.

### Does it work on a Mac?

Yes, there is [an app](#install-on-a-mac) for Macs with Apple silicon. It hasn't been tried with a real keypad yet.

### Does it work offline?

Yes, once the speech model has downloaded. Your speech is never sent anywhere. There is no account, API key or subscription.

### Does it work on Wayland?

Yes, it was developed on GNOME with Wayland. It types through a kernel-level virtual keyboard (uinput) and doesn't rely on X11.

### Can I dictate to Claude Code, ChatGPT or my code editor?

Yes. It types like a normal keyboard, so it works wherever you can type. Hold your talk key and say your prompt, then press Enter, or Confirm on the Vibe Key, to send it. It writes down what you say, and has no spoken commands for writing code.

### Is Natterpad a free, offline alternative to Wispr Flow?

Yes, if you dictate in English. You can use your own microphone or the Ulanzi Vibe Key. Natterpad is free, open source and transcribes on your computer, while Wispr Flow's help pages say its [transcription needs internet access](https://docs.wisprflow.ai/articles/2772472373-what-is-flow). Natterpad has no phone app. [Handy](https://github.com/cjpais/Handy) is another free, open-source and offline choice.

### Is dictation faster than typing?

It was for the one person measured here, who spoke at 143 words a minute and types at about 60. [See the figures](#how-much-time-can-dictation-save), and run `natterpad stats` for your own.

### Can I whisper to it?

Yes. [Hold the microphone 3 to 5 cm from your mouth](#can-i-dictate-by-whispering). From further away, a voiceless whisper can be missed.

### Can I use it without an NVIDIA GPU?

Yes. Natterpad then uses the [CPU](#settings) by itself, with a smaller speech model. Words appear more slowly and are less accurate. AMD and Intel GPUs are not supported.

### Can I use another microphone or keypad?

Another microphone, yes: [choose a key on your keyboard](#start-without-a-vibe-key) and hold it to talk. Of the keypads, only the Ulanzi Vibe Key AU05 has its lights, battery and dial supported.

### Which microphone does Natterpad listen to?

The Vibe Key's button always means the Vibe Key. The key on your keyboard means the microphone that you choose beside **Its microphone** in the settings, or else the one in your computer's sound settings. Its name is in the toad's text and in the pop-up while you talk.

### Can I drop a phrase without a Cancel key?

On Windows and a Mac, `cancel-key` works from any keyboard, so set it to a key you have, such as `natterpad settings set cancel-key F10`. On Linux it only works on the keypad. In the pop-up you can switch to another window as soon as you let go: the phrase waits there, and is dropped after a minute.

### Which languages can I dictate in?

English only, with British spelling. For American spelling, choose **English (American)** in the settings, or run `natterpad settings set language american`. A word whose spelling depends on what you mean, such as check or cheque, stays as it was heard. So does a name with a capital letter in the middle of a sentence, and any word in your names list.

## Privacy and security

**Natterpad records only while you hold your talk key. The Vibe Key's button only ever records the Vibe Key. Another microphone is used only if you turn that on.**

- Audio is held in memory while a phrase is transcribed and is never saved to a file. The microphone closes a quarter of a second after you release the key. If a key sticks, it closes after 10 minutes with the Vibe Key, and after 3 minutes with another microphone.
- Unplugging the Vibe Key never switches to another microphone, and an update never turns one on.
- A microphone in the room also hears other people who are talking there, so tell them, or use one that is close to you. To go back to the Vibe Key only, choose **Off** beside **Hold to talk on my keyboard** in the settings. That also ends a recording that is still running.
- If you turn another microphone on, Natterpad uses the one you choose in its settings. If that is unplugged, it says so and records nothing. Without a choice, it uses the one in your computer's sound settings. When that changes, it says **Now using** and the name, and records nothing until you hold the key again. The settings show the names of all connected microphones, and only the one that is used or chosen is saved, in `microphone.json` next to your [settings](#settings), which on Linux and the Mac only you can read, because it can hold a person's name. It is never written to the log, and turning the key off deletes it.
- Windows and the Mac tell Natterpad only the names of microphones. If one is swapped for another with the same name, it doesn't notice. Of two with the same name, only the first can be chosen.
- On Linux, Natterpad never reads your keyboard for this. The desktop watches the key and tells Natterpad only that one was pressed, is still held or was let go, and when. The recording ends if you lock the screen, switch user or put the computer to sleep, as long as your system reports that through logind, which is part of systemd.
- Some of what was typed is remembered for a while, also only in memory. With the pop-up on GNOME that is the last 400 characters and where the dial has moved the cursor in them, to know how your next phrase fits into the sentence. It is forgotten a few minutes after you last dictated or used the keypad, or once Natterpad notices that you have used another key or the mouse, which it looks for when you next dictate or use the keypad, and for up to two minutes after a phrase if you use a key on your keyboard and a writing style. On Windows and the Mac it is what Natterpad typed in the last window it typed in, so that Cancel can delete whole words in terminals. That has no time limit: it is forgotten when you type on the keyboard, or when Natterpad next types or deletes in another window.
- For question and exclamation marks, how high and how loud your last 40 sentences were is remembered in memory until Natterpad stops. What is usual for you, just two numbers without any sound or words, is also saved in `voice.json` next to your [stats](#your-stats), so that it still knows you after a restart. It never leaves your computer. To make it forget, quit Natterpad and delete that file. With the `correction` setting off, the voice isn't measured at all. The `stats` setting makes no difference here.
- To know if you are writing an [email](#emails), Natterpad looks at the name of the program in front and the title of its window, but not with the `email` setting off, unless you have [writing styles](#writing-styles). They are never saved, logged or sent anywhere.
- With at least one [writing style](#writing-styles), which only Linux uses, Natterpad looks at that name and title while you speak and when a phrase is typed. If that app or website has a style for a person, it also asks what the text box in use is called, such as "Type a message to Mum". It never asks what is in the box. The answers are compared with your styles in memory, and never saved, logged or sent. Only `natterpad styles look` shows them, in your terminal.
- If you have chosen a key on your keyboard and dictate in an app that has a style, Natterpad also asks GNOME if anything was used, for at most two minutes after each phrase, or until you use something else or turn that key off. It asks about 20 times a second, and about 50 times while you hold the key. GNOME tells only when, never which key or what you clicked. In a test this took about 1.5% of one processor core, and 3.5% while the key was held.
- Your styles, which can hold names of people, are in `styles.txt` next to your [settings](#settings). If Natterpad made that file, only you can read it. The log gives the number of a line that isn't understood, but not what is in it.
- Writing styles need the desktop's [accessibility switch](#the-accessibility-switch), which lets any program that you run read what is in your apps. While it is on, Firefox also hands over parts of the page that nobody asked for. They pass through the memory of the program with which Natterpad asks about windows, with or without a style, and are not used.
- With the `learn` setting on, which it isn't by default, Natterpad counts in memory which words you [say twice in a row](#keep-what-you-say-twice). It saves such a word only to ask you about it, and to remember your answer.
- [Usage stats](#your-stats) are numbers only, and are never sent anywhere.
- With the `mind` setting on, which it isn't by default, [your hesitation and word variety](#your-mind) are measured, and you can say how your mind feels. Only numbers are saved, on your computer. Your last 50 words are kept in memory as numbers until you haven't talked for a minute.
- The network is used only to download the speech model from Hugging Face and, on Windows with an NVIDIA GPU, NVIDIA's libraries from PyPI, and to look for [updates](#updates) on GitHub, which you can turn off. The default models and the libraries are pinned to one version.
- If you switch to another window mid-phrase, typing pauses. At most the rest of one word goes into the other window. Tabs and text boxes in the same window are not told apart. Come back within a minute of releasing the key and the missing words are typed. With the pop-up, the phrase waits there even if you dictate in another window meanwhile, and it is already corrected. With live typing, starting a new phrase in another window drops the rest of the old one, and after you come back the final correction happens only in terminals, because clicking back into other apps can move the cursor.
- The pop-up corrects a phrase before any of it is typed. With live typing, if you use the keypad, keyboard or mouse just before the final correction, for example by pressing Backspace early, the correction is skipped and your text stays as it was typed. The space after it can be missing too, because adding one could land in the wrong place. On Linux, for the keyboard and mouse this needs GNOME, which tells Natterpad when they were last used but not what was pressed.
- With live typing on Linux, Natterpad can't tell if you press Enter on another keyboard, move the cursor or change browser tabs while you are still talking or while the correction is being typed, so the correction could then edit the wrong text.
- On Linux, window switching is noticed only in apps that report focus through the desktop's accessibility service.
- On Windows, every key press passes through Natterpad so it can catch F13, F14 and the key on your keyboard if you chose one. It also holds back Enter while a phrase is on its way. Other keys are never stored or logged. It notes only that one was pressed, so the correction can be skipped. The log says when your talk key goes down and up. While `dial` is `word`, Windows also tells it which keyboard each key came from, so that it knows the keypad's dial from your arrow keys. If a program sent an arrow key, Natterpad checks the names of the running programs for Ulanzi Studio, and never keeps or logs them. Programs that you run can also press F13 and so start a recording of the Vibe Key, which the toad shows as usual. They can't press the key for another microphone.
- On a Mac, Natterpad takes only F13, F14 and the key on your keyboard if you chose one. macOS also tells it about other key presses, which are never delayed, stored or logged. It notes only that one was pressed. The log says when your talk key goes down and up.
- On a Mac, the Accessibility permission would also let Natterpad control other apps, so install only a copy from this repository. The app has no Apple developer signature, so another program you run could change its files and use its permissions.
- On a Mac, if an app doesn't report its windows, Natterpad can't tell them apart, so typing doesn't pause when you switch between them.
- If you [connect an AI agent](#teach-it-your-project-names), it can read your list of names, with the words you keep twice, and suggest changes to the names, which you accept or refuse in Natterpad's window, and may send what it reads to the company that runs it. On Linux it can also suggest a [writing style](#let-your-ai-agent-suggest-a-style) for a person that it names itself. That name is kept on your computer until you answer, or for a day if you say no or nothing. The agent isn't told which styles you have or whom you write to. Within a day, it can work out how you answered a suggestion, also one from another agent. It can't reach the microphone, your dictated words, stats, settings or writing styles through this. The server uses only its app's input and output, opens no network connection, and runs only while that app does. It isn't connected unless you set it up.
- The pop-up shows your words on screen, so screen sharing and screenshots can capture them. On Linux, other X11 programs can read them too.
- On Linux, the udev rule lets programs run by the logged-in user read the keypad and create virtual keyboards. Any of that user's programs could then send keystrokes. The rule also opens the keypad's settings interface, so they could change its keys and settings too, and possibly replace its firmware. Such changes could stay in the keypad after Natterpad is removed. Natterpad only asks it for the battery level and, unless `lights` is `unchanged`, reads and sets its lights.

Please report security problems [privately](SECURITY.md).

## Uninstall on Linux

```bash
systemctl --user disable --now natterpad
rm -r ~/.config/systemd/user/natterpad.service*
rm ~/.local/bin/natterpad
rm -r ~/.local/share/natterpad ~/.local/share/applications/io.github.sir_flynn.natterpad.desktop
rm -r ~/.local/state/natterpad ~/.config/natterpad  # your stats, names, writing styles, settings and choice of microphone
sudo rm /etc/udev/rules.d/70-natterpad.rules
gnome-extensions uninstall natterpad@sir-flynn.github.io  # on GNOME
```

If you used [a key on your keyboard](#start-without-a-vibe-key) on GNOME, it also remembers that you agreed to it. This shows which apps have such keys:

```bash
dconf read /org/gnome/settings-daemon/global-shortcuts/applications
```

To forget Natterpad's, write that list back without `io.github.sir_flynn.natterpad` using `dconf write`, and then run:

```bash
dconf reset -f /org/gnome/settings-daemon/global-shortcuts/io.github.sir_flynn.natterpad/
```

Then delete this folder and restart the computer, which removes the remaining keypad permission. The speech model is in `~/.cache/huggingface/hub`.

## Development

```bash
./run.sh                                  # run in the foreground (stop the service first)
uv run python -m unittest discover tests  # run the tests
uv run python -m docs.images.pages        # draw the pictures of the window again (Linux)
```

On Windows and Mac, `uv run python -m natterpad` runs it from source. On a Mac, your terminal app then needs the permissions. [CI](.github/workflows/ci.yml) builds the Windows installer with PyInstaller and Inno Setup, and the Mac app with PyInstaller. [RELEASING.md](RELEASING.md) says how to publish a version.

Issues and pull requests are welcome. [IDEAS.md](IDEAS.md) lists things worth trying.

## License

[MIT](LICENSE). The list of British and American spellings is made from VarCon, which has [its own licence](LICENSE-spellings).
