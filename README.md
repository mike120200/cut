# AgentCut

English · [简体中文](README.zh-CN.md)

Turn footage on your computer into a reviewable rough cut and an editable Jianying draft. Your visual agent makes the creative decisions. Python and FFmpeg handle local media work. No server, browser extension or separate model account is required.

## Start a conversation

On first interactive use, your agent asks whether to save a short description
and checkout path as a user-level skill. The shared destination is
`~/.agents/skills/agentcut/SKILL.md` for Codex, Gemini CLI and Antigravity.
No media, task history or credentials are copied. Declining silences the prompt
for this workspace. Downloading alone runs nothing.

Use `python -m agentcut global-skill status` to check the path. Replace `status`
with `install` or `remove` to change it. For Claude Code or Cursor append
`--target claude` or `--target cursor`. Remove the entry before moving a checkout,
then install again from its new location. Try asking for AgentCut in a new session.

Download the ZIP and extract it, or clone this repository. Open the root folder in Codex, Claude Code or Cursor. For other agents with vision, filesystem and terminal access, ask them to read [AGENTS.md](AGENTS.md).

> Help me edit a 40-second vertical studio diary. Show me clickable folders for my footage and brief, or let me give you existing paths. Suggest an outline if I have no script. Show me a rough cut before delivering a draft.

Or try a [reference breakdown](skills/reference-analysis/SKILL.md):

> Compare the first three seconds, pacing and product reveals in these three references. Propose a new sequence using only my own footage.

Your workspace defaults to `~/AgentCut-Workspace`. Set `AGENTCUT_HOME` or pass `--root PATH` before a command to use another location. Add only relevant directories. A cloud agent may receive frames, transcripts and paths you ask it to inspect. Choose an appropriate local model for sensitive projects.

| Folder | Contents |
| --- | --- |
| 01 Media | Video and audio. External folders are referenced in place. |
| 02 Brief | Creative brief, scripts, documents and subtitles for your agent |
| 03 Production | Inventory, cached shots, reports and edit plan |
| 04 Review | One folder per version. Open review.html beside preview.mp4. |
| 05 Delivery | Jianying draft folders and receipts |
| 06 References | Optional reference videos kept separate from source clips |

The offline review page supports jumping to shots, timestamping notes and switching languages. Copy the feedback or approval into chat. The page cannot send messages or install drafts by itself.

## Daily tasks and Markdown reports

Ask your agent to set up a daily task or run `python -m agentcut --lang en-US night setup`.
Enter the start time, task details, report time and a folder for Markdown reports.
Extra delivery methods are recorded as preferences only. Save the draft and keep its path.

Use `python -m agentcut night enable DRAFT --provider codex --workdir DIRECTORY --preview`
to review the plan. Choose `codex` or `agy`. The CLI may send the task and files it reads
to its cloud provider. Account limits and charges apply. Remove `--preview` to register
the execution and report timers in macOS launchd or Windows Task Scheduler.
Stay signed in, online and plugged in with the laptop lid open. Locking or turning
off the display is fine. Keep the computer awake. Use `python -m agentcut night doctor`
to check the scheduler, sleep settings and quota. If a start is missed or quota is exhausted or unknown,
AgentCut rechecks every five minutes until one hour after the scheduled start or report time, whichever comes first. Each run has a 20-minute timeout. Check with `python -m agentcut night status DRAFT`
and stop with `python -m agentcut night disable DRAFT`. Run from a trusted checkout.

## Personal editing skills

Before a new edit the agent offers saved styles by Chinese display name and summary. With one style, it asks whether to reuse it. With multiple, choose one or start fresh. Revisions retain the selection.

A reference breakdown alone can produce a skill. After a single or comparative report, the agent suggests a Chinese name such as 结果先行实测 and asks once before saving the hook, reveal, pacing and closing techniques. You can reuse it on a later edit without creating a draft first.

After handing off the draft, the agent proposes a Chinese name such as 暖光手作爵士 and asks whether to save the style. On consent it captures reusable creative rules, canvas and typical shot length. The agent applies the preferences to new footage. Explicit project choices take priority.

Personal skills live under `.agentcut/skills/` inside the workspace root, outside the repository. They are shared across projects using that root. List them with `python -m agentcut styles Studio`. See the [style guide](skills/style-library/SKILL.md) for selection and saving commands.

## Setup and language

Use Python 3.11+ and FFmpeg with ffprobe, libx264 and AAC on PATH. Run these commands from the repository root. Use python3 on macOS or py -3.12 on Windows if needed.

```sh
python -m agentcut doctor
python -m agentcut --lang en-US demo
```

The demo generates synthetic media, a storyboard and a six-second review without downloading footage. It refuses to overwrite an existing demo.

Agent replies and written analyses follow the user's language. Built-in interfaces support en-US and zh-CN. Pass `--lang` before the command. New projects otherwise use AGENTCUT_LANG or the system locale, falling back to English. Running init with an explicit language saves that preference. Other overrides apply once. Changing language preserves the original directory and file names. Projects from before 0.2 retain the Chinese layout.

## Manual commands

```sh
python -m agentcut --lang en-US init Studio
python -m agentcut add Studio "/path/to/footage" "/path/to/music"
python -m agentcut scan Studio
python -m agentcut analyze Studio
python -m agentcut sample Studio "/path/to/footage/A.mov" --start 2 --end 6 --count 12
python -m agentcut reference Studio "/path/to/reference.mp4" --threshold 0.30
```

External paths and references are optional. Analyze detects candidate cuts and caches frames. Sample creates a contact sheet in reading order and a timestamps file. Reference produces a clickable storyboard and JSON. An agent checks the frames and interprets the story. Camera movement and flashes can cause false cuts. Video alone cannot establish why a post went viral.

## Edit plan

The agent writes `03 Production/edit.json`. Use relative paths for files inside 01 Media or the absolute paths listed by scan for registered external sources.

```json
{
  "canvas": [1080, 1920],
  "clips": [
    {"file": "A.mov", "in": 2.5, "frames": 90, "label": "Window", "volume": 0.7},
    {"file": "B.mp4", "in": 1, "frames": 60, "rotate": -90, "label": "Close-up"}
  ],
  "audio": [{"file": "jazz.wav", "gain": 0.4}]
}
```

The timeline runs at 30 fps. Use seconds for in and an integer for frames. Rotation after orientation correction is clockwise (0, 90, -90 or 180). Landscape and portrait 1080p and UHD, and 1080 square canvases are supported with center cropping. Clip audio defaults to mute. Gains are linear. Optional audio tracks start at zero and must span the full edit. The renderer supports straight cuts. It does not synthesize music, captions, motion graphics or speed ramps.

```sh
python -m agentcut render Studio
```

Only a lightweight preview is rendered (540×960, 960×540 or 720×720). Each version records the edit plan, media paths, sizes, timestamps and probe results. Changes to the plan, source fingerprints or preview block delivery. The eight-character code identifies a version. User consent comes from the conversation.

## Jianying handoff (experimental)

Install the draft dependency once. After approval choose one command with the real version and code.

```sh
python -m pip install ".[draft]"
# Create a standalone draft folder under 05 Delivery
python -m agentcut draft Studio V001 12345678
# Only when requested, place a draft in the local library
python -m agentcut install Studio V001 12345678
```

Install defaults to the Mac library. Use `--library PATH` elsewhere. AgentCut adds a folder without changing the global index. Drafts use absolute paths to original footage and audio so keep them in place. Encrypted Jianying versions may ignore plaintext projects. Check orientation and scale in the app. Keep the preview and plan. Finish and export in Jianying.

## Optional OpenMontage integration

Use a trusted local [OpenMontage](https://github.com/OpenMontageInc/OpenMontage) checkout. The adapter loads Python modules from that path. No upstream code is bundled. Source review was tested with commit 816c0f8aa4ab23ca1b0363282592a6441a1efd28.

```sh
python -m agentcut analyze Studio --om "/path/to/OpenMontage"
# Optional heavy dependencies. First use may download model weights.
python -m pip install ".[semantic]"
python -m agentcut search Studio "dog shaking hands" --om "/path/to/OpenMontage"
```

Analyze uses source_media_review for technical probes with tool discovery disabled. AgentCut samples frames. Search uses clip_embedder to rank representative frames, cache embeddings and return up to ten matches. Prefer short English queries. Verify actions against the source.

## Development

```sh
python -m pip install -e ".[dev,draft]"
python -m pytest -q
ruff check agentcut tests
```

Set OPENMONTAGE_ROOT to include the upstream integration test. Tests use generated footage and a temporary draft library.
