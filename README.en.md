English | [Русский](README.md) | [Website](https://ilz84.github.io/TEDDY/index.en.html)

# TEDDY — grow your own AI helper

TEDDY is a "starter": a minimal working AI pet that a school student aged 11–14 grows level by level. The child goes from the first command in a terminal to a personal agent with tools and memory.

Levels 0–9 are ready today: the full path from the first command to a personal agent with a brain, tools, memory, character, and a pet passport. What comes next is an **optional continuation** (levels 10–12): Teddy remembers facts about you, searches through its own files, and solves a task with several tools at once. After that, you can keep growing it yourself — adding tools and new skills.

**Project site:** <https://ilz84.github.io/TEDDY/index.en.html> — a one-page landing with a live ASCII animation of the pet. Local copy: [docs/index.en.html](docs/index.en.html).

<p align="center">
  <a href="https://ilz84.github.io/TEDDY/index.en.html"><img src="docs/screenshot.svg" alt="Teddy in the terminal: a smiling bear cub next to its teen and cryptic stages; levels 0–9" width="760"></a>
</p>

## Quick start

### English interface

The interface is Russian by default. To switch menus and hints to English, run
`TEDDY_LANG=en python start.py` (in PowerShell set `$env:TEDDY_LANG="en"` first)
or put `"lang": "en"` in `config.json`. The demo brain's chat replies and the
quests are still in Russian.

### If you are new to the terminal

A terminal is a window where the computer runs commands that you type as text.
For example, the command `python start.py` means "run the program
`start.py`". Mistakes are not a problem: the project does not change anything
on the computer, and you can always close the window and start again.

### You downloaded the zip — what next

1. Open the project page: <https://github.com/Ilz84/TEDDY> and click
   **Code → Download ZIP**. If the link does not open, ask your teacher or
   another adult for the archive.
2. Right-click the downloaded file → **"Extract All…"**.
   On a phone, long-press the archive in the Files app → **"Extract"**.
3. Open the folder that contains `start.bat` and `start.py`. If the archive
   unpacked into another folder (`TEDDY-master`), go into it.
4. Choose your system: Windows, Android, or Linux/macOS.

Do not start `start.py` by double-clicking — on Windows use `start.bat` for that.

### Windows

1. Double-click `start.bat`. A black window opens — that is the terminal.
   If the window flashes and closes at once, Python is probably not installed:
   ask an adult to download it from python.org and install it with the
   **Add to PATH** checkbox ticked, then run `start.bat` again.
2. If you need to open a terminal by hand: open the project folder in File
   Explorer, type `cmd` in the address bar, and press Enter. Then:
   `python start.py doctor` checks the setup, `python start.py` starts the game.
3. In the chat, type the Russian word for "hello" — Teddy replies. To exit, type
   the Russian word for "exit". The exact phrases are in the
   [Russian README](README.md).
4. See your level and a hint with `python start.py check`.

### Android (Termux)

1. Install **Termux** from F-Droid (the Google Play version is outdated).
2. Open Termux and run these lines one at a time:

   ```
   pkg update
   pkg install python
   termux-setup-storage
   ```

   When asked about file access, answer "Allow".
3. Go to the project folder. Usually the download is in Downloads:

   ```
   cd ~/storage/downloads/TEDDY-master
   ```

   If the folder has another name, `ls ~/storage/downloads` shows what is there.
4. Run the installer, then the game:

   ```
   bash install.sh
   python3 start.py
   ```

### Linux and macOS

Python 3.10+ is usually already installed. Open a terminal in the project folder
(in a file manager: right-click → "Open in Terminal") and run:

```
python3 start.py
```

The helper installer checks Python and, if needed, offers to install it (only
with your confirmation), then runs a self-check:

```
bash install.sh          # install + self-check
bash install.sh --check  # check only, change nothing
```

The same in one command: `./start.sh`.

### Portable Windows build (zip without installing Python)

Build a zip that works on a "clean" Windows — with Python inside
(you need any Python 3.10+ and internet access to download Python while building):

```
python tools/build_windows.py
```

Result: `teddy-portable-win64.zip` plus a file with its SHA256 checksum in the
`.dist/` folder. The child only needs to unzip the archive, open the `teddy`
folder, and double-click `start.bat` — no Python installation needed.

Windows may show a blue SmartScreen window ("Windows protected your PC") —
this is a normal reaction to a new program: **"More info" → "Run anyway"**.
If the file "will not open", open the properties of the downloaded zip, tick
**"Unblock"**, and unzip it again.

## Commands

| Command | What it does |
|---|---|
| `python start.py` | talk to Teddy |
| `python start.py check` | check the current level |
| `python start.py status` | level, badges, and a hint |
| `python start.py brain` | connect a brain (demo / Ollama / cloud) |
| `python start.py tools` | show Teddy's tools |
| `python start.py character` | set the name and character |
| `python start.py passport` | create the pet passport |
| `python start.py pet` | show and rename the pet |
| `python start.py expressions` | show facial expressions: smile, wink, ears, blink |
| `python start.py migrate` | upgrade the `state.json` format (with a backup) |
| `python start.py reset` | reset progress (with a backup, asks for confirmation) |
| `python start.py export` | save progress and the passport to `teddy_home/` |
| `python start.py report folder` | class statistics for the teacher (file in `teddy_home/`) |
| `python start.py doctor` | check that everything is ready to play |
| `python start.py help` | help |
| `python start.py --selftest` | project self-check |

In the examples above, `python` is the command on Windows. On Android, Linux,
and macOS it is usually written as `python3` (for example,
`python3 start.py check`). To see all commands: `python start.py help`.

On the very first run, Teddy sets up the brain itself: if Ollama is running on
the computer, it turns it on; otherwise it starts demo mode (no internet).
You can set up the brain by hand at any time: `python start.py brain`.

## If something does not work

New to the zip archive? First see the "You downloaded the zip — what next"
section above.

| Symptom | What to do |
|---|---|
| The window flashed and closed | Python is not installed — see "Windows" above; check the **Add to PATH** checkbox. |
| `python: command not found` | Try `python3` instead of `python`; on Windows use `py -3`. |
| `No such file or directory` | The terminal is not in the right folder — go to the folder that contains `start.py`. |
| The antivirus complains about `start.bat` | Run `python start.py` by hand (see "Windows", step 2). |
| You do not know what to type | Type `help` in the chat or `python start.py help`. |

Run doctor — it checks Python, the files, the assets, and the brain, and
explains in Russian what is wrong:

```
python start.py doctor          # just check
python start.py doctor --fix    # repair damaged config/state/memory
```

Damaged files are not deleted: they are moved to `*.json.bak`, and TEDDY
creates new ones with default settings.

## Levels

- **0 "Awakening"** — talk to Teddy.
- **1 "Home"** — create `teddy_home/address.txt`.
- **2 "Diary"** — create `teddy_home/diary.txt`.
- **3 "Spark"** — write your first program, `teddy_home/hello.py`.
- **4 "Helper"** — make `teddy_home/helper.py` with a function and a loop.
- **5 "Mind"** — connect a brain: `python start.py brain`.
- **6 "Maker"** — ask Teddy to do some math, using a Russian request for "calculate 2+2" (the exact phrase is in the [Russian README](README.md)).
- **7 "Pilot"** — a two-step task, "calculate 2+2 and 3+3" in Russian (the exact phrase is in the [Russian README](README.md)).
- **8 "Character"** — set the name and character: `python start.py character`.
- **9 "Keeper"** — create the pet passport: `python start.py passport`.

The quests live in `quests/`. Run your own programs like this:

```
python3 teddy_home/hello.py     # Termux/Linux
python teddy_home\hello.py      # Windows
```

## The pet

On the first run, Teddy asks for the pet's name and species. The bear is ready
now; the cat, the fox and the bird will come later.

The pet grows together with the level:

- **baby** — levels 0–2;
- **teen** — levels 3–5;
- **cryptic** — levels 6+ (that final form).

In the terminal the pet is drawn with ASCII animation. To turn it off or force
it on: `TEDDY_ASCII=0` / `TEDDY_ASCII=1`
(on Windows: `set TEDDY_ASCII=0`).

If you need a calm mode, run `python start.py --plain`: no color, no animation,
and simple symbols. You can also turn it on permanently with the block
`"display": {"color": "mono", "animation": "off", "glyphs": "ascii"}` in
`config.json` (the value `auto` restores the previous behavior). More details
(in Russian): [docs/teacher-guide.md](docs/teacher-guide.md).

The pet can show facial expressions: ask in the chat (in Russian) to "smile",
"wink twice with the right eye", "wave its ears", or "blink" — the exact phrases
are in the [Russian README](README.md). With a real brain (Ollama or cloud),
this works through the tool call `teddy_set_expression` — the child sees how an
AI calls tools. To see all expressions at once: `python start.py expressions`.

## For teachers

- **Teacher guide (in Russian):** [docs/teacher-guide.md](docs/teacher-guide.md) — 9 lessons of 45 minutes, no admin rights, with a term plan and a parent FAQ.
- **School checklist (in Russian):** [docs/school-checklist.md](docs/school-checklist.md) — what to check before a lesson.
- **Accessibility (in Russian):** [docs/teacher-guide.md](docs/teacher-guide.md) — large font, contrast, no-animation mode, and weak PCs.
- **Class statistics:** collect the students' `progress.json` files into one folder and run `python start.py report folder` — an offline table of levels and hints, with no names and no network.
- **Privacy:** [PRIVACY.md](PRIVACY.md) (in Russian) — the project does not collect data.
- **Licenses:** code — [MIT](LICENSE), content — CC BY-SA 4.0.

Most repository documents are currently in Russian; the links below point to
the Russian originals unless an English version is noted.

## Teddy's brain

Settings live in `config.json` (created on the first run). The easiest way to
connect a brain is the wizard:

```
python start.py brain
```

It offers three options:

- `backend: "mock"` — the demo brain, the default, works without internet.
- `backend: "ollama"` — a local model (for example, `qwen3.5:4b`).
- `backend: "cloud"` — any OpenAI-compatible API (an adult enters the key).

The wizard saves the settings and checks that the brain responds.

## Privacy

No accounts, no telemetry, and no data collection. Everything works locally;
the network is needed only for the cloud "brain".

## License and attribution

- Code: [MIT](LICENSE). Content: CC BY-SA 4.0 (see [NOTICE](NOTICE) and [LICENSE-CONTENT](LICENSE-CONTENT)).
- Brand and rules for using the name: [BRAND.md](BRAND.md).
- Preliminary name check and similar projects: [docs/trademark-check.md](docs/trademark-check.md).
- Author: Ilya Sergeevich Khimin (`Ilz84`).
- How to cite: [CITATION.cff](CITATION.cff).
- Privacy: [PRIVACY.md](PRIVACY.md).
- How to help the project: [CONTRIBUTING.md](CONTRIBUTING.md).
- Development with AI agents: [AGENTS.md](AGENTS.md) and [AGENT_TEAM_PROMPT.md](AGENT_TEAM_PROMPT.md) (coordination, branches, task registry).
- Roadmap: [ROADMAP.md](ROADMAP.md).
- Community rules: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

This English README is a translation and an adaptation of the original
[README.md](README.md) (Russian). It is distributed under the same Creative
Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0) license:
please keep the author credit (Ilya Sergeevich Khimin, `Ilz84`) and a link to
the original project <https://github.com/Ilz84/TEDDY>.
