# IMMORTILITY

**A Windows desktop AI companion that runs on your own PC, asks before it acts, and tells you how much of an answer it actually checked.**

![Windows 10 | 11](https://img.shields.io/badge/Windows-10%20%7C%2011-0b7bd0) ![Python 3.13](https://img.shields.io/badge/Python-3.13-3776ab) ![Tauri 2](https://img.shields.io/badge/Tauri-2-24c8d8) ![Licence: Apache 2.0](https://img.shields.io/badge/licence-Apache%202.0-blue) ![Status: developer preview](https://img.shields.io/badge/status-developer%20preview-d97706)

A floating orb at the edge of the screen opens into quick chat or a command center. Behind it, a local broker decides what the assistant may read, run or send. A local model can answer without anything leaving the machine.

> **Developer preview.** It runs from a source checkout. There is no portable installer yet, and several planned modules are not built. [What works today](#what-works-today) says which is which.

<p align="center">
  <img src="docs/images/ask-about-files.png" width="524" alt="An answer in Immortility labelled 'Values verified, field is a best guess', showing the value, the file it came from, and a note to check the field.">
  <br>
  <em>An experimental feature: ask about files you tick, and see where each value came from.</em>
</p>

## Contents

- [What works today](#what-works-today)
- [How it works](#how-it-works)
- [Safety model](#safety-model)
- [Getting started](#getting-started)
- [Using it](#using-it)
- [Development](#development)
- [Project layout](#project-layout)
- [Documentation](#documentation)
- [Contributing and licence](#contributing-and-licence)

## What works today

**Verified** means run end to end on real hardware and covered by tests. **Integrated** means wired into the app and tested, with end-to-end acceptance not complete. **Mocked** means tested only against stand-ins. **Planned** means not built.

| Capability | State | Notes |
|---|---|---|
| Permission broker: deny by default, local authentication, paid models refused | Verified | [Evidence](docs/IMPLEMENTATION_STATUS.md) |
| Desktop app: orb, quick chat, command center | Integrated | Tauri 2, React, Three.js |
| Chat through the Hermes agent runtime | Integrated | Local model, or a free cloud route after you allow cloud text |
| Local model (Qwen 3.5 4B on Ollama) | Integrated, opt-in | Switched on per data folder |
| Push-to-talk voice (local Whisper and Piper) | Integrated | No wake word, no continuous listening |
| Read a project folder you choose | Integrated, off by default | Read-only |
| Edit a file in that folder | Integrated, off by default | One file at a time, only after you approve; can be undone |
| "Explain this" (text under the pointer) | Integrated, local model only | One read, shown to you before it is used |
| Ask about files | Integrated, **experimental**, off by default | Shown working in the app; accuracy not yet measured. [Details](docs/PHASE7_INTEGRATION.md) |
| Running project tests to repair code | Integrated, off by default | Runs your code without a sandbox |
| Cloud provider adapters (Gemini, Groq, NVIDIA) | Mocked | Each needs an account and price check before live use |
| Browser automation, computer use, coding agents | Planned | See the [roadmap](docs/blueprint/03_ROADMAP.md) |

Desktop acceptance is still open: dragging, the tray, multiple monitors and high-DPI scaling have not been checked by hand.

## How it works

```mermaid
flowchart LR
    UI["Desktop app<br/>(Tauri + React)"] -->|"loopback, authenticated"| B
    subgraph PC["Your PC"]
        B["Broker (Python)<br/>permissions, consent,<br/>secrets, history"]
        B --> H["Hermes agent runtime<br/>(isolated gateway)"]
        H -->|"inference through the broker"| B
        B --> M["Local model<br/>(Ollama)"]
        H -.->|"only tools the broker grants"| T["Project files,<br/>local tools"]
    end
    B -.->|"only if you allow it,<br/>free tiers only"| C["Cloud model"]
```

- **The app** draws the interface. It holds no API keys and cannot reach files or models by itself.
- **The broker** listens only on your machine. It owns every permission, consent check, secret and saved conversation.
- **Hermes** is the agent that plans and calls tools. It runs in an isolated gateway with its built-in terminal, file-writing, browser and code-execution tools switched off.
- **The model** is local by choice. A cloud model is used only when you allow cloud chat.

### Ask about files

Tick up to four `.txt` or `.json` files and ask a plain question. The model only chooses *which fields* the question means; the broker reads the values through one gated read tool, checks them and does any comparison or sum itself. Every answer carries one of these labels:

| Label | What it means |
|---|---|
| Verified | A plain lookup, and your question names the field |
| Values verified, check the working | The values came from the files; which calculation to apply was the model's reading |
| Values verified, field is a best guess | The values came from the files; the model picked the field by meaning |
| Partly verified | Something could not be read or worked out |
| Which one do you mean? / Not found / Cannot check this | No value is given |

A label says how the value was obtained, not that your question was understood. Check the file and field it shows.

## Safety model

- **Deny by default.** Tools, folders, screen reads and the microphone are off until you turn them on.
- **Approval before writing.** A file change is shown first and applied only if you approve it.
- **Untrusted input stays data.** Text from files, web pages, model replies and tool results cannot grant a permission.
- **No paid inference.** `ALLOW_PAID_INFERENCE=false`; unverified prices and model IDs are refused.
- **A global Stop** (Ctrl+Shift+Escape, or the tray) cancels work and audio.

Known gaps: conversation history is stored as plain text on your PC, and there is no sandbox for running project code. See [SECURITY.md](SECURITY.md).

## Getting started

### You need

| | |
|---|---|
| Windows 10 or 11 | with WebView2 and a Windows SDK |
| [Python 3.13](https://www.python.org/) and [uv](https://docs.astral.sh/uv/) | |
| [Node.js 22](https://nodejs.org/) and [pnpm 10](https://pnpm.io/) | |
| [Rust](https://rustup.rs/) (MSVC toolchain) | |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) | installed from source, at the reviewed revision in `.env.example` |
| [Ollama](https://ollama.com/) and an NVIDIA GPU | optional, for the local model |

### Install and run

```powershell
git clone https://github.com/reyansh7/Immortility1.git
cd Immortility1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\doctor.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\bootstrap-dev.ps1
notepad .env
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\dev.ps1
```

`doctor.ps1` reports what is missing. `bootstrap-dev.ps1` installs locked packages inside the folder and creates `.env` if there is none; it never installs system tools. If Hermes is not in its default folder, set `HERMES_SOURCE` in `.env`. Never paste keys into chat or source files.

The app starts its own broker and Hermes gateway, so **do not start your normal Hermes gateway**.

To get an `immortility` command in new terminals:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\install-command.ps1
```

| Command | Behaviour |
|---|---|
| `immortility` | High-performance GPU on mains power, power-saving GPU on battery |
| `immortility -performance` (or `-gpu`) | High-performance GPU, up to 60 fps |
| `immortility -balanced` | Power-saving GPU, lower idle frame rate |
| `immortility -battery` | Lowest resolution and idle frame rate |
| `immortility -headless` | Background runtime only: no window, no cloud calls |

### Optional: local model

With Ollama running, fetch the base model (about 3.3 GB) and build the one the app expects:

```powershell
ollama pull qwen3.5:4b-q4_K_M
```

```powershell
ollama create immortility-qwen3.5-4b -f config\local-model.Modelfile
```

Then create `%LOCALAPPDATA%\Immortility\local-model.json` containing `{"enabled": true, "model": "immortility-qwen3.5-4b"}`, restart the app and choose **Local Qwen** in Settings. More in [How to talk to Immortility](docs/HOW_TO_TALK_TO_IMMORTILITY.md).

"Ask about files" also requires the model's digest to match the one it was tested with. A model built with another Ollama version, or from an updated base tag, may be refused; this has not been tried on a second machine.

### Optional: voice

Download the speech models once (no key or microphone access needed):

```powershell
.\.venv\Scripts\python.exe .\scripts\prepare-voice.py
```

## Using it

- Click the orb to expand it, drag it by the move handle, press **Escape** to collapse.
- **Ctrl+Shift+Space** opens chat. **Ctrl+Shift+Escape** stops everything.
- Allow cloud text in the chat before sending, or choose **Local Qwen** in Settings to keep it on your PC.
- Hold push-to-talk to speak. Raw audio is never uploaded.
- Specialist agents and workspace edits stay off until you enable them in Settings.

## Development

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\check.ps1
```

This runs the blueprint and contract checks, broker tests, Ruff, mypy, TypeScript, ESLint, Prettier, UI tests and the frontend build. Tests use fake model and agent adapters and call no cloud service.

| Task | Command |
|---|---|
| Offline run with the real Hermes and a fake model | `.\.venv\Scripts\python.exe .\scripts\smoke-hermes.py --offline` |
| Benchmark with a scripted model | `.\.venv\Scripts\python.exe -m benchmarks run --mode mock --repeat 3` |
| Desktop build | `. .\scripts\dev-env.ps1; pnpm desktop:build` |

Some tests need optional local runtimes (`ffmpeg`, the MCP and report environments) and fail or skip without them. [CONTRIBUTING.md](CONTRIBUTING.md) explains the workflow.

## Project layout

```text
apps/desktop/          Desktop app: React interface and the Tauri (Rust) shell
services/broker/       The broker: permissions, tools, routing, history
services/tts/          Local speech output
integrations/          Optional runtimes kept in their own environments
packages/contracts/    Shared JSON schemas
benchmarks/            Immortility Bench and experiment harnesses
scripts/               Setup, checks and verification
docs/                  Design, status and evidence
```

Other folders under `apps/`, `services/`, `packages/` and `integrations/` are empty placeholders for planned modules.

## Documentation

Start with the [documentation index](docs/README.md). The most useful entry points:

- [Product vision](docs/blueprint/00_PRODUCT_VISION.md) and [system architecture](docs/blueprint/01_SYSTEM_ARCHITECTURE.md)
- [Security and permissions](docs/blueprint/05_SECURITY_AND_PERMISSIONS.md)
- [Implementation status](docs/IMPLEMENTATION_STATUS.md)

## Contributing and licence

Pull requests are welcome, and each one is reviewed before it is merged. Start with [CONTRIBUTING.md](CONTRIBUTING.md).

IMMORTILITY is licensed under the [Apache License 2.0](LICENSE). You may use, change and share it, including commercially, if you follow the licence's conditions, such as keeping its notices.

The licence does not cover everything in this repository: the Ultron 3D model, its textures and what is derived from them are excluded. Dependencies and models keep their own terms, and some voices are for non-commercial use only. See [NOTICE](NOTICE).
