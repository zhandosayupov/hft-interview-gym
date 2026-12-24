# Claude capabilities relevant to this project (checked 2026-12-23)

Legend: **V** = verified in official Anthropic docs, **N** = news/third-party only,
**U** = unknown / not documented — must be tested on your machine (Stage 0),
**T** = tested on the author's machine (see "Stage 0 results" below).

| # | Capability | Status | Source / note |
|---|---|---|---|
| 1 | Two-way voice mode in Claude Desktop, web, mobile; all plans incl. Free; beta | V | [support: Use voice mode](https://support.claude.com/en/articles/11101966-use-voice-mode). Windows is not named explicitly; "Claude Desktop" is. |
| 2 | Voice mode is hands-free by default (continuous listening, responds to natural pauses); push-to-talk optional; you can interrupt by speaking | V | same article |
| 3 | Voice is turn-based, not full duplex | N | [Engadget, 2026-07-23](https://www.engadget.com/2221938/claude-voice-mode-just-got-smarter/) |
| 4 | Voice transcript saved as text in chat history; audio not kept | V | support article |
| 5 | Connected tools (connectors: Gmail, Calendar, Slack…) work in voice mode "the same way as in text chat"; paid plans choose model (Sonnet/Opus); Fable not available in voice | V | support article |
| 6 | **Local MCP servers (claude_desktop_config.json) callable from voice mode** | **T** | Not documented by Anthropic. Stage 0 on 2026-11-19: works in **text chat**; **unreliable in voice mode** (later voice calls had no hft-gym tools) — see "Stage 0 results". |
| 6a | **Remote custom connector callable from voice mode** | **T** | 2026-12-24, author's machine: ping-only server behind a Cloudflare quick tunnel; in voice Claude said the random code that only the server knew. One call, no sign-in. This is despite #661 (row 14), which reports the opposite for a remote server with OAuth. |
| 6b | Custom connector with a fixed key ("API key", sent as `Authorization: Bearer`), all plans | V | [support article](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp), [auth docs](https://claude.com/docs/connectors/building/authentication) |
| 7 | **Two-way voice calls in Claude Code**, web and Desktop (Code tab), beta since 2026-12-15, Pro/Max/Ultra/Team: "Voice works in cloud and local sessions"; "Claude answers out loud and passes your requests to the session. Answer permission prompts and plan approvals on screen." Cowork still has dictation only | V | [changelog](https://claude.com/changelog/voice-conversations-in-claude-code), [desktop docs](https://code.claude.com/docs/en/desktop.md#talk-to-claude-in-a-voice-call) |
| 7a | Voice call inside a **WSL** session; whether the transcript of a call stays in the session; call length and language limits | **U** | none of these is mentioned in the docs above or in the WSL page |
| 8 | Claude Code CLI `/voice`: speech-to-text only (no spoken replies), hold-Space or tap mode, 20 languages, claude.ai login required, local mic required, not in SSH/cloud sessions; in WSL needs WSLg (+ `sox libsox-fmt-pulse` if audio fails) | V | [code.claude.com/docs/en/voice-dictation](https://code.claude.com/docs/en/voice-dictation) |
| 9 | Claude Code Desktop (Code tab) can run a session inside WSL 2; use it when the repo lives in the distro FS. Plugins unavailable in WSL sessions; the page does not say whether `.mcp.json` servers load there | V | [code.claude.com/docs/en/desktop-wsl](https://code.claude.com/docs/en/desktop-wsl.md) |
| 10 | Computer use: research preview on macOS & Windows Desktop, **Pro/Max/Ultra only** (not Team/Enterprise); enabled in Settings; CLI computer use is macOS-only | V | [Cowork computer use](https://support.claude.com/en/articles/14128542-let-claude-use-your-computer-in-cowork), [desktop docs](https://code.claude.com/docs/en/desktop) |
| 11 | Cowork: paid plans (Pro, Max, Ultra, Team, Enterprise); reads/writes only folders you connect; tasks run in an isolated cloud environment, reaching local files via the Desktop app | V | [Get started with Cowork](https://support.claude.com/en/articles/13345190-get-started-with-cowork) |
| 12 | Voice usage counts toward normal plan limits; no documented session-length cap | V | support article |
| 13 | Claude Code reads project MCP servers from `.mcp.json`, asks for approval once, and moves calls longer than two minutes to the background | V | [MCP docs](https://code.claude.com/docs/en/mcp.md) |
| 13a | In this repo's own cloud session the `hft-gym` server from `.mcp.json` was offered to Claude, 2026-12-23 | T | observed; not described in the docs |
| 13b | Text and voice can be mixed in one chat: "You can switch between text and voice within the same conversation. Your previous context carries over." | V | [support: Use voice mode](https://support.claude.com/en/articles/11101966-use-voice-mode) |
| 14 | Voice mode in the Chat tab dropping MCP calls ([#661](https://github.com/anthropics/claude-ai-mcp/issues/661)) | V | still open on 2026-12-22, no fix or workaround posted |

## Conclusion

**Update 2026-12-24:** voice mode reached a remote connector (row 6a), so `python -m gym
remote` now serves the tools over HTTP with a key (README, option V). Checked: a full text
interview by Claude Code through this server, from problem to saved report. Not checked: a
full spoken interview, and the key sign-in from a claude.ai connector.

The route that depends on nothing unverified is **paste + voice** (row 13b): the pad copies
a brief, your code with the last build result, and a review request; the chat needs no tools.
What we have not measured is how exactly Claude repeats your spoken answers in the review
JSON: treat that transcript, and the filler counts from it, as approximate.

Since 2026-12-15 there are also two candidates for "voice + workspace in one window":

1. **Claude Code Desktop voice call** in a session on this repo (row 7). Documented to
   pass spoken requests to the session, so tools should work. Unverified for a repo in
   WSL (row 7a): test it first, see README "Option B".
2. **Desktop Chat + local MCP server** (rows 1, 5, 6), tested: tools work in text, not
   reliably in voice. This is the proven fallback, run as a hybrid.

Computer use is not needed: source files, `git diff` and
compiler/test output give the interviewer strictly better information than
screenshots.

## Measurement limits (be honest about these)

- Filler counts depend on the speech-to-text engine. **Stage 0 showed that
  Claude's voice transcript drops some fillers** ("um" and one of two "uh"
  were lost, see below). Filler metrics are therefore a **lower bound only**
  and must be labelled as such in every report.
- The same engine garbles technical words ("a heap" → "he bought",
  "gym ping" → "Jim Pink"). Word-level metrics (answer length, hedges) are
  approximate; check the transcript before scoring precision of wording.
- Pauses, speaking rate and pronunciation cannot be measured from the text
  transcript. The tools do not pretend to.
- For calibration only: in conversational English, Bortfeld et al. (2001,
  *Language and Speech* 44(2)) report roughly 6 disfluencies per 100 words
  (all types, not only uh/um). Treat it as a conversational baseline, not an
  interview target.

## Stage 0 results (2026-11-19, author's machine)

Setup: Windows 10, inbox WSL2 (kernel 5.10, no WSLg), Claude Desktop from the
Microsoft Store. For the Store build the config is
`%LOCALAPPDATA%\Packages\AnthropicPBC.Claude_*\LocalCache\Roaming\Claude\claude_desktop_config.json`
and logs are in `...\LocalCache\Local\Claude\logs\` (not `%APPDATA%\Claude`).

| Test | Result | Evidence |
|---|---|---|
| (a) text chat calls a tool | **pass** | `read_file` on a file holding a random 24-hex nonce returned the exact nonce; the server process read the file at that moment. hft-gym is **not** listed in the chat's "+" menu, but the model sees all 15 tools (v0.2). |
| (b) voice mode calls a tool | **unreliable** | One request reached the server at 12:55 during a test believed to be voice mode (its write counter grew), but the mode was not confirmed — it may have been dictation. Later voice calls in the project repeatedly said the hft-gym tools were not offered, while text chats in the same project had them. The first try also failed on speech-to-text ("gym ping" → "Jim Pink"). |
| (c) fillers in transcript | **partly dropped** | Said "Um, so, uh, I think, uh, a heap works." → transcript "I think he bought uh, I think heap works heap, not he like." ⇒ filler metrics are a lower bound only. |
| (d) ~15 s silence mid-answer | **no interruption** | Hands-free mode is fine; push-to-talk not needed. |

Verdict: **text chat + local MCP works; voice mode + local MCP is not reliable.**
Run interviews as a hybrid in one project chat: voice for the discussion
phase (no tools needed; the voice transcript stays in the chat as text), then
continue in **text** for scaffolding, build/test, `save_transcript` and the
report. Not yet verified: that the tools come back in text after a voice call
in the same chat — if not, continue in a new text chat and paste the voice
transcript. Alternative: text chat with OS dictation (Windows: Win+H) — keeps
speaking practice, loses listening practice.

Practical notes:
- Desktop does **not** log chat-originated `tools/call` in
  `mcp-server-hft-gym.log` (only `initialize`/`tools/list`). Since v0.3 the server
  keeps its own log: `python -m gym calls` shows every call that reached it.
- In voice, refer to tools in plain words ("health check", "build and test"),
  not by their snake_case names.
- In chat the tools are deferred and named `mcp__remote-devices__hft-gym__<tool>`.
  A keyword search for "hft-gym" sometimes misses them; an exact-name select works.
- The chat bridge drops an argument named `session_id`, so session tools take
  `gym_session` instead (calling the server directly with `session_id` worked).
