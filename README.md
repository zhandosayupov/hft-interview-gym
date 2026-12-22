# HFT Interview Gym

[![ci](https://github.com/zhandosayupov/hft-interview-gym/actions/workflows/ci.yml/badge.svg)](https://github.com/zhandosayupov/hft-interview-gym/actions/workflows/ci.yml)

A Claude-run mock-interview environment for HFT C++ roles. Claude plays the
interviewer in English (voice and text), writes the problem and the tests,
watches your code through a sandboxed local MCP server, builds with
ASan/UBSan/TSan and saves a strict report. A local CoderPad-style page lets you
edit and run Build & Test yourself. **You write the solution; no tool can write
it for you.**

What Claude can and cannot do here, with sources and our own test results:
[`docs/capabilities.md`](docs/capabilities.md).

## How a session runs

Two ways to run it; both use the same MCP server, protocol and session files.

### Option A: Claude Desktop, Chat tab (tested)

Tested on Windows 10 + inbox WSL2 + Claude Desktop (Microsoft Store), 2026-11-19.
The hft-gym tools work in Claude Desktop **text** chat but are usually **not
available in voice mode** ([anthropics/claude-ai-mcp#661](https://github.com/anthropics/claude-ai-mcp/issues/661)),
so a session is a hybrid inside one project chat:

| Phase | Mode | What happens |
|---|---|---|
| 0. Setup | text | Interviewer creates the session and the tests; the problem stays hidden |
| 0.5. Introduction (5–8 min) | voice | About you, a performance-critical project, why HFT, one behavioural question |
| 1. Clarification & approach | voice | You ask questions, state approach and complexity before coding |
| 2. Coding | voice + **pad** | You code in the pad (or VS Code) and press Build & Test; runs are recorded |
| 3. Follow-ups | voice | Cache lines, memory order, allocation, benchmarking… |
| 4. Review & report | text | Final build, verbatim transcript, `report.md` with scores and rewrites |

The interviewer protocol ([`docs/interviewer.md`](docs/interviewer.md)) tells
Claude when to ask you to switch modes.

### Option B: Claude Code voice call (new, not yet tested here)

Since 2026-12-15 Claude Code has two-way voice calls in Desktop and on the web (beta,
[changelog](https://claude.com/changelog/voice-conversations-in-claude-code)). The call
passes your requests to the session, so the whole interview could stay in voice.
The docs do not say whether calls work in a **WSL** session. Five-minute test:

1. Update Claude Desktop → **Code** tab → new session → WSL → this folder.
2. Approve the `hft-gym` server when asked (it comes from `.mcp.json`).
3. Press **Talk to Claude** and say: "Do the gym health check, then run the build for
   the latest session."
4. In WSL run `python -m gym calls`. If `gym_ping` and `build_and_test` are listed, use
   this option. If only the MCP server is missing, Claude Code can still run
   `python -m gym build` itself. If there is no call button, use option A.

## Architecture

```
Windows                                    WSL2 Ubuntu (~/projects/hft-interview-gym)
┌──────────────────────────────┐   stdio   ┌─────────────────────────────────────────┐
│ Claude Desktop, Chat tab     │──wsl.exe──│ gym.server (MCP, Python)                │
│  project "HFT Interview"     │           │  ├ start_session / write_scaffold_file  │
│  text: tools · voice: talk   │           │  │   (problem.md, tests/, bench/ only)   │
└──────────────────────────────┘           │  ├ session_snapshot / read_file         │
┌──────────────────────────────┐   HTTP    │  ├ build_and_test / verify_scaffold     │
│ Browser: localhost:8765      │──────────▶│ gym pad (candidate editor)              │
│  problem · editor · Build    │           │  └ writes solution/** only              │
└──────────────────────────────┘           │ save_transcript → metrics.json          │
┌──────────────────────────────┐           │ save_report / progress_history          │
│ VS Code (Remote - WSL), opt. │──edits───▶│ sessions/<id>/solution/                 │
└──────────────────────────────┘           └─────────────────────────────────────────┘
```

Why this shape:
- It works the same from the Chat tab and from Claude Code (`.mcp.json`), so the
  voice feature that works best can change without changing the gym.
- A local MCP server gives the chat file, git and build access, and lets the
  code itself enforce "the interviewer cannot touch `solution/`".
- The pad gives you a Build & Test button, so builds don't need the tools that
  voice mode lacks. Every run lands in `session.json`, where the interviewer reads it.
- Computer use is not used: files + `git diff` + compiler output are more
  reliable than screenshots, and nothing here needs it.

## Repository layout

| Path | Purpose |
|---|---|
| `gym/` | Python package: sandbox policy, sessions, builds, metrics, reports, MCP server, pad |
| `gym/pad.py`, `gym/pad.html` | Local candidate pad (`python -m gym pad`) |
| `cmake/GymSession.cmake` | Shared flags: C++23, warnings, asan/tsan/release/debug, GoogleTest, Google Benchmark |
| `template/session/` | Copied for each session: `CMakeLists.txt`, `CMakePresets.json`, `solution/`, `tests/`, `bench/` |
| `sessions/<date>-<slug>/` | One interview: `problem.md`, your `solution/`, tests, `session.json`, `transcript.json`, `metrics.json`, `report.md/json` |
| `docs/interviewer.md` | Interviewer protocol, rubric, weakness tags, problem pool (served by `begin_interview`) |
| `docs/capabilities.md` | What Claude can/can't do here; Stage 0 results |
| `.claude/settings.json`, `CLAUDE.md` | Rules for Claude Code in this repo (edits to `solution/` denied) |
| `.mcp.json` | Starts the MCP server for Claude Code through `scripts/run-server.sh` |
| `.gym/calls.jsonl` | Local log of MCP calls: tool, time, error; never arguments (gitignored) |
| `scripts/` | `setup-wsl.sh`, `check-env.sh`, `print-desktop-config.sh`, `run-server.sh` |
| `tests/` | pytest suite incl. real CMake/Ninja builds under GCC and Clang |

## Setup (Windows 10/11 + WSL2)

**Subscription.** Voice mode works on all plans; local tools, Opus in voice and
hour-long sessions need a paid plan (Pro is enough; Max if you hit limits).

1. **WSL2 + Ubuntu 24.04** (PowerShell as admin), then reboot:
   ```bash
   wsl --install -d Ubuntu-24.04
   ```
   The old inbox WSL (where `wsl --version` says "invalid option") works for
   everything here, including localhost forwarding for the pad.
2. **Clone** into the Linux filesystem (not `/mnt/c`):
   ```bash
   mkdir -p ~/projects && cd ~/projects && git clone https://github.com/zhandosayupov/hft-interview-gym && cd hft-interview-gym
   ```
3. **Install** (apt toolchain, venv, test suite; ends with `passed` and `Done.`):
   ```bash
   bash scripts/setup-wsl.sh
   ```
   If apt crawls at a few KiB/s, your route to `archive.ubuntu.com` is slow;
   point `/etc/apt/sources.list.d/ubuntu.sources` at a nearby mirror (keep a `.bak`).
4. **Verify** (read-only; compiles and runs tiny ASan/UBSan/TSan programs):
   ```bash
   bash scripts/check-env.sh
   ```
   `[opt]` lines (WSLg, sox) are only for the Claude Code `/voice` fallback.
5. **Connect Claude Desktop.** Print the entry and merge it into `mcpServers`:
   ```bash
   bash scripts/print-desktop-config.sh
   ```
   The config file is
   - standard installer: `%APPDATA%\Claude\claude_desktop_config.json`
   - Microsoft Store: `%LOCALAPPDATA%\Packages\AnthropicPBC.Claude_*\LocalCache\Roaming\Claude\claude_desktop_config.json`

   Then **fully quit** Claude Desktop (tray icon → Quit) and start it again.
   Then check the whole chain (server, `wsl.exe` launch, Desktop config, ASan and TSan
   builds). It changes nothing in the repo or on Windows:
   ```bash
   .venv/bin/python -m gym doctor
   ```
6. **Claude Desktop → Chat → Projects → New project "HFT Interview"**. Paste as project
   instructions what this prints (in chat the tools are *deferred*, a keyword search can
   miss them, so the text selects them by exact name):
   ```bash
   .venv/bin/python -m gym instructions
   ```
   Turn off unrelated connectors in this project so the interviewer stays on task.
   **After an update that adds tools (such as v0.3), paste the instructions again.**
7. **Optional: VS Code.** Install the **WSL** extension, run
   `code ~/projects/hft-interview-gym` from Ubuntu, then add **clangd** and
   **CMake Tools** in the WSL remote. Each session has its own `CMakePresets.json`
   and `compile_commands.json`.

## Running an interview

1. In WSL: `cd ~/projects/hft-interview-gym && source .venv/bin/activate && python -m gym pad`,
   then open <http://localhost:8765> in the Windows browser.
2. Claude Desktop → project "HFT Interview" → **new chat, text**:
   "Start an easy DSA interview." (or name a track: `cpp`, `concurrency`,
   `low-latency`, `systems`, `networking`, `system-design`; difficulty
   `easy`/`medium`/`hard`).
3. When setup is done, switch to **voice**: introduction, then the problem.
   Refer to tools in plain words ("build and test"), not snake_case names —
   speech-to-text mangles them.
4. Code in the pad, press **Build & Test** (Ctrl+Enter). Talk through it.
5. Switch back to **text** for review: "Build, save the transcript and write the report."
6. Commit the session (`git add sessions/<id> && git commit`). MCP tools never commit.

## Local pad (CoderPad-style)

`python -m gym pad` (inside WSL, from the repo root) serves <http://127.0.0.1:8765>:
problem on the left, C++ editor for `solution/` on the right (no autocomplete,
like a real interview pad), **Build & Test** buttons (ASan / TSan / Release), a
timer. Ctrl+S saves, Ctrl+Enter builds; files are saved before every build.
Every run is recorded in `session.json`, and the interviewer reads it.

Limits: the page writes **only** `solution/**` C++ sources (enforced in
`gym/workspace.py`); it binds 127.0.0.1, rejects foreign `Host`/`Origin`
headers and requires a custom header for writes and builds. The editor and the
Markdown renderer load from cdnjs; offline you get a plain text area. If you also
edit in VS Code, press **Reload** in the pad first.

## Stages

| Stage | What | Status / exit test |
|---|---|---|
| **0. Feasibility** | Text chat calls a tool; voice mode calls a tool; fillers survive transcription; no interruptions on pauses | **Done 2026-11-19**: text ✅, voice ❌ unreliable, fillers partly dropped (metrics are a lower bound), no interruptions. Details in `docs/capabilities.md`. |
| **1. Build loop** | `python -m gym build` / pad on a session; open it in VS Code | asan preset passes; clangd has no red squiggles. |
| **2. First full interview** (easy DSA) | "Start an easy DSA interview." Follow all phases | `report.md` exists with scores, rewrites, metrics. |
| **3. Concurrency** | Medium SPSC queue / seqlock with the `tsan` preset | TSan run recorded in `session.json`. |
| **4. Routine** | 3–4 sessions/week, mixed tracks; review `python -m gym history` | Recurring weakness tags shrink over 2–3 weeks. |
| **5. Optional** | Benchmarks (`run_benchmark`), system-design sessions (no code) | — |

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Chat says the hft-gym tools are unavailable | They are deferred. Ask it to load them with the exact `select:` line printed by `python -m gym instructions`. Check it is a chat **inside the project**, in the **Chat** tab (not Cowork). |
| Voice mode has no tools | Known Desktop bug ([#661](https://github.com/anthropics/claude-ai-mcp/issues/661)). Use the hybrid flow and the pad. |
| Anything else, or after an update | `python -m gym doctor` names the broken link. |
| "a build … is already running" | The pad and Claude share one build directory. Wait for the first build. |
| `session_id: Field required` | Old server. Session tools take `gym_session` (the chat bridge drops `session_id`). Pull, then fully quit and restart Desktop. |
| `mcp-server-hft-gym.log` shows no `tools/call` | Desktop does not log chat-originated calls there. Run `python -m gym calls`: every call that reached the server is there. |
| Logs location | Standard install: `%APPDATA%\Claude\logs\`; Store: `%LOCALAPPDATA%\Packages\AnthropicPBC.Claude_*\LocalCache\Local\Claude\logs\` (`main.log`, `mcp.log`, `mcp-server-hft-gym.log`). |
| Pad page doesn't open from Windows | Check `curl http://localhost:8765/api/sessions` in PowerShell. If localhost isn't forwarded, run `python -m gym pad --host 0.0.0.0 --allow-host <WSL IP>` and open `http://<WSL IP>:8765`. |

## Fallback: no voice at all

Text chat in the project + OS dictation (Windows: **Win+H**): tools work, you
still speak; you read Claude's answers instead of hearing them. The Claude Code
CLI `/voice` route (`claude` in WSL) is dictation-only too and needs WSLg, which
the inbox WSL lacks; `CLAUDE.md` and `.claude/settings.json` keep the same rules there.

## Daily use

From the repo root with the venv active (`source .venv/bin/activate`):

```bash
python -m gym sessions          # list sessions
python -m gym pad               # CoderPad-style editor + Build & Test on http://127.0.0.1:8765
python -m gym build             # build + test latest session (asan)
python -m gym build <id> --preset tsan
python -m gym doctor            # check the whole chain (~30 s, --skip-build for ~3 s)
python -m gym calls             # MCP calls that reached the server
python -m gym history           # progress table + recurring weaknesses
python -m pytest -q             # gym self-tests (add -m "not cpp" for the fast subset)
```

## Safety guarantees (and their limits)

- Enforced in code (`gym/workspace.py`, tested): paths resolved and confined to the
  repo (symlink escapes rejected); the interviewer writes only `problem.md`,
  `notes.md`, `tests/**`, `bench/**`; no overwrite without `overwrite=true`; no
  delete/commit/push tools; git access is `status/diff/log` only; build/test steps
  have timeouts that kill the whole process group (deadlocked tests can't hang the session).
- `read_file` / `list_files` refuse `.git`, `.venv` and `.gym`.
- `verify_scaffold` needs a reference solution from Claude. It is built in a temporary
  directory and never saved, but Claude's app can show tool arguments: **do not expand
  that tool call** or you will see a solution.
- The pad is the candidate's editor: it writes only `solution/**` C++ sources and is
  never exposed through MCP; it is local-only (see above).
- Claude Code fallback: `Edit` deny rules cover Claude's file tools and recognised
  shell writes, but per Anthropic's docs they are **not** a hard boundary against
  arbitrary subprocesses. The MCP path is the stricter one.

## License

[MIT](LICENSE)
