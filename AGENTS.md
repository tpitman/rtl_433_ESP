# Agent rules for this repo

## Where to record how-to information
- Save anything about how to do things in this project (commands, workflows, conventions, lessons learned) in files in this repo, not in the agent's own memory storage.
- Hardware work (board, scripts, fab outputs): `example/OOK_Receiver/hardware/NOTES.md` (history and lessons) and `example/OOK_Receiver/hardware/README.md` (how to build and order).
- Rules for agents (this file): add them here.
- Reason: the workspace files are the source of truth, so anyone can rely on them without the agent's private state.

## Protected files
- `example/OOK_Receiver/hardware/ordered_*/` are exact copies of boards ordered from JLCPCB. Never edit, overwrite or delete them. Before any clean build (`build` task, which deletes `build/`), make sure the board you care about is saved in a new `ordered_<date>_<time>/` folder.
- Do not use git to find out which build was ordered; the owner does not rely on git for that. Ask for the order time and compare file timestamps.

## Editing files
- The user edits files in the IDE while working (for example turning a firmware check on and off for a test). Always re-read the current file contents right before editing, and again afterwards to confirm the change. Never edit from an earlier read.
- Do not run an edit and a view of the same file in the same batch; the view can run first and show the old text.

## Asking questions
- Do not use popup question forms (the ask_user tool). Post questions as a numbered list in the chat text; the user answers by number.

## Running commands
- Use the built-in tools instead of the shell where possible: grep to search, glob to find files, view to read, edit and create to change files.
- Commands that need a permission prompt for each call are not wanted. Keep shell commands simple and single-purpose, with no `;` or `&&` chains, no `awk`/`sed` pipelines, and no searches over `/Applications`.
- Goal: as few permission prompts as possible, and never ask twice for something already approved.
  - Reuse the exact same command text every time, so one approval covers repeat runs.
  - Run builds and checks only through the task runner, run directly (never through `/bin/sh`, so one approval of `run.sh` covers every task): `/Users/tpitman/Projects/Holley/HolleyFirmware/TPMS/rtl_433_ESP/example/OOK_Receiver/hardware/scripts/run.sh <task>` where task is `verify`, `build`, `build-keep`, `fab`, `view`, `compare`, `netlen`, `rfzone` or `brief`. Do not run `python3 verify.py` or the KiCad Python directly.
  - That command must stand alone: no `cd`, no `;`, `&&` or `|`, no `grep`/`sed`/`head` after it. If the output is too long, add a task to `run.sh` that filters it (see `brief`), and read files with the grep and view tools. Mistake made on 2026-11-09 by chaining `cd ... && grep ...; run.sh build | sed | grep`, which prompted every time.
  - Use `run.sh brief` for rebuild-and-check loops: it writes the full log to `hardware/build_last.log` and prints only failures and the RF and connector lines.
  - `run.sh` has a fixed list of tasks. Add a new task by editing `run.sh` (it shows in git), never by putting ad-hoc commands in a script.
  - Put any multi-step procedure in a script in the repo and run that one script, instead of ad-hoc shell.
  - Do not use `cd` in front of a command. Give the script's full path.
  - Do not use commands that delete or write outside the repo.
- Stay inside the workspace: reads and edits outside it prompt every time. Prefer footprints and data that are already in the repo (`hardware/footprints/`, `hardware/build/`). If a KiCad library file outside the repo is needed (`/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/`), read only that one file and say so first.
- Avoid web fetches unless they are needed, since they also prompt.
