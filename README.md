# HFT Interview Gym

[![ci](https://github.com/zhandosayupov/hft-interview-gym/actions/workflows/ci.yml/badge.svg)](https://github.com/zhandosayupov/hft-interview-gym/actions/workflows/ci.yml)

A Claude-run mock-interview environment for HFT C++ roles. Claude plays the
interviewer in English (voice and text), takes a problem with proven tests from the bank
or writes a new one, watches your code through a sandboxed local MCP server, builds with
ASan/UBSan/TSan and saves a strict report. A local CoderPad-style page lets you
edit and run Build & Test yourself. **You write the solution; no tool can write
it for you.**

What Claude can and cannot do here, with sources and our own test results:
[`docs/capabilities.md`](docs/capabilities.md).

## Quick start (after [Setup](#setup-windows-1011--wsl2))

```bash
cd ~/projects/hft-interview-gym && .venv/bin/python -m gym pad
```

Open <http://localhost:8765> in the Windows browser.

1. **New session** → pick one of 18 ready problems, or "Surprise me", or your own.
2. **Voice interview** → *Copy interview brief* → paste it as text into a new Claude chat,
   send it, then turn on voice and talk.
3. Code in the pad and press **Build & Test** (Ctrl+Enter). When the interviewer should see
   the code: *Copy code + results* → paste, and go on by voice.
4. At the end: *Copy review request* → paste → copy Claude's whole answer back into the pad →
   **Save review**. The scored report opens in the pad and counts in `python -m gym history`.

## Four ways to run the interview

| | Voice | Claude sees your code | Status |
|---|---|---|---|
| **V. Voice + remote connector** | yes, start to report | always | The connector call from voice was tested with a ping-only server (2026-12-24); a full spoken interview not yet |
| **A. Pad + any Claude chat** (above) | yes | when you paste it | Needs only documented features: text and voice can be mixed in one chat. No MCP. |
| **B. Claude Code voice call** | yes | always | Documented; in a WSL session not yet tested |
| **C. Desktop Chat + MCP** | talk only, tools in text | in text mode | Tested 2026-11-19 |

All use the same problems, session files and reports.

### Option V: the whole interview by voice

Voice mode calls **remote** connectors, so the gym gets a temporary public HTTPS address,
protected by a key. No domain is needed.

1. First Ubuntu window. This starts the pad too, so stop a pad that is already running:
   ```bash
   cd ~/projects/hft-interview-gym && .venv/bin/python -m gym remote
   ```
2. Second Ubuntu window: a free Cloudflare quick tunnel
   ([docs](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/)).
   ```bash
   ~/cloudflared tunnel --protocol http2 --url http://127.0.0.1:8766
   ```
3. Claude → connectors → **+ Add** → **Add custom connector** → the tunnel address plus `/mcp` →
   **Sign-in method: API key** → paste the key from the first window → **Send as:
   Authorization: Bearer** ([docs](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)).
   Name the connector **HFT Gym**.
4. Open <http://localhost:8765>. In a new Claude chat paste this as text and allow the tools
   always. Then turn voice on and say what you want, e.g. "an easy low latency problem".
   ```text
   Call begin_interview from the HFT Gym connector and follow the guide it returns. If you cannot call it, say "no gym tools" and stop: do not make up an interview.
   ```
   Do not skip this message: without the tools Claude makes up its own problem and may even
   write the solution for you.

The first window prints every call, so you see whether Claude really ran something.

**Address.** A quick tunnel gets a new address on every start, so the connector has to be
added again. For an address that stays, use a free ngrok account: `ngrok http 8766` always
uses your one assigned domain ([limits](https://ngrok.com/docs/pricing-limits/free-plan-limits)).

**Security.** Without the key every request is refused. The remote server offers no tool that
accepts code or tests, and the pad is not reachable through it. Somebody with the key could
read this folder, start sessions, build your code and write reports. The key is in
`.gym/remote_key` (not in git); to replace it, stop the server, delete that file and start
again. Stop the tunnel when you are done.

### Option B: Claude Code voice call (new, not yet tested here)

Since 2026-12-15 Claude Code has two-way voice calls in Desktop and on the web (beta,
[changelog](https://claude.com/changelog/voice-conversations-in-claude-code)). The call
passes your requests to the session, so the whole interview could stay in voice.
The docs do not say whether calls work in a **WSL** session. Five-minute test:

1. Update Claude Desktop → **Code** tab → new session → WSL → this folder.
2. Approve the `hft-gym` server when asked (it comes from `.mcp.json`).
3. Press **Talk to Claude** and say: "Do the gym health check, then run the build for
   the latest session." (Create a session first: `python -m gym new price-parser`.)
4. In WSL run `python -m gym calls`. If `gym_ping` and `build_and_test` are listed, use
   this option. If only the MCP server is missing, Claude Code can still run
   `python -m gym build` itself. If there is no call button, use option A or C.

In Claude Code you can also type `/interview` or `/interview concurrency hard`. When Claude
asks for permission to use an `hft-gym` tool, "always allow" saves you clicks during a call.

### Option C: Claude Desktop, Chat tab with MCP (tested)

Tested on Windows 10 + inbox WSL2 + Claude Desktop (Microsoft Store), 2026-11-19.
The hft-gym tools work in Claude Desktop **text** chat but are usually **not
available in voice mode** ([anthropics/claude-ai-mcp#661](https://github.com/anthropics/claude-ai-mcp/issues/661)),
so a session is a hybrid inside one project chat:

| Phase | Mode | What happens |
|---|---|---|
| 0. Setup | text | "Start an easy DSA interview." Claude takes a problem from the bank or writes one |
| 0.5. Introduction (5–8 min) | voice | About you, a performance-critical project, why HFT, one behavioural question |
| 1. Clarification & approach | voice | You ask questions, state approach and complexity before coding |
| 2. Coding | voice + **pad** | You code in the pad (or VS Code) and press Build & Test; runs are recorded |
| 3. Follow-ups | voice | Cache lines, memory order, allocation, benchmarking… |
| 4. Review & report | text | "Build, save the transcript and write the report." |

Refer to tools in plain words ("build and test"), not snake_case names: speech-to-text
mangles them. The protocol is [`docs/interviewer.md`](docs/interviewer.md).

## Problems and tests

| Track | Ready problems |
|---|---|
| dsa | market-hours-merge (easy), order-book-levels (medium), sliding-median (hard) |
| cpp | unique-handle (easy), static-vector (medium), inplace-function (hard) |
| concurrency | spinlock (easy), spsc-queue (medium), blocking-queue (medium), seqlock (hard) |
| low-latency | price-parser (easy), flat-hash-map (medium), arena-allocator (medium) |
| networking | frame-parser (medium), gap-detector (medium) |
| systems | journal-recovery (medium) |
| system-design | design-feed-handler (medium), design-order-gateway (hard); talk only, no tests |

Each coding problem is proven by `python -m gym prove` (CI, GCC and Clang): a correct
solution passes without warnings, and at least three known bugs per problem make a test
fail. The proofs contain solutions, packed in `problems/*/reference.b64`. **Do not unpack
them** before you have solved the problem.

**Your own tests**: *+ My test* in the pad (write or upload `.cpp`), or

```bash
python -m gym add-test ~/my_cases.cpp
```

They live in `sessions/<id>/my_tests/`, run after the official tests and are reported apart.
If they don't compile, the official result still stands.

**Your own problem**: *New session → Use my own problem and tests*, or

```bash
python -m gym new --title "Sum" --problem sum.md --tests sum_test.cpp --track dsa --difficulty easy
```

Tests are plain GoogleTest. The two includes are added when missing. A C++ block under
`## Interface` in the statement becomes the starter file.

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
| `problems/<slug>/` | Problem bank: `problem.md`, `tests/`, `meta.json`, packed proof |
| `template/session/` | Copied for each session: `CMakeLists.txt`, `CMakePresets.json`, `solution/`, `tests/`, `bench/` |
| `sessions/<date>-<slug>/` | One interview: `problem.md`, your `solution/`, tests, `session.json`, `transcript.json`, `metrics.json`, `report.md/json` |
| `docs/interviewer.md` | Interviewer protocol, rubric, weakness tags, problem pool (served by `begin_interview`) |
| `docs/capabilities.md` | What Claude can/can't do here; Stage 0 results |
| `.claude/settings.json`, `CLAUDE.md` | Rules for Claude Code in this repo (edits to `solution/` denied) |
| `.claude/skills/interview/` | `/interview` in Claude Code |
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
   **After an update that adds tools (such as v0.4), paste the instructions again.**
7. **Optional: VS Code.** Install the **WSL** extension, run
   `code ~/projects/hft-interview-gym` from Ubuntu, then add **clangd** and
   **CMake Tools** in the WSL remote. Each session has its own `CMakePresets.json`
   and `compile_commands.json`.

## Local pad (CoderPad-style)

`python -m gym pad` (inside WSL, from the repo root) serves <http://127.0.0.1:8765>:
problem on the left, C++ editor for `solution/` on the right (no autocomplete,
like a real interview pad), **Build & Test** buttons (ASan / TSan / Release), a
timer. Ctrl+Enter builds. Files are saved while you type and before every build. The page
follows changes made elsewhere (VS Code, the interviewer) within a few seconds and never
overwrites them silently: on a conflict you choose. Commit finished sessions yourself
(`git add sessions/<id> && git commit`); no tool commits.
Every run is recorded in `session.json`, and the interviewer reads it.

Limits: the editor writes **only** `solution/**` C++ sources and `my_tests/*.cpp` (enforced
in `gym/workspace.py`); it binds 127.0.0.1, rejects foreign `Host`/`Origin`
headers and requires a custom header for writes and builds. The editor and the
Markdown renderer load from cdnjs; offline you get a plain text area.

## Stages

| Stage | What | Status / exit test |
|---|---|---|
| **0. Feasibility** | Text chat calls a tool; voice mode calls a tool; fillers survive transcription; no interruptions on pauses | **Done 2026-11-19**: text ✅, voice ❌ unreliable, fillers partly dropped (metrics are a lower bound), no interruptions. Details in `docs/capabilities.md`. |
| **1. Build loop** | `python -m gym build` / pad on a session; open it in VS Code | asan preset passes; clangd has no red squiggles. |
| **2. First full interview** (easy) | Quick start above with `market-hours-merge` or `price-parser` | `report.md` exists with scores, rewrites, metrics. |
| **3. Concurrency** | Medium SPSC queue / seqlock with the `tsan` preset | TSan run recorded in `session.json`. |
| **4. Routine** | 3–4 sessions/week, mixed tracks; review `python -m gym history` | Recurring weakness tags shrink over 2–3 weeks. |
| **5. Optional** | Benchmarks (`run_benchmark`), system-design sessions (no code) | — |

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Chat says the hft-gym tools are unavailable | They are deferred. Ask it to load them with the exact `select:` line printed by `python -m gym instructions`. Check it is a chat **inside the project**, in the **Chat** tab (not Cowork). |
| Voice mode has no tools | Known Desktop bug ([#661](https://github.com/anthropics/claude-ai-mcp/issues/661)). Use option V (remote connector), or the hybrid flow and the pad. |
| Option V: Claude cannot connect | The first window says `refused: no key` or `wrong key`: enter the key again as `Authorization: Bearer`. Nothing printed at all: wrong or old tunnel address, or `/mcp` is missing. |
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
python -m gym problems          # ready problems (x = already used)
python -m gym new               # start one you have not done; or: new spinlock, new --track cpp
python -m gym brief start       # the texts behind the pad's voice buttons: start|update|review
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
- The pad is the candidate's editor: it edits only `solution/**` C++ sources and
  `my_tests/*.cpp`, can create sessions, and is never exposed through MCP; it is local-only (see above).
- Claude Code fallback: `Edit` deny rules cover Claude's file tools and recognised
  shell writes, but per Anthropic's docs they are **not** a hard boundary against
  arbitrary subprocesses. The MCP path is the stricter one.

## License

[MIT](LICENSE)
