# SmartBell — Raspberry Pi 5 Implementation & Engineering Plan

> **LLM-Integrated SmartBell Schedule Management System** — a single Raspberry
> Pi 5 (8 GB) runs the FastAPI backend, an agentic LLM (online **and** offline),
> a class-status **display**, and a physical **bell**. This document is the
> authoritative engineering plan: it states *what the system does* and *exactly
> how to build it*, end-to-end, so any team member, supervisor, or new
> contributor can implement it without further explanation.

---

## Table of Contents

1. [System overview](#1-system-overview)
2. [Engineering implementation strategy (phases)](#2-engineering-implementation-strategy-phases)
3. [Technology stack](#3-technology-stack)
4. [Why agentic tool-calling — not RAG or fine-tuning](#4-why-agentic-tool-calling--not-rag-or-fine-tuning)
5. [Full system architecture](#5-full-system-architecture)
6. [The Brain — model strategy (online + offline)](#6-the-brain--model-strategy-online--offline)
7. [Online/offline connectivity-aware router](#7-onlineoffline-connectivity-aware-router)
8. [Backend logic (agent loop, tools, two-phase confirm)](#8-backend-logic-agent-loop-tools-two-phase-confirm)
   - [The tool catalogue — 23 base tools](#the-tool-catalogue--23-base-tools-active)
   - [The Agent Toolkit — full reference](#8a-the-agent-toolkit--full-reference)
   - [Coordinator: Command Broker · Scheduler · Emergency Override](#coordinator-components-command-broker--scheduler--emergency-override)
   - [Database structure](#database-structure)
9. [Chat flow](#9-chat-flow)
10. [Command → display & bell flow](#10-command--display--bell-flow)
11. [Bell subsystem — patterns, sounds & audio pipeline](#11-bell-subsystem--patterns-sounds--audio-pipeline)
12. [Display subsystem — SPI (Pattern B) client](#12-display-subsystem--spi-pattern-b-client)
13. [Hardware architecture & wiring](#13-hardware-architecture--wiring)
14. [Hardware BOM](#14-hardware-bom)
14a. [Real PCB soldering & hardware assembly (exact build)](#14a-real-pcb-soldering--hardware-assembly-exact-build)
15. [Software BOM](#15-software-bom)
16. [Operating system & runtime](#16-operating-system--runtime)
17. [Installation & deployment](#17-installation--deployment)
18. [Configuration reference](#18-configuration-reference)
19. [Testing & verification](#19-testing--verification)
20. [Repository layout & implementation status](#20-repository-layout--implementation-status)
21. [Security & data integrity](#21-security--data-integrity)
22. [Run the full stack on your machine (pre-Pi testing)](#22-run-the-full-stack-on-your-machine-pre-pi-testing)
23. [Frontend & UX redesign (this iteration)](#23-frontend--ux-redesign-this-iteration)
24. [Agent & chat behaviour fixes (this iteration)](#24-agent--chat-behaviour-fixes-this-iteration)
25. [Assumptions, challenges & how they were resolved](#25-assumptions-challenges--how-they-were-resolved)
26. [Simulating end-to-end on a laptop (no hardware) + chatting](#26-simulating-end-to-end-on-a-laptop-no-hardware--chatting)
27. [Deploying to the Raspberry Pi 5 — exact steps](#27-deploying-to-the-raspberry-pi-5--exact-steps)
28. [Agentic upgrade (proactive, memory, messaging, learning)](#28-agentic-upgrade-proactive-memory-messaging-learning)
29. [LLM provider selector (admin Connections)](#29-llm-provider-selector-admin-connections)
30. [Engineering Implementation Requirements, Test Plan & Results](#30-engineering-implementation-requirements-test-plan--results)

---

## 1. System overview

SmartBell lets teachers and administrators manage timetables, schedule changes,
and a physical bell through **natural-language conversation** with an AI
assistant. Schedule changes (postpone, cancel, swap, extend, self-study),
display updates, and bell rings happen in real time, every change is audited,
and the bell timing **cascades** automatically when a slot moves.

This implementation targets a **single Raspberry Pi 5 (8 GB)** acting as the
whole appliance:

- **Backend** — FastAPI app, SQLite database, scheduler, WebSocket push.
- **Brain** — an agentic LLM using **tool-calling**, served two ways: a
  **hosted cloud model via a connectivity-aware router** when the internet is up,
  and a local model (**llama.cpp**) when it is down. The cloud provider is
  configurable (the router is provider-agnostic); the current deployment uses
  **freemodel.dev (GPT-5 class, e.g. `gpt-5.5`)**, and Groq / Gemini / Hugging
  Face are drop-in alternatives.
- **Display** — a 2.8" ILI9341 SPI TFT shows live class status (Pattern B).
- **Bell** — a MAX98357A I²S amplifier + speaker plays bell patterns directly
  from the Pi.

### System block diagram

```mermaid
flowchart TB
    subgraph U["👥 USERS"]
        T["Teachers &amp; Admins<br/>natural-language chat"]
        V["Classroom viewers"]
    end

    subgraph APP["🍓 RASPBERRY PI 5 — SmartBell Appliance"]
        direction TB
        subgraph CMP[" Compute &amp; data "]
            direction LR
            BE["🧩 Backend &amp; Agent<br/>FastAPI · 23 tools · RBAC · audit"]
            BRAIN["🧠 Hybrid Brain<br/>llama.cpp 3B + cloud (gpt-5.5)"]
            DATA[("🗄️ Data<br/>SQLite · timetable · bell queue")]
        end
        subgraph IO[" Edge I/O "]
            direction LR
            DISP["🖥️ Display<br/>2.8in ILI9341 (SPI)"]
            BELL["🔔 Bell<br/>MAX98357A I²S → speaker"]
            CLK["⏰ RTC ML2020"]
        end
    end

    subgraph CLOUD["☁️ CLOUD (when online)"]
        GROQ["Cloud LLM (router-selected)<br/>freemodel.dev gpt-5.5"]
    end

    T -->|chat| BE
    V -->|watch| DISP
    BE <-->|tool-calling| BRAIN
    BE --> DATA
    BE -->|live status| DISP
    BE -->|ring events| BELL
    BRAIN -. online .-> GROQ
    CLK -. timekeeping .-> BE

    classDef users fill:#e8f0fe,stroke:#1a73e8,color:#15233b;
    classDef appliance fill:#eef7ee,stroke:#2e7d32,color:#13351a;
    classDef cloud fill:#fff4e5,stroke:#ef6c00,color:#3b2611;
    class T,V users;
    class BE,BRAIN,DATA,DISP,BELL,CLK appliance;
    class GROQ cloud;
```

> **Legend** — 🟦 users · 🟩 Pi appliance (compute & edge I/O) · 🟧 cloud. Solid
> arrows = data/commands; dotted = online link / timekeeping.

---

## 2. Engineering implementation strategy (phases)

The build is delivered in five phases. Each phase is independently testable.

```mermaid
flowchart LR
    P1["Phase 1<br/>Backend + DB<br/>seed timetable"] --> P2["Phase 2<br/>Agentic LLM<br/>tool-calling"]
    P2 --> P3["Phase 3<br/>Online/offline<br/>router"]
    P3 --> P4["Phase 4<br/>Display client<br/>(SPI, Pattern B)"]
    P4 --> P5["Phase 5<br/>Bell subsystem<br/>(I2S audio)"]
```

| Phase | Deliverable | Done when |
|-------|-------------|-----------|
| 1 | FastAPI backend, SQLAlchemy models, base→live week generation, seed data, auth/RBAC | Timetable queryable via REST; displays render |
| 2 | Agent (23 base tools, two-phase confirm, validation, audit), llama.cpp (llama-server) serving | Chat can query and (confirm-)write schedule changes |
| 3 | Connectivity-aware LLM router (cloud provider ↔ local 3B) | Chat works online; auto-falls back offline |
| 4 | SPI display client (this repo) | 2.8" panel shows live status, updates on push |
| 5 | Bell player (I²S WAV playback) + scheduler wiring | Bells ring on schedule with correct patterns |

---

## 3. Technology stack

| Layer | Technology | Role |
|-------|-----------|------|
| Language | **Python 3.11** | Backend, agent, router, display client |
| Web framework | **FastAPI** + Uvicorn | REST + WebSocket server |
| ORM / DB | **SQLAlchemy 2.0** + **SQLite** (Postgres-ready) | Live timetable, bell queue, audit |
| Scheduler | **APScheduler** | Bell ring jobs, week generation |
| LLM serving (cloud) | **Hosted provider** via the router (OpenAI-compatible) | Online brain — freemodel.dev `gpt-5.5` (default); Groq/Gemini/HF supported |
| LLM serving (local) | **llama.cpp** (`llama-server`, GGUF Q4_K_M) | Offline brain (Qwen2.5-3B) |
| LLM routing | **FastAPI + httpx** (this repo) | Online/offline selection |
| Frontend | Vanilla JS, **Jinja2**, Web Audio API, Chart.js, Marked.js | Chat UI, admin, kiosk displays |
| Display (edge) | **Pillow**, **Adafruit Blinka**, `adafruit-circuitpython-rgb-display`, **lgpio** | 2.8" ILI9341 SPI rendering |
| Bell audio | **ALSA** (`aplay`) + I²S `hifiberry-dac` overlay | MAX98357A playback |
| Real-time | WebSocket push (`notifier.py`, `call_soon_threadsafe`) | Live display/bell updates |
| Auth | JWT cookie sessions, 10-min idle timeout | RBAC, password-gated writes |
| OS | **Raspberry Pi OS Lite 64-bit (Bookworm)** | Host |

---

## 4. Why agentic tool-calling — not RAG or fine-tuning

SmartBell is an **action agent** that performs governed operations on live,
structured data — not a document Q&A bot. The model's job is **routing +
argument extraction**; the **truth lives in the database**, enforced by code.

```mermaid
flowchart TB
    REQ["User request<br/>'cancel my Period 5'"]
    REQ --> A{"Architecture"}
    A --> RAG["RAG<br/>retrieve text → generate"]
    A --> FT["Fine-tuning<br/>train on utterance→action"]
    A --> TC["Tool-calling<br/>model picks function + args"]
    RAG --> RX["✗ cannot ACT<br/>✗ hallucinates tables<br/>✗ data is live/relational"]
    FT --> FX["✗ costly, slow to iterate<br/>✗ brittle when tools change<br/>✗ still needs RBAC in code"]
    TC --> TY["✓ model routes, code executes<br/>✓ schema/enum-validated args<br/>✓ RBAC + audit in code"]
    TY --> WIN["CHOSEN"]
```

| Approach | Verdict | Reason |
|----------|---------|--------|
| **RAG** | Rejected | Timetables are live relational rows, not documents; RAG can *describe* but **cannot act** (9 of the 23 tools are writes); small models hallucinate retrieved tables. |
| **Fine-tuning** | Rejected | Needs a labelled (utterance→action) dataset + retraining whenever a tool/param changes; iteration is hours vs seconds; and RBAC/confirm/audit must still live in code regardless. |
| **Tool-calling** ✅ | **Chosen** | The model **chooses a typed function + arguments**; code does validation, the DB write, formatting, permissions, audit, and push. A single `TOOL_DEFS` list drives both the model-facing tools and the executor's validation, so they can't drift. Every fixed-value parameter is `enum`-constrained. |

**Guarantee:** schedule data only ever comes from the database via code. The
worst case is an awkwardly phrased reply — never a fabricated schedule. Upgrading
the model improves *routing*, never correctness or safety.

---

## 5. Full system architecture

```mermaid
flowchart TB
    subgraph CLIENTS["👥 CLIENTS"]
        BR["Browser — chat / admin"]
        KIOSK["Class-display viewers"]
    end

    subgraph PI["🍓 RASPBERRY PI 5 (8 GB) — APPLIANCE"]
      direction TB
      subgraph BE["⚙️ SmartBell backend — FastAPI"]
        direction TB
        AGENT["Agent engine<br/>23 tools · two-phase confirm"]
        VAL["validation_service<br/>RBAC + conflicts"]
        TT["timetable_ops<br/>live-table reads/writes"]
        SCHED["bell_scheduler<br/>APScheduler"]
        NOTE["notifier<br/>WebSocket push"]
      end
      subgraph BRAIN["🧠 Hybrid brain"]
        ROUTER["LLM router<br/>online/offline + fallback"]
        LOCAL["llama.cpp<br/>llama-server (3B)"]
      end
      subgraph EDGE["🔌 Edge I/O"]
        DISPCLI["SPI display client"]
        BELLPLAY["Bell player (I²S)"]
        PANEL["2.8in ILI9341"]
        AMP["MAX98357A → speaker"]
        RTC["RTC ML2020"]
      end
      DB[("🗄️ SQLite<br/>base · live · audit")]
    end

    subgraph CLOUD["☁️ CLOUD (when online)"]
        GROQ["Cloud LLM (router-selected)<br/>freemodel.dev gpt-5.5"]
    end

    BR -->|WebSocket chat| AGENT
    KIOSK -->|HTTP / WS| NOTE
    AGENT --> VAL --> TT --> DB
    AGENT -->|/v1/chat/completions| ROUTER
    ROUTER -->|ONLINE| GROQ
    ROUTER -->|OFFLINE| LOCAL
    TT --> NOTE
    SCHED --> DB
    SCHED --> NOTE
    NOTE -->|push update| DISPCLI --> PANEL
    NOTE -->|push ring| BELLPLAY --> AMP
    RTC -. keeps time offline .-> BE

    classDef cloud fill:#fff4e5,stroke:#ef6c00,color:#3b2611;
    classDef be fill:#eef3fb,stroke:#1565c0,color:#13233b;
    classDef brain fill:#f3e8fd,stroke:#7b1fa2,color:#2a123b;
    classDef edge fill:#eef7ee,stroke:#2e7d32,color:#13351a;
    class GROQ cloud;
    class AGENT,VAL,TT,SCHED,NOTE be;
    class ROUTER,LOCAL brain;
    class DISPCLI,BELLPLAY,PANEL,AMP,RTC edge;
```

> **Legend** — 🟦 backend services · 🟪 hybrid brain (router + llama.cpp) · 🟩 edge I/O · 🟧 cloud. The bell pipeline (scheduler → notifier → bell player → amp) and the display pipeline (notifier → display client → panel) are fully on-device; only the brain reaches the cloud when online.

### Communication protocols

| Path | Protocol | Purpose |
|------|----------|---------|
| Browser ↔ backend | HTTP REST + WebSocket | Auth, CRUD, streaming chat |
| Backend ↔ LLM router | HTTP `POST /v1/chat/completions` | Tool-calling inference |
| Router ↔ Groq / llama.cpp | HTTP (OpenAI-compatible) | Cloud or local model |
| Backend ↔ display client | WebSocket `/ws/display/{class}` | Live schedule updates |
| Backend ↔ bell player | WebSocket / local call | Ring events |
| Display client ↔ panel | SPI + DC/RST GPIO | Pixels to the TFT |
| Bell player ↔ amp | I²S (GPIO18/19/21) | Audio to the speaker |

---

## 6. The Brain — model strategy (online + offline)

The single most important architectural decision in this project is **how the
LLM is provided**. SmartBell is an *action agent* on live institutional data, so
the brain must be (a) **accurate enough to route write commands**, (b) **fast
enough** for classroom use, and (c) **available even without internet**. No
single model on our hardware satisfies all three — so we use a **hybrid brain**.

| Mode | Model | Serving | Tool-calling | Latency | Role |
|------|-------|---------|:-----------:|---------|------|
| **Online** | **GPT-5 class** (freemodel.dev `gpt-5.5`; Groq Llama-3.3-70B / Qwen2.5-72B also supported) | **Hosted provider via the router** (free tier) | ✅ writes + queries | ~1–3 s | **Primary** — full accuracy, frees Pi RAM |
| **Offline** | **Qwen2.5-3B-Instruct** Q4_K_M | **llama.cpp** (`llama-server`) on the Pi | ⚠️ queries reliable, writes degraded | ~5–15 s warm | **Fallback** — keeps the school running with no internet |

Both speak the identical OpenAI tool-calling API, so the backend is unchanged
when the brain switches.

> **Provider note (online path is configurable).** The online "brain" is not
> locked to one vendor — the connectivity-aware router (§7) forwards to whatever
> OpenAI-compatible provider is configured via its `GROQ_*` environment variables
> (the names are historical; the values can point anywhere). The current
> deployment uses **freemodel.dev** serving a **GPT-5 class** model (`gpt-5.5`),
> chosen for strong tool-calling on a free tier; **Groq (Llama-3.3-70B)**,
> **Gemini**, and **Hugging Face** are verified drop-in alternatives. Everything
> below about the *hybrid* design (online primary + offline 3B fallback) is
> independent of which hosted provider is selected.

### 6.1 Why a small offline-only LLM (3B) is NOT enough on its own

A fully-offline 3B is *tempting* (private, free, no internet) but **fails the
core job** — and we have the evidence from SmartBell's own model probing:

- **It mis-routes write commands.** A 3B handles read-only lookups acceptably but
  routes *commands* to the wrong tool — e.g. sending "cancel Period 5" to a
  *lookup* tool instead of `modify_period`. For a tool that teachers rely on to
  actually cancel/postpone classes, unreliable write-routing is disqualifying.
- **Prompt-only "ask before acting" failed 0/12** on the 3B — it committed
  immediately. (We fixed this *architecturally* with two-phase confirm, but it
  shows the model cannot be trusted with judgment.)
- **It hallucinates structured data.** Handed exact rows, a 3B retypes tables
  with dropped/invented rows and, on follow-ups, fabricates whole schedules.
- **Weak multi-step reasoning.** Batch/scoped operations ("self-study all my
  Physics periods next week") and "this week vs next week" reasoning are beyond
  it.

**Conclusion:** a 3B is usable for *queries and demos*, but **must not be the
sole brain** for a system that performs governed schedule changes.

### 6.2 Why a strong offline-only LLM (7B+) is NOT feasible on our hardware

"Then just run the 7B locally and stay offline" — we measured why that does not
work on a **Raspberry Pi 5 / 8 GB, CPU-only, no GPU**:

| Constraint | Reality on the Pi 5 | Consequence |
|-----------|---------------------|-------------|
| **Memory** | 7B Q4_K_M ≈ 4.7 GB + ~1.5 GB KV @ 8k = **~6–7 GB**, alongside the OS + FastAPI + SQLite + display + bell | RAM-starved; risks OOM under load |
| **Cold start** | First call ingests the ~4,700-token tool schema → **~10–16 min** | Unusable on boot / first message |
| **Warm latency** | **~30–90 s per reply** (CPU-only, 4 cores) | Too slow for live classroom use |
| **No GPU** | The Pi 5 has no LLM accelerator | The single biggest limiter; can't be tuned away |

So a *strong* model offline is too slow and too big; a *small* model offline is
too inaccurate. **Neither offline-only option is acceptable** for reliable,
responsive write actions.

### 6.3 Why the hybrid architecture is superior

The hybrid resolves every constraint at once:

- **Accuracy when it matters** — the online 70B routes writes reliably and
  reasons over multi-step/batch requests; this is the *primary* path.
- **Speed** — Groq returns in ~1–3 s, far better than any local CPU inference.
- **Zero RAM cost online** — the heavy model lives in the cloud, leaving the Pi's
  8 GB for the backend, display and bell.
- **Continuity offline** — when the link drops, the local 3B keeps the school
  operating (queries + confirm-protected actions) instead of going dark.
- **Graceful degradation, not failure** — connectivity is detected and switched
  automatically (with hysteresis + per-request fallback, §7); staff see an
  online/offline indicator on the display.
- **Cost** — the hosted provider's free tier (freemodel.dev today; Groq etc.) makes the powerful path **$0**; no GPU purchase.
- **Fits the deployment reality** — a Tanzanian school's internet is intermittent;
  a system that *only* works online, or *only* works (poorly) offline, is the
  wrong design. Hybrid is the honest fit.

> The 3B's weaker offline write-routing is **bounded** by the deterministic
> safety layer (§8): RBAC, scheduling validation and two-phase confirm run in
> code regardless of the model — so the worst offline case is "the assistant
> asks again," **never** a wrong, silent change. Intelligence buys better
> routing and presentation; it never holds the security, data integrity or audit.

### 6.4 Engineering decision matrix

| Option | Accuracy (writes) | Latency | RAM on Pi | Works offline | Cost | Verdict |
|--------|:----------------:|:-------:|:---------:|:-------------:|:----:|---------|
| Offline 3B only | ❌ unreliable | ✅ fast | ✅ ~3 GB | ✅ | $0 | ❌ unsafe for writes |
| Offline 7B only | ✅ good | ❌ 30–90 s | ⚠️ ~6–7 GB | ✅ | $0 | ❌ too slow/heavy on Pi |
| Online 70B only | ✅ excellent | ✅ 1–3 s | ✅ ~0 | ❌ dies offline | $0 (free tier) | ❌ no continuity |
| **Hybrid (70B + 3B)** | ✅ online / ⚠️ bounded offline | ✅ / ⚠️ | ✅ | ✅ | $0 | ✅ **chosen** |

### 6.5 Why llama.cpp (not Ollama) for the local model

We serve the local 3B with **llama.cpp's `llama-server`**, not Ollama, because on
constrained Pi hardware the low-level control matters:

- **Tool-calling control** — launch with `--jinja` so the OpenAI endpoint emits
  `tool_calls` (required for the agent).
- **Latency control** — `--reasoning off` (no hidden "thinking" tokens) and
  `--swa-full` (keeps the prompt-prefix cache so warm turns stay fast) and
  `-fa on` (flash attention) — flags Ollama does not expose as directly.
- **Lower overhead** — no extra daemon/abstraction layer; we pick the exact GGUF
  quant (Q4_K_M / IQ4_XS) to fit 8 GB.
- **Consistency** — Groq, llama.cpp and the router all speak the same
  OpenAI-compatible API, so one code path serves both modes.

Local launch (Pi):
```bash
llama-server -m models/Qwen2.5-3B-Instruct-Q4_K_M.gguf \
  -c 8192 --jinja --reasoning off --swa-full -fa on \
  -t 4 -tb 4 --alias qwen2.5-3b --host 127.0.0.1 --port 8080
```

Serving parameters held constant in both modes: `temperature=0.3` (consistent
tool selection), bounded agent loop (`max_tool_iterations=5`), and a request
timeout high enough to absorb a local cold start.

---

## 7. Online/offline connectivity-aware router

A small local proxy exposes one OpenAI-compatible endpoint to the backend
(keyless) and forwards to the **configured hosted provider** (online) or
**llama.cpp** (offline). It injects the provider API key, so the backend needs
no code change — it simply points its LLM endpoint at the router. The provider
is set by the router's `GROQ_*` env vars (historical names; they hold any
OpenAI-compatible base URL + key + model — currently **freemodel.dev / `gpt-5.5`**).
(The backend setting is historically named
`OLLAMA_BASE_URL`; it is just an OpenAI-compatible base URL and now targets the
router, which fronts llama.cpp.)

```mermaid
flowchart TD
    BE["Backend<br/>LLM endpoint → localhost:4000"] --> R["LLM router :4000"]
    R --> ST{"state"}
    ST -->|ONLINE| G["Cloud provider API<br/>(freemodel.dev / Groq)<br/>+ Authorization key"]
    ST -->|OFFLINE| L["llama.cpp :8080<br/>llama-server · qwen2.5-3b"]
    MON["Monitor: probe provider /models<br/>every 10 s"] -.sets.-> ST
    G -. "on error/429/timeout" .-> L
```

### Connectivity detection — state machine

The monitor probes the **provider endpoint** (not a generic internet ping, so a
captive LAN can't fool it), with **hysteresis** to prevent flapping, and keeps
the local model warm so the switch is instant.

```mermaid
stateDiagram-v2
    [*] --> ONLINE
    ONLINE --> OFFLINE: 2 consecutive probe failures
    OFFLINE --> ONLINE: 2 consecutive probe successes
    ONLINE: ONLINE — route to Groq
    OFFLINE: OFFLINE — route to local 3B<br/>(keep model warm)
```

Routing rules:
1. State = ONLINE → forward to the configured cloud provider (freemodel.dev / Groq / …).
2. State = OFFLINE → forward to the local llama.cpp 3B.
3. **Per-request safety net:** even when ONLINE, a failed cloud call falls back to
   local for that single request.
4. The current mode is exposed at `/health` and surfaced on the display as a
   small "☁ online / ⛰ offline" indicator.

---

## 8. Backend logic (agent loop, tools, two-phase confirm)

### The tool catalogue — 23 base tools (active)

> SmartBell runs a **lean, 23-tool base catalogue** — the active set on the
> frontier model (freemodel.dev gpt-5.5). It deliberately favours **few, broad,
> sharp tools** over many overlapping ones: clearer intent, smaller prompt, more
> reliable routing. Four always-on agentic tools are appended at startup, so the
> live runtime set is **27** (15 query · 11 write · 1 control). An optional
> legacy `smartbell_agent_upgrade` adds granular query/action aliases for a
> small offline model, taking the total to 52, but it is **off by default**
> (`ENABLE_AGENT_UPGRADE=false`) because the base catalogue already covers the
> whole job on a strong model.

| Layer | Tools | Breakdown |
|-------|:-----:|-----------|
| **Base** | **23** | **13 query · 9 write · 1 control** |
| + Always-on agentic layer | **27** | 15 query · 11 write · 1 control |
| + Optional upgrade (off by default) | **52** | 33 query · 18 write · 1 control |

**Query (13)** — `lookup_timetable`, `lookup_person`, `lookup_subject`,
`school_status`, `bell_schedule`, `list_staff`, `search_info`,
`check_availability`, `get_history`, `list_changes`, **`find_conflicts`**,
**`find_substitute`**, **`device_status`**.

**Write (9)** — `modify_period`, `notify_class`, `ring_bell`, `manage_request`,
`assign_teacher`, `school_event`, **`revert_change`**, **`request_slot`**, **`report_absence`**.

**Control (1)** — `confirm_action`.

> **Newest additions (base):** `find_conflicts`, `find_substitute`,
> `revert_change`, `request_slot`, and `report_absence` — see the full reference in **§8a, The Agent Toolkit**. The
> upgrade's `reschedule_class_day` was intentionally NOT promoted to base: the
> whole-day move already exists as `school_event(event_type="move_day")`.

Design rules enforced in code (apply to all base tools):
- **Single-source catalogue** — one `TOOL_DEFS` projects both the model-facing
  tool list and the executor's required-param validation (can't drift).
- **Enum-constrained params** — every fixed-value argument is restricted, and
  the projection enforces `additionalProperties:false` (strict function-calling).
- **Total executor** — `execute_tool` validates unknown tool / missing param and
  converts any handler exception into a structured error; it never raises.
- **Two-phase confirm + RBAC + audit** apply to every write tool, and are
  enforced centrally rather than per-handler:
  - **One authorization gate.** `execute_tool` calls `_authorize` *before*
    dispatching to the handler, so a tool cannot be reached by a role that may
    not run it even if the handler omits its own check. The requirement is
    declared as data on the `TOOL_DEFS` entry — `min_rank`, `also_allow` (roles
    outside the rank ladder, e.g. System Admin for `ring_bell`), and the
    argument-sensitive `rank_by_action` / `rank_by_event` so that
    `school_event(holiday)` escalates to Head Master while
    `school_event(cancel_day)` stays at Academic Master.
  - **A pending action belongs to one user.** The preview is stored against the
    `user_id` that raised it and `confirm_action` refuses a pending action owned
    by anyone else, so one user's "yes" cannot commit another user's change.
    Commits are one-shot (consumed on use) with a 300-second TTL, so a stale
    preview cannot be replayed against data that has since moved on.
  - **Denials are audited, not dropped.** Every outcome is written to
    `CommandLog` using the `CommandResult` enum — `SUCCESS`, `REJECTED`,
    `PENDING_APPROVAL`, `ERROR` — and the admin Logs panel renders all four as
    distinct states, so a blocked attempt is visible rather than indistinguishable
    from a crash.
- **Bounded prompt.** System-prompt assembly is capped at
  `MAX_PROMPT_TOKENS = 1200` and trims in a fixed order (assignments → examples
  → reminders → memory). Rules that change correctness — the weekend rule in
  particular — sit in the never-trimmed core, so a long conversation loses
  detail rather than a safety rule.
- **Presentation** — the model formats tool data itself (tables with Status +
  Reason); the offline 3B falls back to code-rendered tables (`formatting.py`).

### Agent loop with two-phase preview/confirm

Prompt-only "ask before acting" fails on small models, so confirmation is
**architectural**: a write previews + validates and stores a TTL'd one-shot
`PendingAction`; only an explicit `confirm_action` (or a natural "yes/ndiyo/
sawa") commits. Pushes fire **only** on commit.

```mermaid
flowchart TD
    M["User message"] --> SP["Build per-user system prompt + 23 tools"]
    SP --> LLM["LLM via router"]
    LLM --> TCk{"tool_call?"}
    TCk -->|no| REPLY["Stream natural-language reply"]
    TCk -->|query| QEXE["execute query tool"] --> FMT["code formats table/answer"] --> REPLY
    TCk -->|write| RBAC{"RBAC + scheduling valid?"}
    RBAC -->|no| DENY["Polite refusal / clarify"] --> REPLY
    RBAC -->|yes| PREV["Phase 1: PREVIEW<br/>store TTL PendingAction"] --> ASK["'Confirm?'"] --> REPLY
    ASK --> CONF{"user confirms?"}
    CONF -->|yes| COMMIT["Phase 2: COMMIT<br/>write live table + audit"]
    COMMIT --> CASC["bell cascade if needed"]
    COMMIT --> PUSH["push update → display(s)"]
    CASC --> PUSH
    PUSH --> REPLY
    CONF -->|no / new command| REPLY
```

### Chat UX — voice & sound (browser-native)

The chat is fully usable by **text alone**; voice and sound are optional per-user
toggles in **Settings -> Chat & Voice** (persisted in `UserSettings`):
- **Voice input** (mic) — Web Speech `SpeechRecognition`; dictation **auto-sends**
  when you stop speaking. Language follows `speech_lang` (en-US / en-GB / sw-TZ).
- **Speak replies** (`speak_replies`, default off) — the browser `speechSynthesis`
  reads the assistant reply aloud, **skipping tables and code**; a top-bar
  mute/unmute button toggles it live (Swahili voice quality depends on the OS).
- **Notification chime** (`sound_alerts`) — a soft Web Audio arpeggio on a new
  reply and on pushed alerts.

All three are browser-native (no backend cost, work offline) and never required —
a teacher can do everything by typing.

### Coordinator components (Command Broker · Scheduler · Emergency Override)

Mapping the COORDINATOR layer to real code:

| Component | States | Implemented as | Status |
|-----------|--------|----------------|:------:|
| **Command Broker** | listening → parsing → writing | The agentic loop: chat WebSocket (`api/chat.py`) → `run_agent` (LLM routes) → `execute_tool` (two-phase write) | ✅ (as the agent loop) |
| **Scheduler** | idle → ringing | `bell_scheduler.py` (APScheduler reads `active_bell_queue`, fires rings) + `bell_player` plays them | ✅ |
| **Emergency Override** | monitoring → override → cooldown | `src/emergency_override` — interrupt-driven GPIO panic button → CONTINUOUS alarm, **independent of the LLM**, with a local-audio fallback | ✅ |

The Emergency Override is deliberately decoupled: a physical panic/stress button
on **GPIO26** fires a `gpiozero` interrupt that rings the emergency pattern via
the backend (`POST /api/display/emergency`) — or, if the backend is unreachable,
**directly through local bell audio** — so the alarm works even with no internet
and no LLM. An **RGB** status **LED** (`src/led_indicator`, **GPIO27/22/23**) shows
green (idle) / blue (ringing) / red fast-blink (emergency). Both run in
**simulate** mode for testing without hardware.

#### Command Broker

The "Command Broker" is **not a separate module** — it is the **agent loop**
itself, implemented by `api/chat.py` (the chat WebSocket) + `run_agent()` in
`services/agent.py`. Its three states map directly to code:

- **Listening** — the chat WebSocket (`/ws/chat`) receives the user's message.
  Confirmation is configurable via `MODEL_DRIVEN_CONFIRM`: when ON (the default in
  `run_backend.sh` for the frontier model) a plain "yes / ndiyo / sawa" is routed to
  the model, which calls `confirm_action` itself (pure agent); when OFF, a
  deterministic shortcut commits the pending preview with no model round-trip
  (robust for the small offline model). Either way RBAC, validation and the commit
  stay in code.
- **Parsing** — it builds the per-user system prompt + the **23 tools** and
  calls the LLM through the router; the model parses the natural language and
  returns a `tool_call` with extracted arguments (no keyword routing).
- **Writing** — for a write tool, `execute_tool` validates (RBAC + scheduling),
  produces a **preview**, and stores a TTL'd `PendingAction`; only an explicit
  confirm commits the change, writes the audit row, and pushes the update.

The loop is bounded (`LLM_MAX_TOOL_ITERATIONS`) and streams the reply word‑by‑word.

```mermaid
flowchart TD
    L["LISTENING<br/>chat WebSocket receives message"] --> AFF{"affirmation<br/>&amp; pending preview?"}
    AFF -->|yes| CMT["commit pending (confirm_action)"] --> RPL["stream reply"]
    AFF -->|no| P["PARSING<br/>build prompt + 23 tools → LLM (router)"]
    P --> TC{"tool_call?"}
    TC -->|no| RPL
    TC -->|query| Q["execute query → format result"] --> RPL
    TC -->|write| W["WRITING<br/>validate RBAC + scheduling → preview<br/>store TTL PendingAction"] --> ASK["ask 'confirm?'"] --> RPL
    RPL --> L
```

Key files: `api/chat.py`, `services/agent.py` (`run_agent`, `execute_tool`),
`services/pending_actions.py`.

#### Scheduler

The "Scheduler" is the **existing** `services/bell_scheduler.py` — an
**APScheduler `BackgroundScheduler`** running inside the FastAPI process. *(We
did not add a new scheduler; this is how the current one works.)* It is
**deterministic and LLM‑independent** — the bell rings by the clock, not by the
model.

How it is implemented:
- `start_scheduler()` registers a **midnight cron job** (`daily_rebuild`) and
  immediately calls `rebuild_daily_schedule()`.
- `rebuild_daily_schedule()` clears old `bell_*` jobs, then reads the **LIVE
  `ActiveBellQueue`** (this week, today, `is_active`). For every slot whose
  `actual_start` is still in the future it adds an APScheduler **cron trigger**
  that calls `ring_bell()` at that exact time. Weekends and `holiday`/`mute`
  overrides ⇒ no jobs. (Falls back to base `bell_slots` if no live queue exists.)
- `ring_bell(slot_label, pattern, kind)` logs the ring and calls
  `notifier.push_bell_ring(pattern)` → the kiosk bell monitors and the Pi
  **`bell_player`** play the sound on the MAX98357A I²S speaker. The Pi rings its
  own speaker directly — there is no MQTT/ESP32 hop.
- `reschedule_today()` re‑runs the rebuild **immediately** after a mid‑day bell
  change (e.g. a shortened break / late start), so new times take effect now
  instead of waiting for midnight.

State mapping (honest): **IDLE** = the daemon waiting for the next cron trigger;
**RINGING** = `ring_bell()` executing + the push. There is **no separate
"cooldown" state on the Pi** — the daemon simply returns to waiting for the next
job (the *cooldown* the 4.3 diagram shows lived in the old ESP32 firmware state
machine; on the Pi a looping `CONTINUOUS` pattern is instead stopped by a stop
event, handled by `bell_player`).

```mermaid
flowchart TD
    S["start_scheduler()<br/>APScheduler BackgroundScheduler"] --> RB["rebuild_daily_schedule()"]
    RB --> G{"weekend OR<br/>holiday/mute override?"}
    G -->|yes| IDLE["IDLE — no jobs today"]
    G -->|no| RD["read LIVE ActiveBellQueue<br/>(this week · today · is_active)"]
    RD --> JOBS["add one cron job per slot<br/>at actual_start → ring_bell()"]
    JOBS --> IDLE
    IDLE --> F{"a slot's time reached?"}
    F -->|yes| RING["RINGING — ring_bell()<br/>log + push_bell_ring(pattern)"]
    RING --> IDLE
    MID["mid-day bell change →<br/>reschedule_today()"] -. rebuild .-> RB
    MN["00:00 cron →<br/>daily_rebuild"] -. rebuild .-> RB
```

Key files: `services/bell_scheduler.py` (`start_scheduler`,
`rebuild_daily_schedule`, `ring_bell`, `reschedule_today`); reads
`ActiveBellQueue`; rings via `notifier.push_bell_ring`.

#### Emergency Override

Implemented in `src/emergency_override/` — an **interrupt‑driven** panic/stress
button that rings the emergency alarm **independently of the LLM**, with a
state machine and a graceful fallback.

- **Monitoring** — a `gpiozero` `Button` on **GPIO26** registers an interrupt
  (`when_pressed`); the service idles until it fires.
- **Override (ACTIVE)** — on press, `activate()` rings the `CONTINUOUS` pattern.
  **Primary:** `POST /api/display/emergency` → the backend pushes the ring to
  every bell monitor + an emergency notice to all displays. **Fallback:** if the
  backend is unreachable, it rings **locally** through `bell_player` — so the
  alarm works with no internet and no LLM.
- **Cooldown** — `clear()` stops the alarm and enters a short cooldown dwell
  before returning to IDLE (debounces re‑triggering).

```mermaid
flowchart TD
    IDLE["IDLE — monitoring GPIO26 (interrupt)"] --> PR{"button pressed?"}
    PR -->|yes| ACT["ACTIVE — activate()"]
    ACT --> POST{"POST /api/display/emergency OK?"}
    POST -->|yes| BK["backend: ring CONTINUOUS<br/>+ broadcast to displays"]
    POST -->|"no (offline)"| LOC["FALLBACK — bell_player rings<br/>CONTINUOUS locally (loop)"]
    BK --> CL{"cleared? (press / clear)"}
    LOC --> CL
    CL -->|yes| CD["COOLDOWN — stop alarm, dwell Ns"]
    CD --> IDLE
```

Key files: `src/emergency_override/service.py` (state machine + fallback),
`app.py` (button wiring / simulate), backend `POST /api/display/emergency`.

### Database structure

SmartBell uses a **dual-layer** relational schema (SQLite dev / PostgreSQL prod),
**18 tables**. Base tables are the immutable template; live tables are what the
LLM reads, displays show, and actions modify; overrides + logs are the audit.

**Layered overview** — how the 18 tables group, and how base → live → audit flows:

```mermaid
flowchart TB
    subgraph TPL["📐 REFERENCE — immutable template"]
        direction LR
        TE["timetable_entries<br/>weekly base"]
        BS["bell_slots<br/>daily bell template"]
        TV["timetable_versions"]
    end
    subgraph LIVE["🟢 LIVE — editable · read by LLM / displays / bell"]
        direction LR
        AW["active_week_timetable"]
        NW["next_week_timetable"]
        AB["active_bell_queue"]
        NB["next_week_bell_queue"]
    end
    subgraph CORE["👤 IDENTITY &amp; SCHOOL STRUCTURE"]
        direction LR
        U["users"]
        US["user_settings"]
        C["classes"]
        R["rooms"]
        SUB["subjects"]
        TA["teaching_assignments"]
    end
    subgraph AUD["📝 OVERRIDES &amp; AUDIT"]
        direction LR
        SO["schedule_overrides"]
        CL["command_logs"]
    end
    subgraph MISC["💬 CHAT &amp; 🔌 HARDWARE"]
        direction LR
        CONV["conversations"]
        MSG["messages"]
        DEV["devices"]
    end

    TE -->|"Sunday regen"| AW
    TE --> NW
    BS -->|"Sunday regen"| AB
    BS --> NB
    AW -->|"every commit"| SO
    SO --> CL

    classDef tpl fill:#eef3fb,stroke:#1565c0,color:#13233b;
    classDef live fill:#eef7ee,stroke:#2e7d32,color:#13351a;
    classDef core fill:#f6f1fb,stroke:#6a1b9a,color:#2a123b;
    classDef aud fill:#fff4e5,stroke:#ef6c00,color:#3b2611;
    classDef misc fill:#eceff1,stroke:#607d8b,color:#1b2733;
    class TE,BS,TV tpl;
    class AW,NW,AB,NB live;
    class U,US,C,R,SUB,TA core;
    class SO,CL aud;
    class CONV,MSG,DEV misc;
```

**Entity relationships** (keys + the main foreign-key links):

```mermaid
erDiagram
    USERS ||--o| USER_SETTINGS : has
    USERS ||--o{ TEACHING_ASSIGNMENTS : teaches
    SUBJECTS ||--o{ TEACHING_ASSIGNMENTS : in
    CLASSES ||--o{ TEACHING_ASSIGNMENTS : for
    CLASSES ||--o| ROOMS : "home room"
    CLASSES ||--o{ TIMETABLE_ENTRIES : has
    SUBJECTS ||--o{ TIMETABLE_ENTRIES : of
    USERS ||--o{ TIMETABLE_ENTRIES : teaches
    ROOMS ||--o{ TIMETABLE_ENTRIES : in
    TIMETABLE_VERSIONS ||--o{ TIMETABLE_ENTRIES : versions
    TIMETABLE_ENTRIES ||..|| ACTIVE_WEEK_TIMETABLE : "generates (Sun)"
    BELL_SLOTS ||..|| ACTIVE_BELL_QUEUE : "generates (Sun)"
    CLASSES ||--o{ ACTIVE_WEEK_TIMETABLE : "live week"
    CLASSES ||--o{ NEXT_WEEK_TIMETABLE : "next week"
    USERS ||--o{ SCHEDULE_OVERRIDES : "created by"
    CLASSES ||--o{ SCHEDULE_OVERRIDES : affects
    SCHEDULE_OVERRIDES ||--o{ COMMAND_LOGS : "audited by"
    USERS ||--o{ COMMAND_LOGS : issued
    USERS ||--o{ CONVERSATIONS : owns
    CONVERSATIONS ||--o{ MESSAGES : contains
    CLASSES ||--o{ DEVICES : "display for"

    ACTIVE_WEEK_TIMETABLE {
        int id PK
        date week_start_date
        int class_id FK
        int weekday "0=Mon..4=Fri"
        int period_number
        int subject_id FK
        int teacher_id FK
        int room_id FK
        enum status "NORMAL/POSTPONED/CANCELLED/SWAPPED/SELF_STUDY/SUBSTITUTE"
        time original_start_time
        time original_end_time
        time actual_start_time
        time actual_end_time
        text reason
        int modified_by FK
        datetime modified_at
    }
    ACTIVE_BELL_QUEUE {
        int id PK
        date week_start_date
        int weekday
        int sequence
        str label
        enum kind
        int period_number
        time original_start
        time original_end
        time actual_start
        time actual_end
        enum ring_pattern "SINGLE/DOUBLE/LONG/MELODY/CONTINUOUS"
        bool is_active
        text reason
    }
    SCHEDULE_OVERRIDES {
        str id PK
        enum event_type
        enum status
        date target_date
        int class_id FK
        int period_number
        int delta_minutes
        int swap_with_period
        text message
        int created_by FK
        datetime created_at
    }
```

#### Table catalogue (18)

| Group | Table | Purpose |
|-------|-------|---------|
| **Identity & access** | `users` | Staff: name, title, role, contact, auth hash |
| | `user_settings` | Per-user UI prefs (theme, font, etc.) |
| **School structure** | `classes` | Form/stream (e.g. Form 2C), home room, class teacher |
| | `rooms` | Rooms & labs (capacity, `is_lab`) |
| | `subjects` | Subjects: name, code, `is_core` |
| | `teaching_assignments` | Authority source: teacher × subject × class |
| **Bell skeleton** | `bell_slots` | Fixed daily bell template (assembly/periods/breaks/lunch/end) |
| **Base timetable** | `timetable_entries` | Immutable weekly template (class×weekday×period → subject/teacher/room), versioned |
| | `timetable_versions` | Base-timetable version history (admin reset) |
| **Live timetable** | `active_week_timetable` | **THIS week, editable** — what the LLM/displays read, actions modify |
| | `next_week_timetable` | Next week (advance planning) |
| **Live bell** | `active_bell_queue` | **THIS week's live bell timing** — scheduler reads this; cascades on change |
| | `next_week_bell_queue` | Next week's bell timing |
| **Overrides & audit** | `schedule_overrides` | Permanent record of every dynamic change (who/what/when/why) |
| | `command_logs` | Every NL command + interpreted tool/args + result |
| **Chat** | `conversations` | Chat sessions per user |
| | `messages` | Chat messages (user/assistant/tool, tool_calls JSON) |
| **Hardware** | `devices` | Registered bell + display devices (status, class, last seen) |

#### How the layers interact

- **Base → Live:** a Sunday job regenerates `active_week_*` and `next_week_*`
  from `timetable_entries` + `bell_slots` (all rows `NORMAL`).
- **Live edits:** a confirmed write updates the `active_week_timetable` /
  `active_bell_queue` row **in place** (`status`, `actual_*` times, `reason`,
  `modified_by/at`) and inserts a `schedule_overrides` audit row.
- **Bell cascade:** changing one `active_bell_queue` slot recomputes all later
  `actual_start/actual_end` times for the day.
- **The LLM only ever reads the LIVE tables**, so it sees real current state —
  never the immutable base.

---

## 8a. The Agent Toolkit — full reference

This chapter documents **every tool** in the active (base) catalogue: what it
does, who may use it, its key arguments, and example things a user can ask. It
is the authoritative, human-readable companion to `TOOL_DEFS` in
`backend/app/services/agent.py`.

### How tools work (3 kinds)

- **Query (read-only)** — run immediately and return data; never change state.
- **Write** — run a **two-phase** flow: the tool *previews* (validates + RBAC,
  changes nothing) and the executor stores a TTL'd `PendingAction`; only an
  explicit `confirm_action` (or a natural "yes / ndiyo / sawa") **commits** the
  change, writes the audit row, and pushes the displays.
- **Control** — `confirm_action`, the commit trigger for a pending write.

Every fact in a reply comes from a tool call; the model never invents schedule
data. Every committed change is recorded in `schedule_overrides` (who/what/when/
why) and `command_logs`.

### Who can do what (RBAC ladder)

| Role | Rank | Can write |
|------|:----:|-----------|
| Teacher | 1 | their **own** periods (postpone/cancel/swap/extend/shorten/self-study), running-late, request cover |
| Class Teacher | 2 | the above for their class |
| Academic Master | 3 | timetable-wide: school events, move-day, bell-slot changes, assign teacher, ring/stop bell, **revert changes** |
| Head Master | 4 | the above + holiday / early-closure |
| System Admin | 5 | everything (the machine) |

RBAC is enforced **in code** at preview time — security never depends on the model. Read/query tools are open to any signed-in staff member.

### Query tools (12)

| Tool | What it returns | Key args | Example asks |
|------|-----------------|----------|--------------|
| `lookup_timetable` | A class's / teacher's / your own timetable for a day or the whole week, **with Status + Reason** columns | `who`, `day`, `scope` (day/week), `week`, `subject`, `period` | "Form 1B timetable for Monday", "my periods next week" |
| `lookup_person` | A staff member's profile + contact | `name` | "What is Dr Grace's email?" |
| `lookup_subject` | Who teaches a subject (optionally in a class) | `subject`, `class_name` | "Who teaches Physics in Form 3B?" |
| `school_status` | What's happening now, at a time, or for a class | `class_name`, `at_time` | "What's on right now?", "What's in period 3 for Form 2C?" |
| `bell_schedule` | The daily bell timing | — | "What time is break?" |
| `list_staff` | Staff list with roles + workload | `role` | "List all teachers" |
| `search_info` | Classes / subjects / overview / admins | `query` | "How many Form 2 classes are there?" |
| `check_availability` | Who/what is free at a period | `period`, `day`, `week`, `room` | "Which teachers are free in period 4?" |
| `get_history` | Recent action / command-log records | `user`, `limit` | "What changes were made today?" |
| `list_changes` | Schedule changes/events for a week or day | `week`, `day`, `class_name` | "Any changes for Form 1A this week?" |
| **`find_conflicts`** | **Teacher double-bookings, room double-bookings, and unassigned periods in the live week** | `day`, `week` | "Are there any clashes this week?", "Any gaps in the timetable?" |
| **`find_substitute`** | **Teachers FREE to cover a class's period, subject specialists first** | `class_name`, `period`, `day`, `subject` | "Who can cover Form 2C period 3?", "Find a sub for the sick Physics teacher" |
| **`device_status`** | **Which bell players and class displays are connected RIGHT NOW (per class), plus in-app clients — so you know if a ring will sound and which classes have a live screen** | _(none)_ | "Is a display connected for Form 1A?", "Will the bell actually ring now?" |

### Write tools (9) — all two-phase, audited

| Tool | What it does | Who | Key args | Example asks |
|------|--------------|-----|----------|--------------|
| `modify_period` | postpone / cancel / swap / extend / shorten / self-study one period, or batch-cancel many | teacher (own) → admin | `action`, `class_name`, `period`, `minutes`, `swap_with`, `subject`, `day`, `week`, `reason` | "Cancel my period 7 next Monday", "Postpone Form 1A period 2 by 15 min" |
| `notify_class` | Show a message on a class display / "running late" | teacher | `class_name`, `message`, `type` | "Tell Form 1A I'm 10 minutes late" |
| `ring_bell` | Manually ring the bell (a pattern) | Academic+ | `pattern` | "Ring the bell", "Ring a double" |
| `manage_request` | Request / approve / deny / list cover (substitute) requests | teacher → academic | `action`, `class_name`, `period`, `request_id`, `reason` | "I need a substitute for period 3", "Approve request 12" |
| `assign_teacher` | Assign a teacher to a subject in a class | Academic+ | `teacher_name`, `subject`, `class_name` | "Assign Mr Mussa to Maths in Form 2A" |
| `school_event` | School-wide events: cancel_day, **modify_bell**, cancel_assembly (with **shift**=keep/compress), **late_start** (absolute first-bell time), **stop_bell**, **move_day**, holiday, early_closure. All bell/day-structure changes are recorded as revertable overrides | Academic+ (holiday/closure → Head+) | `event_type`, `class_name`, `date`, `week`, `minutes`, `at_time`, `shift`, `from_day`, `to_day`, `reason` | "Cancel assembly Monday but keep lessons at normal times", "Cancel assembly and pull the day earlier", "Start the day at 08:00", "Shorten lunch to 40 min", "Declare Friday a holiday" |
| **`revert_change`** | **Undo applied period changes — restore the timetable to normal.** Admins only | Academic+ | `class_name`, `day`, `week`, `period`, `by_teacher`, `change_id` | "Undo what Mr Mussa did to Form 1B today", "Revert Form 1A's Monday period 1", "Restore everything for Form 2C" |
| **`request_slot`** | **Relocate a period to a free slot on another day, or claim a free/self-study slot for your subject.** Both teachers and admins APPLY IMMEDIATELY when the target is free/self-study (no approval needed); Academic Master + Head Master are notified anonymously afterwards. If the target is not free, the tool returns needs_academic_master=True and the assistant routes to manage_request (cover) or the Academic Master directly | teacher(own) → admin | `action` (relocate/claim), `class_name`, `period`, `day`, `to_day`, `to_period`, `subject`, `week`, `reason` | "Move my Form 2C Monday period 4 to Wednesday period 6", "Claim the free slot in Form 3 Science period 5 Tuesday for Physics" |
| **`report_absence`** | **Report a teacher away for a day or a range and handle ALL their periods at once.** Defaults to YOURSELF; Academic+ may set `teacher_name` to act for another teacher. mode=cover raises a substitute request per period (awaiting approval); mode=self_study sets each to self-study now. A range may span into next week via `to_week` | teacher(own) → admin | `mode` (cover/self_study), `teacher_name`, `day`, `to_day`, `week`, `to_week`, `reason` | "I am sick today, arrange cover", "Mark Mr Mussa away Thu this week to Tue next week" |

### Control tool (1)

| Tool | What it does | Example |
|------|--------------|---------|
| `confirm_action` | Commit the pending previewed write | "yes", "go ahead", "ndiyo", "sawa" |

### Spotlight — the newest base tools

**`find_conflicts`** (query) scans the **live** week and reports three problem
classes: teachers teaching two classes in the same slot, rooms double-booked,
and lessons with no teacher assigned. Defaults to the whole week; pass a `day`
to narrow it. It powers questions like *"is the timetable valid?"* and gives an
admin a one-glance integrity check.

**`find_substitute`** (query) answers *"who can cover this?"* It finds every
teacher **free** at the class's period that week and lists **subject
specialists first** (those who actually teach the subject), so an admin can pick
a sensible substitute. It only *suggests*; to actually arrange cover the admin
then uses `manage_request`.

**`revert_change`** (write, admins only, two-phase) is the **undo** button. It
finds the applied change(s) for a class on a day (optionally a single period, or
filtered to the teacher who made them — or by exact change id), **resets the
live timetable row back to normal** (subject/teacher/room and original times
restored), and **marks the audit override CANCELLED** (recording who reverted it
and when). Because it's two-phase, the admin sees exactly what will be restored
before confirming, and the displays refresh on commit.

**`request_slot`** (write, two-phase) lets teachers **use free/self-study slots**
productively. `action=relocate` moves one of your periods to a free slot on
another day (useful when you miss a class and want to make it up).
`action=claim` takes a free/self-study slot and assigns your subject there (for
extra lessons). Both teachers and Academic Master or higher **apply free/
self-study targets immediately** (no approval step), and the Academic Master +
Head Master are notified anonymously afterwards. If the target period is
occupied the tool returns `needs_academic_master=True` with a clear message
pointing the user to `manage_request` (cover) or the Academic Master directly —
the assistant never retries against another occupied slot. The tool validates
that the target slot is genuinely free and checks for teacher clashes before
committing.
**`report_absence`** (write, two-phase) is the teacher absence shortcut. Instead of
editing each lesson by hand, it reports a teacher away for a day or a range and
handles every one of their periods at once: `mode=cover` raises a substitute
request per period (each awaiting Academic Master approval), while
`mode=self_study` sets each period to self-study immediately. It defaults to the
caller (a teacher acting on their own lessons, so RBAC is intrinsic); an Academic
Master or higher may pass `teacher_name` to report another teacher away. A range
can span into next week with `to_week`. The affected class displays refresh on
commit.

### Domain rules the assistant honours

A few school-specific rules are baked into the tools and the system prompt so
the assistant presents and acts on them consistently:

- **Religion has two teachers per class** — Islamic Knowledge (`IRK`) and
 Christian Religious Education (`CRE`), the two main faiths in Tanzania. Each
 class has both, stored as normal `TeachingAssignment` rows.
 `ensure_religion_teachers(db)` runs at startup and idempotently backfills any
 missing pairing; `get_religion_teachers(db, class_id)` returns the pair. The
 timetable renders the Religion row as `Islamic: <name> | Christian: <name>`.
- **Teacher on duty** — General Cleaning and Sports & Games have no subject
 teacher; they are supervised by that week s **teacher on duty**, a regular
 Teacher/Class Teacher (never a leader/admin) chosen deterministically by
 `get_teacher_on_duty(db, week_start)` and rotated every week. The timetable
 shows them as `<Name> (on duty)`. Self Study and free periods intentionally
 have no teacher and render as `—`.
- **Never flagged as conflicts** — `find_conflicts` skips Religion, Cleaning,
 Sports and Self Study, and its `scope` field says `this week` / `next week` /
 `Monday (next week)` so the assistant reports the right week back.
- **Teachers can act on free/self-study slots on their own** — see
 `request_slot` above. Occupied targets return `needs_academic_master=True`;
 the assistant never bumps another teacher without escalating.
- **Auto anonymous change-notices to leaders** — every *important* committed
 change (school_event, assign_teacher, manage_request, report_absence,
 request_slot) fires `_notify_leaders_of_change` in `agent.py`, which messages
 the Academic Master + Head Master in-app + Telegram with a one-line summary.
 Routine single-period edits, bell rings and reverts stay quiet.
- **Approval requests reach admins on both channels** — `request_approval` in
 `telegram.py` posts the Approve/Reject card to Telegram AND pushes an in-app
 notification to every Academic/Head/Admin, so a pending broadcast approval is
 visible in the web app too.
- **Pure-agentic confirm** (frontier models with `MODEL_DRIVEN_CONFIRM=true`)
 — when a preview is pending, `run_agent` injects a `PENDING CONFIRMATION`
 system note listing the waiting change(s) and pre-loads the `confirm_action`
 schema, so the model itself calls `confirm_action` when the user agrees. No
 deterministic auto-commit path; the model decides.
- **Channel awareness** — `run_agent`/`run_agent_simple` take a `channel` param
 (`web` default, `telegram` from the bot). A `CHANNEL / MESSAGE ORIGIN` system
 line tells the model where the message came from so it can adapt (concise
 plain text on Telegram) and reminds it that admins can approve there.
- **Live device awareness** — `device_status` (query) reports which bell
 players and class displays are connected right now (per class) and which
 in-app clients are listening. `notify_class` and `ring_bell` return the real
 delivered-to counts, so the assistant reports what actually reached hardware.

### What the agent can do — example tasks

- **Teacher, self-service:** "What are my periods today?" · "Cancel my period 7
  next Monday — I'm at a seminar" → *yes* · "I'm running 10 minutes late for
  Form 1A" · "I need someone to cover my period 3."
- **Identity-aware:** a System Admin asking "what are my periods?" is told they
  aren't assigned to a class.
- **Academic Master / Head:** "Shorten lunch to 40 minutes Monday" · "Move Form
  1A's Monday lessons to Wednesday" · "Declare Friday a holiday" · "Who can cover
  Form 2C period 3?" → then "request Mr Y" · "Are there any clashes this week?"
- **Bell & day structure:** "Cancel assembly Monday but keep lessons at their
 normal times" (shift=keep) · "Cancel assembly and start the day earlier"
 (shift=compress) · "Start the school day at 08:00 today" (late_start) ·
 "Shorten the break to 10 minutes". All are audited and undoable: "Undo the
 bell change" → *yes* restores the original times.
- **Undo:** "Undo the cancellations Mr Mussa made to Form 1B today" → preview →
  *yes* → timetable restored.
- **Slot requests:** "Move my Form 2C Monday period 4 to Wednesday period 6"
 → preview → *yes* → relocated. · "Claim the free slot in Form 3 Science
 period 5 Tuesday for Physics" → *yes* (admin applies; teacher awaits approval).
- **Absence:** "I am sick today, arrange cover" → preview → *yes* → a cover
 request is raised for each of your periods. · "I am at a seminar Mon-Wed, set
 my periods to self-study" → *yes*. · Academic+ on behalf: "Mark Mr Mussa away
 Thursday this week to Tuesday next week, arrange cover" → *yes* (cross-week).
- **Bell:** "Ring the bell" · "Stop the bell" (both Academic+; play on the Pi I²S
  speaker and the kiosk bell-monitor).
- **Scope & safety:** greetings and warm small-talk are fine; off-topic
  questions (sports, trivia, stories) are politely declined; relative dates
  ("next Monday") are resolved automatically; ambiguity ("which Form 1 class?")
  is asked back.

---

## 9. Chat flow

End-to-end path of a single conversational command (e.g., "Postpone Period 3
Form 2C by 10 minutes").

```mermaid
sequenceDiagram
    autonumber
    participant U as User (browser)
    participant WS as WebSocket
    participant AG as Agent
    participant RT as LLM router
    participant LM as Groq / local 3B
    participant DB as Live tables + audit
    participant DS as Display(s)

    U->>WS: "postpone P3 Form 2C by 10 min"
    WS->>AG: message
    AG->>RT: prompt + 23 tools
    RT->>LM: /v1/chat/completions
    LM-->>AG: tool_call modify_period(postpone,...)
    AG->>AG: validate RBAC + scheduling
    AG-->>U: Phase 1 preview "Confirm?"
    U->>WS: "yes"
    WS->>AG: confirm
    AG->>DB: Phase 2 commit + ScheduleOverride
    AG->>DS: push update
    AG-->>U: "Period 3 postponed. New start 09:30."
```

---

## 10. Command → display & bell flow

How a committed change propagates to the physical world.

```mermaid
sequenceDiagram
    autonumber
    participant AG as Agent / scheduler
    participant DB as Live tables
    participant NO as notifier
    participant DC as Display client (SPI)
    participant BP as Bell player (I2S)

    AG->>DB: commit change (e.g., extend break)
    AG->>DB: cascade bell queue times
    AG->>NO: push_class_update("Form 2C")
    AG->>NO: push_bell_ring(pattern) (when a slot fires)
    NO-->>DC: {"type":"update"}
    DC->>DB: GET /api/display/Form 2C
    DB-->>DC: JSON state
    DC->>DC: render → SPI panel
    NO-->>BP: {"type":"ring","pattern":"DOUBLE"}
    BP->>BP: aplay double.wav via MAX98357A
```

---

## 11. Bell subsystem — patterns, sounds & audio pipeline

The Pi plays bell audio **locally** through the MAX98357A I²S amplifier (no
ESP32/MQTT in this single-Pi deployment). The `bell_scheduler` fires ring events;
the **bell player** maps the pattern to a WAV and plays it with `aplay`.

### Ring patterns

| Pattern | Tone profile | Duration | Trigger | WAV file |
|---------|-------------|----------|---------|----------|
| SINGLE | 880 Hz | 3 s | Period start/end | `single.wav` |
| DOUBLE | 1047 Hz ×2 | 1.5 s + gap + 1.5 s | Break | `double.wav` |
| LONG | 660 Hz | 5 s | Lunch | `long.wav` |
| MELODY | C5→E5→G5→C6 | 8 s | Assembly | `melody.wav` |
| CONTINUOUS | 1200/800 Hz alternating | until stop | Emergency | `continuous.wav` |

### Pattern → audio flow

```mermaid
flowchart TD
    EV["Ring event (pattern)"] --> MAP["sounds.json:<br/>pattern → file + volume"]
    MAP --> EX{"file exists?"}
    EX -->|yes| PLAY["aplay file via I2S (MAX98357A)"]
    EX -->|no| SYN["fallback: synth tone (sox)"]
    PLAY --> SPK["Speaker 4 ohm 3W"]
    SYN --> SPK
    CONT{"CONTINUOUS?"} -.loop until stop.-> PLAY
```

### Where to source the WAVs (royalty-free)

| Source | License | Use |
|--------|---------|-----|
| Pixabay SFX (`pixabay.com/sound-effects`) | Royalty-free, no attribution | Bells, chimes, alarms |
| Mixkit (`mixkit.co/free-sound-effects`) | Free, no attribution | Bells + emergency alarms |
| Freesound (`freesound.org`) | CC0 / CC-BY (per file) | Real recordings, variety |
| BBC Sound Effects (`sound-effects.bbcrewind.co.uk`) | Free educational (RemArc) | High-quality archival bells |

Prepare each file uniformly (mono, 44.1 kHz, 16-bit, normalised):

```bash
ffmpeg -i raw.mp3 -ac 1 -ar 44100 -sample_fmt s16 -af "loudnorm,atrim=0:5" single.wav
```

Emergency should use a distinct **alarm/klaxon** timbre so it is unmistakable.
Files live in `assets/sounds/`, mapped by `assets/sounds/sounds.json`.

---

## 12. Display subsystem — SPI (Pattern B) client

The class display is a **2.8" ILI9341 SPI TFT** driven by a Python client
(`src/smartbell_display/`). On a Pi 5 an SPI panel cannot host a browser, so the
client **draws the screen itself** from the same API the web page uses — this is
**Pattern B**.

```mermaid
flowchart LR
    REST["GET /api/display/{class}"] --> API["api.py<br/>REST + WebSocket"]
    WS["WS /ws/display/{class}"] --> API
    API --> MODEL["model.py<br/>DisplayState"]
    MODEL --> REND["renderer.py<br/>PIL 320x240"]
    REND --> BACK["backends.py<br/>ILI9341 / simulator"]
    BACK --> PANEL["2.8in panel"]
    APP["app.py<br/>1 fps loop · refetch on push/poll"] -.drives.-> API
    APP -.drives.-> BACK
```

### Render-decision flow

```mermaid
flowchart TD
    R(["render(state)"]) --> AL{"alarm ringing?"}
    AL -->|yes| EM["EMERGENCY screen<br/>flashing red + ⚠ warning triangle + message"] --> DONE([image])
    AL -->|no| ERR{"error?"}
    ERR -->|yes| OFF["Offline screen (red dot)"] --> DONE
    ERR -->|no| HDR["header bar — colour = status"]
    HDR --> SESS{"in session?"}
    SESS -->|yes| NOW["subject + status badge<br/>countdown + bar<br/>next event"] --> FOOT
    SESS -->|no| IDLE["idle message + next event"] --> FOOT["footer: link + date + sync + AI mode"]
    FOOT --> DONE
```

### What a class display looks like

**Normal (a lesson in progress):**

```
┌────────────────────────────────────────────────┐
│ FORM 1A                                09:42     │  ← header, colour = status
├────────────────────────────────────────────────┤
│ NOW                                              │
│ Mathematics                          [POSTPONED] │  ← subject + status badge
│ Period 3 · Mr. Mushi                             │
│                                                  │
│ Ends in                                          │
│ 12 min                 ▓▓▓▓▓▓▓▓░░░░░░░░           │  ← countdown + progress bar
│                                                  │
│ Next:  Break  ·  10:20                           │  ← next event
├────────────────────────────────────────────────┤
│ ● live          Fri 2026-06-19      upd 09:42:01 │  ← footer (link · date · sync)
└────────────────────────────────────────────────┘
```

**Emergency (alarm ringing)** — the whole screen flashes red, shows a yellow
**⚠ warning triangle**, the word **EMERGENCY**, and the emergency message:

```
┌────────────────────────────────────────────────┐   (black bar)
│ FORM 1A                                09:42     │
│                                                  │
│                      ◣!◢                         │  ← yellow warning triangle
│                                                  │   on a flashing-red field
│                   EMERGENCY                      │
│            Fire drill — evacuate calmly          │  ← alarm message
│ ● live          Fri 2026-06-19      upd 09:42:01 │
└────────────────────────────────────────────────┘
```

The alarm is driven by the backend's emergency notification (from the panic
button or an admin/LLM emergency): the display client sets an `alarm` flag on an
`emergency` WebSocket notice and clears it when the emergency is cleared. The
red field **flashes once per second** and the alarm view **overrides** the
normal layout so it is unmistakable from across the room.

### Colours (full specification)

Every colour the display uses (defined in `renderer.py`):

| Element | Colour | Hex |
|---------|--------|-----|
| Screen background | dark navy | `#10161E` |
| Primary text | near-white | `#ECF0F4` |
| Secondary / muted text | grey | `#96A2AE` |
| Bars / dividers | slate-card | `#1A222D` |
| Status — **Normal** | 🟩 green | `#2E7D32` |
| Status — **Postponed** | 🟧 orange | `#EF6C00` |
| Status — **Cancelled** | 🟥 red | `#C62828` |
| Status — **Swapped** | 🟦 blue | `#1565C0` |
| Status — **Self-study** | 🟪 purple | `#6A1B9A` |
| Status — **Substitute** | 🟦 teal | `#00838F` |
| Idle / off-hours header | slate | `#37474F` |
| Connection dot — online | green | `#4CAF50` |
| Connection dot — offline | red | `#C62828` |
| **Emergency banner (flash bright)** | red | `#D32F2F` |
| **Emergency banner (flash dim)** | dark red | `#821616` |
| **Warning triangle** | yellow | `#FFD600` |

The **header bar colour always equals the current period's status**, and the
matching status word appears as a badge — so a teacher glancing at the screen
reads the state from colour alone. A pure-Pillow **simulator** backend renders
frames to PNG for development without hardware.

---

## 13. Hardware architecture & wiring

The SPI display, the I²S bell, and the RTC use **non-overlapping** Pi 5 resources.
The bell's I²S pins (**GPIO18/19/21**) are never touched by the SPI display.

```mermaid
flowchart LR
    subgraph PI["Raspberry Pi 5 — 40-pin header"]
        direction TB
        P33["3.3V · pin 1/17"]
        P5["5V · pin 2"]
        GND["GND · pin 6/9"]
        G8["GPIO8 CE0 · pin 24"]
        G25["GPIO25 · pin 22"]
        G24["GPIO24 · pin 18"]
        G10["GPIO10 MOSI · pin 19"]
        G11["GPIO11 SCLK · pin 23"]
        G9["GPIO9 MISO · pin 21"]
        I18["GPIO18 BCLK · pin 12"]
        I19["GPIO19 LRC · pin 35"]
        I21["GPIO21 DIN · pin 40"]
        BAT["BAT connector (J5)"]
    end
    subgraph TFT["2.8in ILI9341 SPI"]
        direction TB
        TV["VCC"]
        TL["LED"]
        TG["GND"]
        TCS["CS"]
        TR["RESET"]
        TD["DC"]
        TM["MOSI"]
        TSCK["SCK"]
        TMI["MISO"]
    end
    subgraph AMP["MAX98357A + speaker"]
        direction TB
        AV["VIN"]
        AG["GND"]
        AB["BCLK"]
        AL["LRC"]
        AD["DIN"]
        SPK(["Speaker 4 ohm 3W"])
    end
    RTCB["ML2020 RTC battery"]

    P33 --- TV
    P33 --- TL
    GND --- TG
    G8 --- TCS
    G25 --- TR
    G24 --- TD
    G10 --- TM
    G11 --- TSCK
    G9 --- TMI
    P5 --- AV
    GND --- AG
    I18 --- AB
    I19 --- AL
    I21 --- AD
    AV -. "1000uF + 0.1uF to GND" .- AG
    AD --> SPK
    BAT --- RTCB

    classDef disp fill:#1565c0,stroke:#0d47a1,color:#fff;
    classDef bell fill:#37474f,stroke:#263238,color:#fff;
    class TFT,TV,TL,TG,TCS,TR,TD,TM,TSCK,TMI disp;
    class AMP,AV,AG,AB,AL,AD,SPK bell;
```

### Pin map

| Device | Pin | Pi BCM | Pi physical |
|--------|-----|--------|-------------|
| TFT | VCC / LED | 3.3 V | 1 / 17 |
| TFT | GND | GND | 6 |
| TFT | CS | GPIO8 (CE0) | 24 |
| TFT | RESET | GPIO25 | 22 |
| TFT | DC | GPIO24 | 18 |
| TFT | MOSI / SCK / MISO | GPIO10 / 11 / 9 | 19 / 23 / 21 |
| Amp | VIN / GND | 5 V / GND | 2 / 9 |
| Amp | BCLK / LRC / DIN | GPIO18 / 19 / 21 | 12 / 35 / 40 |
| RTC | battery | BAT (J5) | — (not GPIO) |
| Panic button | one leg (other leg → GND) | GPIO26 | 37 |
| RGB LED red | via R1 220 Ω (cathode → GND) | GPIO27 | 13 |
| RGB LED green | via R2 100 Ω (cathode → GND) | GPIO22 | 15 |
| RGB LED blue | via R3 100 Ω (cathode → GND) | GPIO23 | 16 |
Fixed passive set: C1 1000 µF + C2 0.1 µF across the amp VIN/GND, C3 470 µF on the 5 V
rail, C4 0.1 µF on the button, C5 0.1 µF on the display VCC — see section 14a for the
exact, no-options soldering spec.


> **Wire through a 40-pin T-Cobbler — do NOT use a 3.5" GPIO LCD HAT.** A wired
> 2.8" breakout lets you pick its control pins (avoiding GPIO18/19/21), so the
> bell, panic button (GPIO26) and RGB LED (GPIO27/22/23) stay reachable. A 3.5" HAT covers
> the whole header (no pins left for the amp/button/LED) and most drive their
> backlight on **GPIO18 — the exact pin the MAX98357A needs for I²S BCLK** — an
> unresolvable clash; their legacy fbtft/fbcp drivers are also broken on the Pi
> 5's DRM/KMS stack. For a larger screen use the **7" DSI Touch Display** (it
> uses the DSI ribbon, leaving the GPIO header fully free).

---

## 14. Hardware BOM

| # | Component | Exact model / value | Qty |
|---|-----------|--------------------|-----|
| 1 | **Display** | 2.8" TFT SPI, 240×320, **ILI9341** (KMR-TM28028-SPI; XPT2046 touch unused) | 1 |
| 2 | Compute | **Raspberry Pi 5 (8 GB)** | 1 |
| 3 | Bell amp + DAC | **MAX98357A** I²S Class-D, 3.2 W | 1 |
| 4 | Speaker | **4 Ω, 3 W, 40 mm** | 1 |
| 5 | RTC battery | **Official Raspberry Pi RTC Battery — ML2020** (Pi 5 BAT connector) | 1 |
| 6 | Power supply | Official Pi 5 **27 W USB-C** (5.1 V/5 A) | 1 |
| 7 | Cooling | Official Pi 5 **Active Cooler** | 1 |
| 8 | Storage | **NVMe SSD (via HAT)** preferred, or microSD 64 GB A2/U3 | 1 |
| 9 | Panic button | **Momentary push button** (normally-open) for Emergency Override → GPIO26 | 1 |

### Passives & prototyping

| Component | Value / spec | Qty |
|-----------|--------------|-----|
| Resistors | R1 220 Ω, R2 100 Ω, R3 100 Ω (RGB legs) | 3 |
| Capacitors | C1 1000 µF/25 V, C2 + C4 + C5 0.1 µF, C3 470 µF/16 V | 5 |
| RGB LED | 5 mm, common cathode, 4-pin | 1 |
| Breadboard | MB-102, 830 tie-point | 1 |
| Jumper wires | 120-pc Dupont kit | 1 |
| Perfboard | double-sided FR4, mixed pack | 1 |
| Headers / solder / T-Cobbler | 2.54 mm strips · 60/40 wire · 40-pin GPIO breakout | — |

> For exactly which capacitors to buy and where each one solders (with polarity, solder order, and pre-power checks), see section 14a.

---

## 14a. Real PCB soldering & hardware assembly (exact build)

This is the exact board to build. There are no options and no alternatives here: every component, every resistor, every capacitor and every wire is specified, and the GPIO numbers match the firmware (`src/led_indicator`, `src/emergency_override`, `src/smartbell_display`). The status indicator is a **common-cathode RGB LED** driven on three pins. Build exactly this.

### Exact solder-level parts list

| Ref | Component | Exact value | Qty |
|-----|-----------|-------------|-----|
| U1 | MAX98357A I2S amplifier breakout | 3.2 W Class-D | 1 |
| U2 | ILI9341 TFT breakout | 2.8 inch, 240x320, SPI | 1 |
| LED1 | RGB LED, 5 mm, 4-pin (common cathode OR common anode — see note) | R/G/B + common | 1 |
| SW1 | Momentary push button, normally-open | panic button | 1 |
| SPK1 | Speaker | 4 ohm, 3 W | 1 |
| BT1 | RTC battery | official ML2020 (Pi 5 BAT / J5) | 1 |
| R1 | Resistor (RGB red leg) | **220 ohm**, 1/4 W | 1 |
| R2 | Resistor (RGB green leg) | **100 ohm**, 1/4 W | 1 |
| R3 | Resistor (RGB blue leg) | **100 ohm**, 1/4 W | 1 |
| C1 | Electrolytic (amp bulk) | **1000 uF / 25 V** | 1 |
| C2 | Ceramic (amp HF bypass) | **100 nF (0.1 uF)** | 1 |
| C3 | Electrolytic (5 V rail bulk) | **470 uF / 16 V** | 1 |
| C4 | Ceramic (button debounce) | **100 nF (0.1 uF)** | 1 |
| C5 | Ceramic (display bypass) | **100 nF (0.1 uF)** | 1 |

**Exact counts: 3 resistors, 5 capacitors, 1 RGB LED, 1 button.** Nothing else is fitted.

### Master connection table (every Pi header pin used)

| Pi physical pin | Pi signal (BCM) | Connects to | Through |
|-----------------|-----------------|-------------|---------|
| 1 | 3.3V | U2 VCC | direct |
| 17 | 3.3V | U2 LED (backlight) | direct |
| 2 | 5V | board 5V bus | direct |
| 4 | 5V | U1 VIN | direct |
| 6 | GND | GND bus / U1 GND | direct |
| 9 | GND | LED1 common cathode | direct |
| 14 | GND | U2 GND | direct |
| 39 | GND | SW1 terminal 2 | direct |
| 12 | GPIO18 | U1 BCLK | direct |
| 35 | GPIO19 | U1 LRC | direct |
| 40 | GPIO21 | U1 DIN | direct |
| 24 | GPIO8 (CE0) | U2 CS | direct |
| 22 | GPIO25 | U2 RESET | direct |
| 18 | GPIO24 | U2 DC | direct |
| 19 | GPIO10 (MOSI) | U2 MOSI | direct |
| 23 | GPIO11 (SCLK) | U2 SCK | direct |
| 21 | GPIO9 (MISO) | U2 MISO | direct |
| 13 | GPIO27 | LED1 red anode | R1 (220 ohm) |
| 15 | GPIO22 | LED1 green anode | R2 (100 ohm) |
| 16 | GPIO23 | LED1 blue anode | R3 (100 ohm) |
| 37 | GPIO26 | SW1 terminal 1 | direct |
| J5 | BAT | BT1 RTC battery | connector |

### RGB status LED (exact)

Common-cathode RGB LED. The common (longest) leg is the cathode.

- Cathode leg to **GND (pin 9)**.
- Red anode to **R1 220 ohm**, other end of R1 to **GPIO27 (pin 13)**.
- Green anode to **R2 100 ohm**, other end of R2 to **GPIO22 (pin 15)**.
- Blue anode to **R3 100 ohm**, other end of R3 to **GPIO23 (pin 16)**.

**Common-anode variant (if your RGB LED is common anode, like the one in hand):**
identical except the common leg goes to **3.3V (pin 17 spare, or any 3.3V)** instead
of GND, and you set `LED_ACTIVE_HIGH=false` so the firmware inverts the drive. The
three resistors (R1 220, R2 100, R3 100) and the three GPIO pins (27/22/23) are
unchanged. gpiozero RGBLED(active_high=False) handles the inversion, so the colour
meanings below are the same.


Colour meaning, driven by the firmware (`led_indicator`): **green** soft pulse = system idle / OK, **blue** steady blink = a normal bell is ringing, **red** fast blink = emergency / panic. These are the env defaults `LED_RGB=true`, `LED_GPIO_R=27`, `LED_GPIO_G=22`, `LED_GPIO_B=23` (also set in `systemd/smartbell-led.service`).

### Panic button (exact)

- SW1 terminal 1 to **GPIO26 (pin 37)**.
- SW1 terminal 2 to **GND (pin 39)**.
- **C4 (100 nF)** soldered directly between pin 37 and pin 39 at the button (hardware debounce). The firmware also enables the internal pull-up and a 0.2 s software debounce, so no pull-up resistor is fitted.

### MAX98357A amplifier (exact)

- VIN to **5V (pin 4)**.
- GND to **GND (pin 6)**.
- BCLK to **GPIO18 (pin 12)**.
- LRC to **GPIO19 (pin 35)**.
- DIN to **GPIO21 (pin 40)**.
- GAIN: leave unconnected (fixes 9 dB gain).
- SD: leave at the breakout default (gives the mono Left/Right average output).
- Output + to the speaker red lead, output - to the speaker black lead (SPK1, 4 ohm 3 W).
- **C1 (1000 uF)** across VIN and GND, positive leg to VIN, legs as short as possible.
- **C2 (100 nF)** across VIN and GND, right beside C1.

### 5 V rail bulk (exact)

- **C3 (470 uF)** across the board 5V bus and GND at the power-in point, positive leg to 5V.

### ILI9341 display (exact)

- VCC to **3.3V (pin 1)**.
- LED (backlight) to **3.3V (pin 17)**.
- GND to **GND (pin 14)**.
- CS to **GPIO8 / CE0 (pin 24)**.
- RESET to **GPIO25 (pin 22)**.
- DC to **GPIO24 (pin 18)**.
- MOSI to **GPIO10 (pin 19)**.
- SCK to **GPIO11 (pin 23)**.
- MISO to **GPIO9 (pin 21)**.
- **C5 (100 nF)** across VCC (pin 1) and GND at the display header.

### RTC (exact)

- BT1 ML2020 battery plugs into the Pi 5 **BAT connector (J5)**. Nothing is soldered.

### Solder order (do exactly this)

1. Solder the 2.54 mm header strips onto U1 (MAX98357A) and U2 (ILI9341).
2. Solder R1/R2/R3 to the red/green/blue anodes of LED1; leave the cathode lead bare for now.
3. On the perfboard lay three buses: 5V (from pin 2), 3.3V (from pin 1), GND (from pin 6). Tin the buses.
4. Amp: solder U1 VIN to 5V and U1 GND to GND, then fit C1 and C2 across VIN/GND, then BCLK/LRC/DIN, then the speaker.
5. Rail bulk: fit C3 across the 5V bus and GND at the power-in.
6. Display: solder U2 VCC and LED to 3.3V, U2 GND to GND, then CS/RESET/DC/MOSI/SCK/MISO, then C5 across VCC/GND.
7. RGB LED: solder the cathode to GND (pin 9); route R1 to pin 13, R2 to pin 15, R3 to pin 16.
8. Button: solder SW1 across pin 37 and pin 39, then fit C4 across the same two pins.
9. Plug the ML2020 battery into J5.

### Pre-power checks (do not skip)

1. With the multimeter on continuity, confirm there is **no short between 5V and GND** and **no short between 3.3V and GND**.
2. Confirm C1 and C3 polarity (positive legs to the rail, stripe to GND).
3. Power the Pi from the official 27 W USB-C supply. Measure **5.0 V** at U1 VIN and **3.3 V** at U2 VCC.
4. At idle the RGB LED shows a slow **green** pulse. Ring a test bell: it turns **blue**. Trigger the panic button: it turns **red**.

### Single power rule

The amplifier is powered from the Pi 5V pin (pin 4); C1 and C3 absorb the current spikes of a loud ring. Do not power the amp from 3.3V, and do not share the speaker return with the I2S signal ground run.

---
## 15. Software BOM

| Component | Package / artifact | Where |
|-----------|--------------------|-------|
| Backend | FastAPI, Uvicorn, SQLAlchemy 2.0, APScheduler, httpx, Jinja2, PyJWT, paho-mqtt (optional) | bundled in `backend/` |
| Database | SQLite (dev) / PostgreSQL (prod) | Pi |
| Cloud LLM | Hosted OpenAI-compatible provider + API key (freemodel.dev `gpt-5.5` default; Groq/Gemini/HF) | freemodel.dev / groq.com / … |
| Local LLM | **llama.cpp** (`llama-server`) + **Qwen2.5-3B GGUF** (Q4_K_M) | Pi |
| LLM router | FastAPI + httpx (connectivity-aware proxy) | this repo |
| Display client | `requests`, `websocket-client`, `Pillow`, `adafruit-blinka`, `adafruit-circuitpython-rgb-display`, `lgpio` | this repo (`requirements*.txt`) |
| Bell audio | `alsa-utils` (`aplay`), `sox` (fallback tones), I²S overlay | Pi OS |
| Fonts | DejaVu Sans (bundled) | `assets/fonts/` |
| OS | Raspberry Pi OS Lite 64-bit (Bookworm) | Pi |

---

## 16. Operating system & runtime

- **OS:** Raspberry Pi OS **Lite 64-bit** (Bookworm). 64-bit is mandatory for
  LLM performance and to use all 8 GB; *Lite* (no desktop) frees RAM because the
  display is Pattern B (no browser).
- **Enable interfaces:** `dtparam=spi=on` (display) and `dtoverlay=hifiberry-dac`
  with `dtparam=audio=off` (I²S bell) in `/boot/firmware/config.txt`.
- **RTC:** plug the ML2020 into the BAT connector; enable trickle charging per
  the Raspberry Pi RTC docs.
- **Cooling + storage:** Active Cooler (sustained inference throttles otherwise);
  NVMe SSD strongly preferred for fast model loading.

### Memory budget (8 GB)

| Component | Approx RAM |
|-----------|-----------|
| OS (Lite) + FastAPI + SQLite | ~1.0–1.5 GB |
| Local 3B (Q4_K_M) + KV @ 8k | ~3 GB |
| Display client + bell player + router | ~0.3 GB |
| **Headroom** | comfortable |

> Online mode uses the hosted provider (freemodel.dev), so the local 3B is only
> resident as the offline fallback — the Pi is never memory-starved.

---

## 17. Installation & deployment

Moving from a dev laptop to the Pi is **one command**. The edge components
auto-detect hardware (display → real panel, bell → I²S/ALSA, button/LED → GPIO),
so the same repo "just rings" once wired per §13.

```bash
# On the Raspberry Pi 5 (Raspberry Pi OS Lite 64-bit, Bookworm):
git clone https://github.com/KINGSAMDEKL/smartbellv2.git smartbell-pi
cd smartbell-pi
bash scripts/install.sh
```

`scripts/install.sh` is idempotent and does everything:

1. enables **SPI** (`dtparam=spi=on`) and the **I²S bell** overlay
   (`dtoverlay=hifiberry-dac`, and flips on-board audio off to free GPIO18) in
   `/boot/firmware/config.txt`;
2. installs system packages (`alsa-utils`, `mpg123`, `sox`, Pillow + `lgpio`
   build deps);
3. creates `.venv` and installs all Python deps;
4. seeds `.env`, `backend/.env`, and `scripts/router.env` if missing;
5. installs, **enables, and starts** the six systemd units, auto-substituting **this
   checkout's path and your user** so they start on boot.

After it finishes **everything is already running** and the database is
pre-seeded. The DB **auto-seeds on first boot** too (to wipe and rebuild from
scratch: `cd backend && ../.venv/bin/python -m app.seed --reset`). Only **one**
secret is left to set — the LLM key (never shipped in git):
```bash
nano scripts/router.env # set GROQ_API_KEY=<your freemodel.dev key>
# router.env is plain KEY=value, NO export prefix (systemd EnvironmentFile
# format). Optional: add PROVIDER2_ID / PROVIDER2_BASE_URL / PROVIDER2_API_KEY /
# PROVIDER2_MODEL lines for a second switchable provider (admin -> Connections).
sudo systemctl restart smartbell-llm-router
nano .env # only if THIS screen shows a class other than Form 1A
sudo reboot # ONLY if the installer changed the SPI/I2S boot config
```
Verify it is live:
```bash
curl -s localhost:4000/v1/providers
curl -s localhost:8000/healthz
systemctl is-active smartbell-llm-router smartbell-backend smartbell-bell smartbell-display smartbell-emergency smartbell-led
```
Then open `http://<pi-ip>:8000` (seeded accounts password `smartbell123`).
**Offline model — provisioned by default.** `deploy-pi.sh` (and `deploy.sh` on a
dev box) runs one script that builds `llama.cpp`, downloads the Qwen2.5-3B GGUF,
points the unit at the build, and enables it. On the Pi this runs *after* the
services are up, so the appliance is usable (cloud-only) during the 10–20 min
build. To skip it, or to provision it later on its own:
```bash
SKIP_LOCAL_LLM=1 bash deploy-pi.sh      # stay cloud-only
bash scripts/install_offline_model.sh   # provision later / re-provision
```
The router fails over to this local model automatically when the cloud is
unreachable (see §6.5); with `SKIP_LOCAL_LLM=1` that failover returns a 502
instead.


```bash
# Bell sanity check (after reboot): drop WAV/MP3s in assets/sounds/<event>/ and
aplay assets/sounds/period/period.mp3   # or test via the chat: "ring the bell"
```

### Services (systemd) on the Pi

```mermaid
flowchart LR
    BOOT([Pi boot]) --> S1["smartbell-backend.service"]
    BOOT --> S2["llama-server (local 3B)"]
    BOOT --> S3["smartbell-llm-router.service"]
    BOOT --> S4["smartbell-display.service"]
    BOOT --> S5["smartbell-bell.service"]
    BOOT --> S6["smartbell-emergency.service"]
    BOOT --> S7["smartbell-led.service"]
    S1 --> READY([appliance ready])
    S2 --> READY
    S3 --> READY
    S4 --> READY
    S5 --> READY
    S6 --> READY
    S7 --> READY
```

All seven units set `Restart=always`. `scripts/install.sh` installs and enables
the six core units (router, backend, bell, display, emergency, led), rewriting
their path/user to match your checkout; the optional `smartbell-llama-local`
unit is installed but left disabled until you provide a local model.

### Troubleshooting & known fixes (now baked into the installer)
These were hit during the first Pi bring-up and are handled automatically now;
listed so a future install knows what to expect:
- **`swig` / `lgpio` build error** (`command swig failed`): the installer apt-installs `swig` + `build-essential`. Manual fix: `sudo apt-get install -y swig build-essential`.
- **`psycopg2-binary` fails on Python 3.13** (`_PyInterpreterState_Get`): the pin is now `>=2.9.10` (cp313 wheel). SQLite does not need it at all.
- **`database is locked`**: SQLite now runs WAL + a 5s busy_timeout on every connection. Also never run a second backend (a manual `uvicorn`) while the systemd service is up — two writers on one SQLite file is what triggers it.
- **router.env ignored / 401 from the model**: the file is a systemd `EnvironmentFile`, so every line must be plain `KEY=value` with **no `export`** prefix. A stale/empty `GROQ_API_KEY` shows as `All LLM backends unreachable`.
- **Slow first boot**: the installer pre-seeds the DB so the first request is instant; do not `systemctl restart` the backend mid-seed.
- **Single active session**: logging into the same account again kicks the older device immediately; different accounts stay concurrent (server-enforced via a rotating session token).
- **Display shows a white screen** (backlight on, nothing drawn): on the Pi 5 the kernel SPI driver reserves CE0/GPIO8, so the ILI9341 driver cannot claim it (`GPIO busy`) and silently falls back to the PNG simulator. The installer now adds `dtoverlay=spi0-1cs,cs0_pin=6` (frees GPIO8 for the panel CS, keeps `/dev/spidev0.0`). Manual fix: add that line to `/boot/firmware/config.txt` and reboot.
- **RGB LED cycles colours on its own or shows wrong colours**: the shipped LED is common-anode, driven active-low (`LED_ACTIVE_HIGH=false`, now the unit default). Verify wiring with `python -m led_indicator --test` (solid red, green, blue, white, off) or `--active-low --test`; use `--color R G B` to hold one colour.
- **RGB LED (or any) service stays dark, `journalctl` shows `status=217/USER`**: the installed unit still has the template placeholders `User=pi` and `/home/pi/smartbell-pi` instead of your real user/checkout — this happens when a `systemd/*.service` file is copied over by hand. Fix by re-running `bash scripts/install.sh`, which rewrites the user + paths for every unit; never `cp` the unit files raw.
- **Telegram message shows Failed / not delivered**: the recipient must (a) open the bot and run `/link username password` so their account is linked, and (b) have pressed Start / messaged the bot at least once (Telegram forbids bots from messaging users who never started them). `auto` delivery now falls back to SMS then in-app when Telegram fails, and the result reports the real Telegram reason (e.g. bot blocked / chat not found).
- **HDMI kiosk (optional, headless Pi)**: `bash scripts/install_kiosk.sh "Form 1A"` installs cage + chromium and a `smartbell-kiosk` service (disabled by default) that shows the live class display full-screen on HDMI. Turn on: `sudo systemctl enable --now smartbell-kiosk`. Exit to console: `sudo systemctl stop smartbell-kiosk`. Stop on boot: `sudo systemctl disable smartbell-kiosk`. SSH always stays available regardless.

**Which database — SQLite or PostgreSQL?** Stick with **SQLite** (the default) for
a single-Pi school: zero admin, one file to back up, fast enough, and WAL handles
the concurrency. Choose PostgreSQL only if several machines must share one live
database — set `DATABASE_URL=postgresql+psycopg2://...` in `backend/.env` (the
driver is already installed).


---

## 18. Configuration reference

### Backend (`backend/.env`)
```ini
# Historically named OLLAMA_BASE_URL; it is just an OpenAI-compatible base URL.
# Point it at the LLM router (NO trailing /v1 — the backend appends it).
OLLAMA_BASE_URL=http://localhost:4000        # → the LLM router
LLM_MODEL=auto                               # router maps to the cloud provider or local;
                                             # set an explicit model (e.g. gpt-5.4) to pin it
LLM_TEMPERATURE=0.3
LLM_REQUEST_TIMEOUT=120                       # cloud-only dev; use 900 on the Pi to absorb
                                             # the local model's cold start
TIMEZONE=Africa/Dar_es_Salaam
```

### LLM router (`.env` / `scripts/router.env`)
The `GROQ_*` names are historical — they hold ANY OpenAI-compatible provider. Read by systemd as an EnvironmentFile, so use plain KEY=value lines with NO export prefix.
```ini
# Active provider (current deployment): freemodel.dev, GPT-5 class
GROQ_BASE_URL=https://api.freemodel.dev/v1     # ends in /v1
GROQ_API_KEY=...
GROQ_MODEL=gpt-5.5                              # served when LLM_MODEL=auto
# Alternatives (same vars):
#   Groq:   GROQ_BASE_URL=https://api.groq.com/openai/v1            GROQ_MODEL=llama-3.3-70b-versatile
#   Gemini: GROQ_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai  GROQ_MODEL=gemini-2.5-flash
LOCAL_BASE_URL=http://localhost:8080/v1        # llama.cpp llama-server (ends in /v1)
LOCAL_MODEL=qwen2.5-3b                          # matches llama-server --alias
PROBE_INTERVAL=10
FAIL_THRESHOLD=2
OK_THRESHOLD=2
# Second switchable provider (admin -> Connections dropdown). Same plain
# KEY=value format, NO export. Add PROVIDER3_* etc. for more providers.
PROVIDER2_ID=bluesminds
PROVIDER2_LABEL=BluesMinds
PROVIDER2_BASE_URL=https://api.bluesminds.com/v1
PROVIDER2_API_KEY=...
PROVIDER2_MODEL=gpt-5.5
```

### Display client (`.env`) — see `.env.example`
```ini
SBD_CLASS=Form 1A
SBD_BASE_URL=http://localhost:8000
SBD_BACKEND=auto         # auto-detect: real ILI9341 panel on the Pi, PNG frames off-Pi
SBD_ROTATION=90
SBD_GPIO_DC=24
SBD_GPIO_RST=25
```

### Telegram bot (staff messaging + emergency)
SmartBell can use a Telegram bot as its messaging channel with an agentic
approve/reject loop. Set the token in backend/.env (never commit it):
```ini
TELEGRAM_ENABLED=true
TELEGRAM_BOT_TOKEN=123456:AA...
TELEGRAM_ADMIN_CHAT_IDS=111,222
TELEGRAM_REQUIRE_APPROVAL=true
```
How it works:
- Linking: a staff member sends /link username password once; their chat is stored and alerts route to Telegram. /whoami returns a chat id (for TELEGRAM_ADMIN_CHAT_IDS); /start shows help.
- Messaging (#3): staff messages prefer Telegram when the recipient linked. A broadcast to ALL staff goes to admins as an Approve/Reject card first; on approve the agent sends it anonymously. Targeted messages send immediately.
- Interactive assistant (this iteration): a linked staff member can CHAT with the school AI assistant directly in Telegram - any non-command message routes to the agent (conversation tg:<chat_id>) with a live typing indicator, full RBAC and two-phase confirm. Commands: /start /whoami /link /help.
- Proxy (networks that block Telegram but allow generic proxies): set TELEGRAM_PROXY (http/https/socks5; socks5 needs socksio) in Admin > Messaging > Telegram Proxy. Add (test-first), per-proxy Delete, and Remove-non-working manage the saved list; the bot auto-rotates to a working proxy on failure. MTProto (tg://) proxies do NOT work for the Bot API.
- Cloudflare Worker relay (networks that SNI-DPI api.telegram.org — some Tanzanian ISPs, Iran, corporate firewalls): deploy scripts/tg_worker.js in your own Cloudflare Worker (free tier), paste the workers.dev URL into Admin > Messaging > Telegram Proxy > API base override, and SmartBell calls the relay instead of api.telegram.org. When TELEGRAM_API_BASE is set the proxy pool is bypassed automatically. Full deploy runbook + troubleshooting: **[docs/TELEGRAM.md](docs/TELEGRAM.md)**.
- Diagnose from the Pi: scripts/tg_diagnose.py runs a four-step test (direct HTTPS, TCP reach, SOCKS5 tunnel, HTTP CONNECT tunnel) and prints the next action. scripts/tg_reset_proxies.py clears stored proxy overrides so config.py defaults apply again.
- Emergency (#7): a panic press instantly broadcasts to every linked staff member and to admins (with an All clear button), after the existing bell/display alarm. No approval - it is an alarm.
- Transport: long-polling on a background thread started at boot; works on a LAN behind NAT, no webhook. Off when TELEGRAM_BOT_TOKEN is empty.
### Admin panel — runtime configuration (providers, messaging)
The Admin Panel manages the system live; changes hit the backend, router and DB,
not just the page.

LLM Providers (Admin -> LLM Providers): add an OpenAI-compatible provider (id,
base URL, API key, model). The router validates the key by calling the provider
models endpoint before saving; only a working key is stored. Keys live on the
router (providers.json, gitignored) and are shown masked (last 4) - the raw key
is never returned. Update a key or delete a provider from the same panel. The
active provider/model is still chosen in Connections.

Messaging (Admin -> Messaging): SMS gateway, Telegram bot and proactivity
settings, persisted in the app_settings DB table and applied live. Secret fields
(Telegram bot token, SMS API key) are masked; leave a secret field blank to keep
the stored value. Changing Telegram settings restarts the bot poll loop.

Security: no endpoint returns a raw secret - MQTT password, Telegram token and
SMS key are masked in API responses. All admin endpoints require an admin role.




---

## 19. Testing & verification

| Layer | How |
|-------|-----|
| Backend | `pytest` + Hypothesis (tool routing, RBAC, cascade, two-phase confirm) |
| Frontend | Vitest + fast-check + jsdom (kiosk helpers) |
| Edge modules (`src/`) | `pytest tests/` — simulator suite for router, bell player, display renderer, emergency state machine, LED |
| Agent (live) | `probe_agent.py` fires real tool-calls at the model → `probe_results.json` |
| Display client | `python run.py --backend simulate --once` renders a PNG with no hardware |
| Router | mocked provider/llama.cpp; verify state flips with hysteresis and per-request fallback |
| Bell | `aplay` each WAV; confirm cascade reschedules same-day rings |

---

## 20. Repository layout & implementation status

```
sh/
├── README.md                         # this engineering plan
├── pyproject.toml                    # packaging + console script
├── requirements.txt                  # display client core deps (any machine)
├── requirements-pi.txt               # display client hardware deps (Pi only)
├── requirements-router.txt           # LLM router deps (fastapi/uvicorn/httpx)
├── .env.example                      # display client config
├── run.py                            # display client entry point
├── assets/
│   ├── fonts/                        # bundled DejaVu fonts
│   └── sounds/                       # bell sounds, one folder PER EVENT + sounds.json
│       ├── period/ break/ lunch/ assembly/ emergency/   # drop .wav/.mp3 here
│       └── sounds.json               # pattern → folder map
├── scripts/install.sh                # one-shot Pi installer
├── systemd/                          # backend, router, llama, bell, display, emergency, led units
├── backend/                          # BUNDLED SmartBell backend (FastAPI + agent + DB)
│   └── app/services/smartbell_agent_upgrade/   # optional granular tool upgrade (OFF by default)
└── src/
    ├── smartbell_display/            # SPI display client       [IMPLEMENTED]
    ├── llm_router/                   # online/offline LLM router [IMPLEMENTED]
    ├── bell_player/                  # I2S bell playback         [IMPLEMENTED]
    ├── emergency_override/           # GPIO panic button → alarm [IMPLEMENTED]
    └── led_indicator/                # status LED driver         [IMPLEMENTED]
```

| Module | Status |
|--------|--------|
| SPI display client (`smartbell_display`) | ✅ Implemented & tested (simulator pytest suite) |
| **LLM router (`llm_router`)** | ✅ **Implemented & tested** (connectivity monitor + routing + fallback) |
| **Bell player (`bell_player`) + sound folders** | ✅ **Implemented & tested** (simulate + pattern→file mapping) |
| **Emergency Override (`emergency_override`)** | ✅ **Implemented & tested** (panic-button state machine + local-audio fallback) |
| **Status LED (`led_indicator`)** | ✅ **Implemented & tested** (RGB: green idle / blue ringing / red emergency) |
| **Base tools (23)** | ✅ **Implemented & tested** — 13 query · 9 write · 1 control (incl. `find_conflicts`, `find_substitute`, `revert_change`, `request_slot`, `report_absence`) |
| Optional tool upgrade (`smartbell_agent_upgrade`) | ✅ Available, **OFF by default** (`ENABLE_AGENT_UPGRADE=false`) — granular aliases for a small offline model |
| SmartBell backend + agent | ✅ **Bundled** in `backend/` (from KINGSAMDEKL/smartbell) with the upgrade + `/api/display/emergency` wired |

---

## 21. Security & data integrity

- **RBAC in code** — every write checks the user's role/assignment before
  preview; security never depends on the model.
- **Two-phase confirm** — writes preview first; only an explicit confirm commits.
- **Audit trail** — every committed change writes a `schedule_overrides` row
  (who/what/when/why).
- **Password-gated admin actions** — destructive operations require re-auth.
- **Sessions** — JWT cookie, 10-minute idle timeout, heartbeat during chat.
- **Deterministic source of truth** — schedule data always comes from the
  database via code; the model can never fabricate a timetable.

---

## 22. Run the full stack on your machine (pre-Pi testing)

> 📘 **Testing on macOS with Groq?** See **[docs/TESTING.md](docs/TESTING.md)** for
> the exact, verified step-by-step (pinned deps, router → Groq, seeding, the
> accuracy probe). The summary below is the same flow in brief.

Everything runs on a normal computer (no Pi, no display, no speaker) so you can
test end-to-end before deploying. Use four terminals:

```bash
# 0. Python 3.11+ recommended (the backend uses 3.10+ type syntax)

# 1. Backend (FastAPI + agent + bell scheduler + WebSocket push)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # set OLLAMA_BASE_URL=http://localhost:4000 (no /v1)
python -m app.seed --reset      # seed demo school data
uvicorn app.main:app --reload --port 8000
#   → the lean 20-tool base catalogue is active (the granular upgrade is off by default)

# 2. LLM router (online cloud provider ↔ offline local; keyless to the backend)
pip install -r requirements-router.txt
GROQ_BASE_URL=https://api.freemodel.dev/v1 GROQ_API_KEY=<your-key> GROQ_MODEL=gpt-5.5 \
  PYTHONPATH=src python -m llm_router
#   → check it:  curl http://localhost:4000/health
#   (router.env in this repo already has these set; scripts/run_router.sh sources it)

# 3. Bell player (SIMULATE mode — logs the sound it would play)
pip install -r requirements.txt          # websocket-client
BELL_MODE=simulate PYTHONPATH=src python -m bell_player
#   test a pattern:  PYTHONPATH=src python -m bell_player --simulate --play DOUBLE

# 4. Display client (SIMULATE mode — writes frames/frame.png)
python run.py --backend simulate --url http://localhost:8000 --class "Form 1A"

# 5. Emergency Override (SIMULATE — press Enter to toggle the alarm)
EMG_MODE=simulate PYTHONPATH=src python -m emergency_override --simulate
#   one-shot test:  PYTHONPATH=src python -m emergency_override --simulate --trigger

# 6. Status LED (SIMULATE — logs heartbeat/ringing/emergency)
LED_MODE=simulate PYTHONPATH=src python -m led_indicator --simulate
#   demo the states:  PYTHONPATH=src python -m led_indicator --simulate --demo
```

Then open `http://localhost:8000` to chat, watch the bell-player terminal log a
ring on schedule changes, and open `frames/frame.png` to see the class display.
No internet? Stop providing a Groq key (or pull the network) and the router
flips to the local model automatically — verify the mode at `/health`.

For the **Pi**, the same components run as the `systemd/` units; see §16–17.

---

## 23. Frontend & UX redesign (this iteration)

The web UI was rebuilt around a single shared **modern design system** while
keeping every existing JS behaviour (WebSocket chat, two-phase confirm, settings
persistence, admin CRUD, kiosk bell audio) intact.

### Design system (`backend/app/static/theme.css` + `theme.js`)
- **Palette:** deep navy/purple base with cyan + pink accents, exposed as CSS
  variables. The existing `data-theme` system (dark / light / oled) is preserved,
  so no page broke — only the variable values and a few utilities were added.
- **Glassmorphism:** `.glass` / `.glass-card` utilities (`backdrop-filter: blur`,
  semi-transparent surfaces, soft borders) used across sidebars, top bars, cards,
  modals and toasts.
- **Animated background:** a fixed `.ambient` layer (gradient mesh that slowly
  drifts) plus three floating, blurred `.orb`s. It sits behind everything
  (`z-index:-1`), never intercepts clicks, and is disabled under
  `prefers-reduced-motion`.
- **Motion:** GSAP (CDN) drives staggered entrance reveals and a spring "pop" on
  new chat messages, via a small helper `window.SmartBellMotion`
  (`reveal`, `pop`, `wireRipples`) that degrades gracefully when GSAP is absent.
- **Typography & icons:** Inter font; Font Awesome 6 on app pages (the public
  class display keeps emoji glyphs, which render reliably on a TV/kiosk).
- **Custom scrollbar**, gradient buttons with hover/active micro-interactions,
  and a ripple effect.

### Pages redesigned
`login`, `chat` (the centerpiece), `settings`, `admin`, `bell_monitor`, and the
public `display` kiosk — all now share the ambient background and glass styling.

### Targeted UX fixes
- **Login opens a NEW chat** (not the last visited one): `login.html` sets a
  `sb_fresh_login` flag in `sessionStorage`; `chat.html` skips "restore last
  conversation" on a fresh sign-in but still restores it on a plain refresh.
- **Welcome screen auto-clears** the moment the first message is appended.
- **One sidebar toggle at a time:** on desktop the top-bar hamburger is hidden
  while the sidebar is open (the in-sidebar collapse arrow is used), matching the
  Settings/Admin behaviour.
- **Chat tables fit & scroll:** every Markdown table the model renders is wrapped
  in a `.table-scroll` container (done in `renderMarkdown`), so wide timetables
  fit the chat column on any screen and scroll horizontally with sticky headers.
- **Responsive** for both 16:9 displays and phones via the existing breakpoints
  plus the width-constrained table/trace components.

### Admin panel additions
- **Class Displays** section: lists every class with a live 16:9 **Preview**
  (embedded iframe) and an open-fullscreen link to `/display/<class>`.
- **Real system resources:** `/api/admin/health` now detects the host
  (Raspberry Pi via `/proc/device-tree/model`, otherwise development) and reports
  CPU cores/GHz; the dashboard shows a device badge, live colour-coded
  CPU/Memory/Disk bars, and a modernised Chart.js graph (purple/cyan gradients,
  smooth lines, styled tooltip/legend).

---

## 24. Agent & chat behaviour fixes (this iteration)

### Bulk / multi-class changes now apply to ALL targets
**Symptom:** "cancel all my periods tomorrow" previewed 6 periods across several
classes, but confirming applied only one (the last).
**Root cause:** the model emitted the request as N separate `modify_period`
previews → N independent `PendingAction`s, but a bare "yes" committed only the
most recent one (`pending_actions.latest`).
**Fix (two layers):**
1. A bare confirm (no `pending_id`) now commits **every** still-pending preview
   for the conversation. `pending_actions.all_pending()` lists them and
   `_h_confirm_action` consumes/commits each via `_commit_pending`, merging the
   outcomes with `_aggregate_commit_results`.
2. The system prompt now steers the model to use the **single batch form** of
   `modify_period` (set `class_name` to `me`/`all`/a class and omit `period`),
   which previews and applies the whole set as one atomic action.
A regression test (`tests/test_deterministic_confirm.py::
test_confirm_action_commits_all_pending`) locks in the behaviour.

### Conversation memory
The agent now passes the last **14** messages (was 6) with a higher
per-message character budget (4000, was 1800) so it can resolve back-references
("do it for the others too", "the same day") across several turns.

### Clearer answers + contextual follow-ups
The active prompt (`smartbell_agent_upgrade/extended_context.py`) was loosened:
the assistant explains results in a few helpful sentences (not a clipped
one-liner) and ends with 1–3 **relevant, role-aware follow-up suggestions**
drawn from the current conversation (never generic, never actions the user lacks
permission for).

### Admin-only reasoning / tool trace
Assistant replies now carry a collapsible **"Reasoning · N tools used"** panel
for admins only: it reveals the thinking steps and each tool call (with
arguments and results), live during streaming and rebuilt from the persisted
`tool_calls` on reload. Teachers keep the lightweight live "thinking" indicator
with no reveal.

### Immediate propagation to displays & bell queue
- A committed **per-period** change pushes the affected class display (TFT + the
  browser kiosk both subscribe to `/ws/display/<class>`) with the proper status
  and reason, and now also calls `bell_scheduler.reschedule_today()` for
  current-week/today changes so cancelled periods stop their reminders and
  retimed ones shift immediately.
- **Wide events** (break/lunch duration change, cancel-assembly, whole-day
  cancel, holiday) recalculate the live `ActiveBellQueue` (with cascade),
  reschedule today's rings, push all displays, and broadcast a notification.

### Chat reliability: deleting all/active conversations
**Symptom:** after deleting the active (or all) chats, typing said "Conversation
not found".
**Cause:** the WebSocket stayed bound to the deleted conversation, so the next
message was sent to a conversation the backend no longer had.
**Fix:** the socket tracks which conversation it is connected to (`wsConvId`);
`sendMessage` reconnects whenever that differs from the active chat (so a
freshly-created conversation gets its own socket), and deleting the active chat
closes the stale socket.

### Remote testing
The stack is exposed for remote testing with **ngrok** (`ngrok http 8000`).
WebSockets traverse the `https`/`wss` tunnel automatically, so chat streaming,
class displays and the bell monitor all work remotely. The public URL changes
each restart on the free tier — read it with
`curl -s http://127.0.0.1:4040/api/tunnels`.

---

## 25. Assumptions, challenges & how they were resolved

| Area | Assumption / Challenge | Resolution |
|---|---|---|
| **Hardware** | Single Raspberry Pi 5 drives everything; **no ESP32, no MQTT**. The bell is the Pi's own MAX98357A I²S speaker. | The bell is played by the Pi (and mirrored on the kiosk page) over the WebSocket — no message broker. All MQTT/ESP32 wording was purged from the UI/docs for consistency. |
| **LLM** | A 3B model that fits on the Pi is too weak for reliable tool-calling; a 70B+ model can't run on 8 GB. | Hybrid: a **connectivity-aware router** uses a strong hosted model (freemodel.dev `gpt-5.5`) when online and falls back to a local llama.cpp 3B when offline. The backend is keyless and just points at the router. |
| **Model id** | The backend ships `LLM_MODEL=auto`. | `auto` is a **sentinel**: the router resolves it to the configured online model (or the local model offline). This lets an admin switch models without restarting the router. |
| **Free LLM tier** | freemodel.dev intermittently returns `503` on `chat/completions` under load (while `/models` stays `200`). | The router retries transient `429/5xx` with backoff, then falls back to local. A 503 burst was the cause of a one-off "Could not reach the language model"; it cleared on retry. |
| **Batch writes** | The model may fan a bulk request into many single previews. | Confirm-all-pending + prompt steering toward the single batch call (see §24). |
| **Two-phase safety** | Every change must preview first and commit only on explicit confirmation. | `PendingAction` store with TTL + one-shot consume; a deterministic "yes" path commits without a second model round-trip. |
| **RBAC** | Authority must never be decided by the model. | Enforced in code (`validation_service` + per-tool rank gates); the model only proposes. |
| **Prompt cache** | Putting the volatile clock in the system prompt would break llama.cpp's prefix cache (~145 s reprocess). | The live date/time is prepended to the **user** turn (after the cached system+tools prefix); startup pre-warms the cache. |
| **Tooling tokens** | Shipping all tool schemas every call can exceed a provider's tokens-per-minute budget. | Lazy `load_tools` selector by default; `AGENT_LAZY_TOOLS=false` sends the full lean catalogue in one request on request-limited endpoints. |
| **Dev parity** | Contributors have no Pi/SPI/I²S hardware. | Every edge module (`bell_player`, `smartbell_display`, `emergency_override`, `led_indicator`) has a `simulate` mode; the browser kiosk pages mirror the Pi display and bell. |
| **Secrets** | Provider keys must never be committed. | `scripts/router.env` and `backend/.env` are gitignored; keys are only set there. |

---

## 26. Simulating end-to-end on a laptop (no hardware) + chatting

You can run and **chat with** the whole system on a normal computer — no Pi, no
SPI display, no speaker, no GPIO. The edge modules run in `simulate` mode and the
browser pages mirror the Pi's display and bell.

### A. One-time setup

```bash
git clone https://github.com/KINGSAMDEKL/smartbellv2.git
cd smartbellv2

# Python 3.11 recommended
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
pip install -r requirements-router.txt        # router deps

# LLM provider key for the router (gitignored file)
#   scripts/router.env already defines GROQ_* — just set your key:
#   export GROQ_API_KEY="<your freemodel.dev key>"

# Backend env + demo data
cp backend/.env.example backend/.env           # OLLAMA_BASE_URL=http://localhost:4000 (no /v1), LLM_MODEL=auto
cd backend && DATABASE_URL="sqlite:///./smartbell.db" ../.venv/bin/python -m app.seed --reset && cd ..
```

### B. Start the two core services (two terminals)

```bash
# Terminal 1 — LLM router (online cloud ↔ offline local; keyless to the backend)
bash scripts/run_router.sh
curl -s http://localhost:4000/health           # → {"target":"online", ...}

# Terminal 2 — Backend (FastAPI + agent + bell scheduler + WebSocket push)
bash scripts/run_backend.sh                     # serves http://localhost:8000
```

### C. Chat with the assistant
1. Open `http://localhost:8000` and sign in with a seeded account
   (`admin`, `headmaster`, `academic`, `mussa` — password `smartbell123`).
2. Try: *"what's my timetable today?"*, *"cancel all my periods tomorrow,
   attending a seminar"* → **yes**, *"who can cover Form 2C period 3?"*,
   *"shorten lunch to 40 minutes"* (admin), *"declare Friday a holiday"* (Head+).
3. Admins see a **Reasoning · N tools** panel under each reply; everyone sees the
   live "thinking" indicator while it works.

### D. Watch the bell + displays react (optional simulators)

```bash
# Bell (logs the WAV/pattern it would play on the Pi speaker)
BELL_MODE=simulate PYTHONPATH=src python -m bell_player
PYTHONPATH=src python -m bell_player --simulate --play DOUBLE   # one-shot test

# Class display (writes frames/frame.png you can open)
python run.py --backend simulate --url http://localhost:8000 --class "Form 1A"

# Or just open the browser mirrors:
#   Class kiosk :  http://localhost:8000/display/Form%201A
#   Bell monitor:  http://localhost:8000/bell-monitor   (admin)
```

When you apply a change in chat, the relevant class display and the bell monitor
update live, and the bell simulator logs the ring.

### E. Test offline fallback
Stop providing a key (or pull the network); the router flips to the local model
automatically — confirm at `curl http://localhost:4000/health`.

### F. Remote testing over the internet (ngrok)

```bash
ngrok http 8000
curl -s http://127.0.0.1:4040/api/tunnels        # prints the public https URL
```

Open the printed `https://…ngrok-free.app` URL (click "Visit Site" past the
free-tier interstitial once). WebSockets work over the tunnel, so chat, displays
and the bell monitor all function remotely.

### Run the tests

```bash
# Backend / agent suite (from backend/)
cd backend && DATABASE_URL="sqlite:///./smartbell.db" ../.venv/bin/python -m pytest tests/ -q

# Edge simulator suite (from repo root)
.venv/bin/python -m pytest tests/ -q
```

---

## 27. Deploying to the Raspberry Pi 5 — exact steps

Target: **Raspberry Pi 5**, Raspberry Pi OS **Bookworm 64-bit (Lite)**, with the
2.8" ILI9341 SPI display, MAX98357A I²S amplifier + speaker, a GPIO26 panic
button and a GPIO27/22/23 RGB status LED (wiring in §13). One Pi runs everything — there is
no ESP32 and no MQTT.

### Step 1 — Flash & first boot
Flash Raspberry Pi OS Lite (64-bit) with Raspberry Pi Imager; in the imager's
advanced options set the hostname, enable SSH, and configure Wi-Fi. Boot and SSH
in:

```bash
ssh <user>@<pi-host>.local
sudo apt-get update && sudo apt-get -y full-upgrade
```

### Step 2 — Clone the repo

```bash
git clone https://github.com/KINGSAMDEKL/smartbellv2.git ~/smartbell
cd ~/smartbell
```

### Step 3 — Run the one-shot installer
`scripts/install.sh` is **idempotent** and does all of: set the OS timezone to Africa/Dar_es_Salaam (+ NTP); enable SPI + the I²S
(`hifiberry-dac`) overlay and free GPIO18 by disabling on-board audio; install
system packages (`alsa-utils`, `mpg123`, `sox`, Pillow/lgpio build deps); create
`.venv` and install backend + router + Pi deps; seed the three `.env` files if
missing; and install + enable the systemd units (auto-substituting this repo path
and the current user).

```bash
bash scripts/install.sh
```

### Step 4 — Set the two secrets + per-screen class
The installer creates the env files but you must fill the secrets (they are
gitignored — never committed):

```bash
nano scripts/router.env     # set GROQ_API_KEY=<your freemodel.dev key>  (GROQ_MODEL=gpt-5.5)
nano backend/.env           # set SECRET_KEY=<32+ random chars>;  OLLAMA_BASE_URL=http://localhost:4000 ; LLM_MODEL=auto
nano .env                   # set SBD_CLASS="Form 1A"  (the class THIS screen shows)
```

### Step 5 — Database (auto-seeds on first boot)

The backend **auto-seeds** the demo school (classes, staff, bell slots, timetable)
the first time it starts on an empty DB — no manual step. To rebuild from scratch:

```bash
cd backend && ../.venv/bin/python -m app.seed --reset && cd ..
```

### Step 6 — Reboot (loads the SPI + I²S overlays)

```bash
sudo reboot
```

### Step 7 — Verify the services
The units start on boot. Check them:

```bash
systemctl status smartbell-llm-router smartbell-backend smartbell-bell \
                 smartbell-display smartbell-emergency smartbell-led
curl -s http://localhost:4000/health      # router: {"target":"online",...}
curl -s http://localhost:8000/healthz      # backend: {"status":"ok",...}
journalctl -u smartbell-backend -f         # live logs
```

The six core units are:

| Unit | Component |
|---|---|
| `smartbell-llm-router.service` | connectivity-aware LLM router (:4000) |
| `smartbell-backend.service` | FastAPI backend + agent + bell scheduler (:8000) |
| `smartbell-bell.service` | I²S bell player (plays `assets/sounds/<event>/`) |
| `smartbell-display.service` | SPI ILI9341 class display client |
| `smartbell-emergency.service` | GPIO26 panic button → emergency bell |
| `smartbell-led.service` | RGB status LED (GPIO27/22/23) |

### Step 8 (optional) — Offline local model
For offline operation, build a llama.cpp server with a small GGUF (e.g.
Qwen2.5-3B), point `LOCAL_BASE_URL`/`LOCAL_MODEL` in `scripts/router.env` at it,
then enable the pre-installed (but disabled) unit:

```bash
sudo systemctl enable --now smartbell-llama-local.service
```

When the internet drops, the router detects it and serves the local model
automatically (confirm at `/health`); it flips back when connectivity returns.

### Step 9 — Bell audio
Drop `.wav`/`.mp3` files into `assets/sounds/<event>/`
(`period`, `break`, `lunch`, `assembly`, `emergency`); the manifest is
`assets/sounds/sounds.json`, served at `/api/bell-sounds`. The Pi speaker and the
browser bell-monitor play the identical files.

### Updating a deployed Pi

```bash
cd ~/smartbell && git pull
.venv/bin/pip install -r requirements.txt -r requirements-router.txt -r requirements-pi.txt
sudo systemctl restart smartbell-backend smartbell-llm-router
```



---

*This document is the implementation contract for SmartBell on a Raspberry Pi 5.
The SPI display client, the connectivity-aware LLM router, the I²S bell player +
sound folders, and the 20-tool agentic catalogue are all implemented and tested in
this repository; the SmartBell backend is bundled in `backend/` (from
[KINGSAMDEKL/smartbell](https://github.com/KINGSAMDEKL/smartbell)) with the
upgrade wired into startup.*

## 28. Agentic upgrade (proactive, memory, messaging, learning)

SmartBell now acts on its own, not only when asked. Four always-on tools are added at startup (agentic_tools.install(), independent of ENABLE_AGENT_UPGRADE), and deterministic background routines run on the bell scheduler. Runtime tool set: 27 (15 query, 11 write, 1 control).

- Staff messaging: notify_staff (two-phase) reaches a teacher or all teachers by SMS/WhatsApp/in-app. messaging.py backends: sim (logs + StaffMessage row, default) or http (SMS_GATEWAY_URL + SMS_API_KEY). Closes the loop so cover requests reach a person, not just the class display.
- Persistent memory: manage_memory stores per-user or school notes and cross-session reminders (AgentMemory / AgentReminder). Long chats are summarised via compact_history.
- Scheduled autonomy: manage_schedule_task creates recurring jobs; proactive.py runs gap_scan, absence-substitute proposals, and escalation, alerting the Academic + Head Master. A daily gap scan is created by default when PROACTIVE_ENABLED.
- Plan-then-verify: auto_fill_gaps (Academic+) assigns a substitute to every unassigned period in one transaction, then re-queries find_conflicts to confirm the gaps closed (rolls back on error).
- Learning: find_substitute ranks teachers by past accepted covers (SubstituteOutcome), so reliable coverers surface first.
- Emergency follow-up: a panic press now also SMS-alerts all staff and logs the event, after the LLM-independent bell + display alarm.

Config: PROACTIVE_ENABLED, PROACTIVE_GAP_HOUR/MINUTE, ESCALATION_LEAD_MINUTES, SMS_BACKEND/SMS_GATEWAY_URL/SMS_API_KEY/SMS_SENDER_ID. All deterministic background work runs without the LLM, so it is reliable and token-free on the Pi.

## 29. LLM provider selector (admin Connections)

The connectivity-aware router is now multi-provider. The admin Connections panel has a Provider dropdown: pick a provider and its models load live (the router fetches that providers /v1/models with its key), then choose a model and Save. The switch is applied instantly and persisted by the router (active_provider.json); the backend stays keyless.

Configure providers in scripts/router.env (gitignored): provider 1 is the GROQ_* primary; add provider 2..6 with PROVIDERn_ID / PROVIDERn_LABEL / PROVIDERn_BASE_URL / PROVIDERn_API_KEY / PROVIDERn_MODEL. PROVIDERn_BASE_URL can point at any OpenAI-compatible host. Router endpoints: GET /v1/providers, GET /v1/models?provider=ID, POST /v1/active {provider,model}. Backend admin proxies: GET /api/admin/providers, GET /api/admin/providers/{id}/models, POST /api/admin/provider.

## 30. Engineering Implementation Requirements, Test Plan & Results

This chapter presents the engineering requirements that shaped SmartBell, the verification strategy used to demonstrate that those requirements are met, and the results of the automated and manual test campaigns. SmartBell is not a single program but an appliance: it spans a FastAPI backend and tool-calling agent, a connectivity-aware LLM router, four Raspberry Pi edge modules (display, bell player, emergency override, status LED), and the physical hardware that binds them together. The chapter therefore treats software correctness, hardware behaviour, and end-to-end integration as three distinct but related layers of verification.

Every automated figure reported below was produced by the repository test suites (pytest + Hypothesis for the backend, a hardware-free simulator suite for the edge modules, and Vitest for the kiosk frontend). Where a behaviour can only be confirmed on the assembled Pi, it is called out explicitly as an on-device manual check rather than an automated result.

### 30.1 Implementation requirements

The requirements below were derived from the product brief (an AI-assisted school bell and timetable appliance for a Tanzanian O-level secondary school) and refined during implementation. They are split into functional requirements (what the system must do), non-functional requirements (how well it must do it), and the hardware and software it depends on.

#### 30.1.1 Functional requirements

| ID | Requirement | Priority | Realised by |
| --- | --- | --- | --- |
| FR-1 | Staff manage the live timetable through natural-language chat; the agent interprets intent and calls the right tool | Must | `agent.py` (TOOL_DEFS + loop), `timetable_ops.py` |
| FR-2 | Every write previews the change first and commits only on explicit confirmation (yes / ndiyo / sawa) | Must | Two-phase writes + `confirm_action` control tool |
| FR-3 | Role-based access control is enforced in code, never by the model | Must | RBAC guards in the write handlers |
| FR-4 | The assistant stays on school topics, declines off-topic requests politely, and keeps a warm tone | Must | System prompt builder + agent policy |
| FR-5 | Responses are caller-identity aware (e.g. a System Admin asking for 'my periods' is told they are not assigned to a class) | Must | Caller context injected into the prompt/handlers |
| FR-6 | The assistant asks for clarification on ambiguity and resolves relative dates ('next Monday') automatically | Must | Prompt policy + `timetable_ops` week routing |
| FR-7 | The latest timetable is always shown, with columns chosen to fit the question and data (Status/Reason only when a period actually changed) | Must | `formatting.py` |
| FR-8 | The physical bell rings automatically on schedule and can be rung manually | Must | `bell_scheduler.py`, `ActiveBellQueue`, `ring_bell`, `bell_player` |
| FR-9 | An emergency override broadcasts an alarm to every display and messaging channel | Must | `emergency_override`, `notifier.py`, Telegram broadcast |
| FR-10 | Per-class public displays show the live board for that class | Must | `smartbell_display`, display API |
| FR-11 | A cover-request workflow (request / approve / deny) lets staff arrange substitution, and stays OFF the public class display | Must | `manage_request`, `request_slot`, notifier (silent board refresh) |
| FR-12 | The system keeps working offline via a local 3B model | Should | LLM router fallback, llama.cpp qwen2.5-3b |
| FR-13 | Every committed change is audited | Must | `ScheduleOverride` audit records |
| FR-14 | Staff can message and be alerted over Telegram, including emergency broadcast | Should | `telegram.py`, Cloudflare Worker relay |
| FR-15 | Bell audio is event-specific (period, break, lunch, assembly, emergency) and mirrored on the kiosk bell-monitor page | Should | `assets/sounds/<event>/`, bell-monitor page |

#### 30.1.2 Non-functional requirements

| ID | Requirement | Target / Metric |
| --- | --- | --- |
| NFR-1 | Runs on a single Raspberry Pi 5 (8GB) appliance | All services co-resident on one Pi 5 8GB |
| NFR-2 | Offline resilience | Connectivity hysteresis monitor (probe 10s, timeout 15s, fail threshold 2, ok threshold 2) flips ONLINE/OFFLINE; local 3B fallback |
| NFR-3 | Response latency | Frontier profile streams tokens live (real SSE); compact profile uses a buffered non-stream path tuned for small/offline models |
| NFR-4 | Integrity | The assistant never claims a change happened unless the tool actually committed it |
| NFR-5 | Security | Authorization checked in one central gate before any tool runs, with per-tool role requirements declared as data; a pending write is bound to the user who raised it and is one-shot with a 300s TTL; JWT single-active-session tokens; gitignored secrets; keyless backend (all keys held by the router) |
| NFR-6 | Maintainability | Single TOOL_DEFS source of truth for schema + validation; pinned `backend/requirements.txt` |
| NFR-7 | Testability | 357 automated tests (303 backend + 54 edge); every edge module has an auto/simulate mode so it runs with no hardware |
| NFR-8 | Reliability | systemd units are `Restart=always` and enabled, so services auto-start on boot and auto-restart on crash |

#### 30.1.3 Hardware requirements

| Component | Role |
| --- | --- |
| Raspberry Pi 5 (8GB) | Host for all services (backend, router, local model, edge modules) |
| 2.8" ILI9341 SPI display (320x240) | Per-class public board: clock, countdown, UP NEXT, notices, status strip |
| MAX98357A I2S amplifier + speaker | The bell — plays event audio from `assets/sounds/<event>/` |
| GPIO26 push button | Emergency / panic override |
| GPIO27 LED | Status indicator (idle heartbeat, active-low RGB) |
| RTC module | Keeps wall-clock time for the scheduler across reboots / offline |
| 5V power supply | Powers the Pi and peripherals |

#### 30.1.4 Software & runtime requirements

- Raspberry Pi OS Bookworm, 64-bit.
- Python 3.11.
- Backend stack: FastAPI, SQLAlchemy 2.0, APScheduler, Jinja2, PyJWT; SQLite in dev (WAL + busy_timeout), Postgres-ready for multi-host.
- LLM router: an OpenAI-compatible, connectivity-aware proxy (`src/llm_router`); the backend is keyless and points at it.
- Offline model: llama.cpp serving a local qwen2.5-3b GGUF, enabled via `scripts/install_offline_model.sh`.
- Pinned dependencies in `backend/requirements.txt` (newer FastAPI breaks the HTML pages).
- Device-tree overlays for the SPI display and I2S audio, added by `scripts/install.sh`.

### 30.2 Verification strategy & tooling

Verification is layered so that each concern is tested at the cheapest level that can prove it correct:

- **(a) Unit & property tests (backend logic).** pytest drives the agent loop, tool handlers, RBAC, formatting and timetable operations; Hypothesis adds property-based coverage that generates many inputs against invariants (for example, that a write never commits without confirmation). The language model is always mocked, so tests are deterministic and require no network or API key.
- **(b) Simulator tests (edge modules).** Every edge module (display, bell player, emergency override, LED) has an auto/simulate mode. The display uses a pure-PIL renderer that draws to an in-memory image, so the 2.8" board layout can be asserted pixel-free on a laptop. No GPIO, SPI or audio hardware is needed.
- **(c) Frontend unit tests (Vitest).** The kiosk JavaScript under `backend/app/static` is covered by Vitest unit tests.
- **(d) Manual / integration on the assembled Pi.** Behaviours that depend on real timing, real audio and real GPIO (bell sound, button latency, display refresh cadence) are validated on the assembled appliance.

The suites are run as follows:

```bash
# Backend / agent suite (from backend/)
DATABASE_URL="sqlite:///./smartbell.db" ../.venv/bin/python -m pytest tests/ -q --timeout=60

# Edge / simulator suite (from repo root)
.venv/bin/python -m pytest tests/ -q

# Frontend unit tests (from backend/app/static)
npx vitest run
```

Two design choices make the backend suite deterministic and fast. First, the database is freshly seeded per test and `hash_password` is patched in `conftest.py`, so seeding is cheap while still exercising real SQLAlchemy models. Second, no test ever calls a live model: the LLM is mocked, so the agent loop, two-phase confirm and tool routing are exercised against scripted model responses rather than a remote provider. On macOS the GNU `timeout` command is unavailable, so pytest-timeout (`--timeout=N`) is used to bound any single test.

One consequence of testing the real product behaviour is that a small number of tests are **profile-sensitive** or **wall-clock-sensitive** by design; these are documented honestly in section 30.5 rather than hidden.

### 30.3 Component-level test plans and results

Each subsection states the objective, the method, representative cases, the test artifact(s) that cover it, and the result. All results below are from the June 2026 development run described in section 30.5.

#### 30.3.1 Agent tool-calling loop & tool standards

- **Objective:** the agent selects the correct tool for a request, loops through multi-tool chains to completion, and every tool conforms to the shared schema/validation standard.
- **Method:** scripted model responses drive the loop; the tool catalogue is asserted against the expected 23 base tools (13 query, 9 write, 1 control); each tool is checked for standard-conformant schema and handler registration.
- **Representative cases:** single-tool query resolves immediately; a multi-tool chain runs within the iteration cap; an unknown tool name is rejected; every declared tool has a handler.
- **Artifacts:** `test_agent_loop.py`, `test_tool_standards.py`, `test_tool_catalogue.py`, `test_new_tools.py`.
- **Result:** Pass (under the compact profile these loop/confirm tests are green).

#### 30.3.2 Two-phase preview/confirm & model-driven confirm

- **Objective:** no write commits without an explicit confirmation, in both confirm modes.
- **Method:** drive a write tool to the preview (needs_confirmation) state, then supply a confirmation and assert the commit; separately verify the deterministic yes-shortcut and the model-driven path where the model itself calls confirm_action.
- **Representative cases:** preview then 'yes' commits; preview with no confirmation never commits; 'ndiyo' and 'sawa' accepted; model-driven confirm fires confirm_action.
- **Artifacts:** test_two_phase.py, test_deterministic_confirm.py.
- **Result:** Pass under the compact (deterministic-confirm) profile.

#### 30.3.3 RBAC & write handlers

- **Objective:** each write tool is gated by the caller role, and the handlers produce correct previews/commits with audit records.
- **Method:** invoke write handlers as different roles (Teacher through System Admin) and assert allow/deny; assert that a committed change writes a `ScheduleOverride` audit row and updates the live tables.
- **Representative cases:** a Teacher edits their own period (allowed); a Teacher attempts a school-wide event (denied); Academic Master+ declares a whole-school event (allowed); extend/shorten/self-study period edits set the correct status.
- **Artifacts:** `test_write_handlers.py`, `test_write_actions.py`.
- **Result:** `test_write_handlers` 16 passed. Three cases in `test_write_actions` are wall-clock-sensitive (see 30.5).

#### 30.3.4 Query handlers, formatting & prompt builder

- **Objective:** read-only queries return correct data and the assistant renders tables that fit the question, with a Status/Reason column only when a period actually changed.
- **Method:** exercise the 13 query handlers against seeded data; assert the formatter omits constant/empty columns and adds Status/Reason only for genuine changes; assert the system prompt carries caller identity, school-topics policy and tone.
- **Representative cases:** an all-normal day renders without a Status column; a day with a cancelled period includes Status/Reason; a System Admin asking for 'my periods' is told they have no class.
- **Artifacts:** `test_query_handlers.py`, `test_formatting.py`, `test_prompt_builder.py`.
- **Result:** Pass.

#### 30.3.5 Timetable operations: schedule changes, week routing, bell reschedule, autofill

- **Objective:** timetable edits resolve to the correct week, keep the live tables and bell queue consistent, and autofill fills gaps sensibly.
- **Method:** apply schedule changes and assert `ActiveWeekTimetable`/`NextWeekTimetable` reflect them; verify relative-date routing ('next Monday') selects the right week; assert a period time change reschedules the `ActiveBellQueue` the scheduler reads; verify agentic autofill proposes valid fills.
- **Representative cases:** move a period into next week routes to `NextWeekTimetable`; shorten a period reschedules the following bell; autofill offers a free/self-study slot.
- **Artifacts:** `test_agentic_schedule.py`, `test_week_routing.py`, `test_bell_reschedule.py`, `test_agentic_autofill.py`.
- **Result:** Pass.

#### 30.3.6 Bell subsystem

- **Objective:** the right bell event fires at the right time and the audio player selects the correct event sound.
- **Method:** backend tests assert bell events are emitted from the schedule; the edge simulator drives the player in simulate mode and asserts it resolves the event folder (period/break/lunch/assembly/emergency) and plays without hardware.
- **Representative cases:** a period boundary emits a period bell; a manual `ring_bell` reaches the player; an emergency event selects the emergency sound.
- **Artifacts:** `test_bell_events.py` (backend); `test_bell_player.py` (edge).
- **Result:** Pass.

#### 30.3.7 Connectivity router & SSE streaming

- **Objective:** the router transparently proxies an OpenAI-compatible API, flips ONLINE/OFFLINE with hysteresis, streams real SSE when asked, and falls back to the local model.
- **Method:** edge tests drive the router with mocked upstreams; assert byte-for-byte SSE pass-through when stream=true, buffered JSON otherwise, online->offline fallback before the first byte, a graceful error event when both are down, and provider selection/listing.
- **Representative cases:** stream=true relays text/event-stream unbuffered; upstream down flips OFFLINE after the fail threshold; recovery flips ONLINE after the ok threshold; frontier error maps to an SSE error event.
- **Artifacts:** `test_connectivity.py`, `test_frontier_streaming.py` (backend); `test_llm_router.py`, `test_router_providers.py` (edge).
- **Result:** `test_llm_router` 17 passed (includes 4 new SSE streaming/relay tests); `test_frontier_streaming` 9 passed under the frontier profile.

#### 30.3.8 Notifier / WebSocket push

- **Objective:** state changes push to the right clients over WebSocket so displays and chats stay live.
- **Method:** assert the notifier fans out to connected clients; assert write handlers wire a push on commit; verify school-event and notification pushes reach the correct scope.
- **Representative cases:** a committed period change pushes a board refresh to that class display; a school-wide event pushes to all displays; a notice pushes to the target class.
- **Artifacts:** `test_notifier.py`, `test_push_wiring.py`, `test_school_event_push.py`, `test_notifications.py`.
- **Result:** `test_push_wiring` 15 passed; the rest pass.

#### 30.3.9 Cover-request workflow & absence reporting

- **Objective:** staff can request a slot or cover, leaders approve/deny, and the workflow stays staff-internal.
- **Method:** run `request_slot` against free, self-study and occupied targets; assert free/self-study auto-apply and occupied escalates to `manage_request` (cover); run `report_absence` and assert the cover request carries the correct target date.
- **Representative cases:** claim a free slot (no approval); claim an occupied slot (escalates to cover); report an absence for 'next Monday' resolves to Monday, not today.
- **Artifacts:** `test_request_slot.py`, `test_report_absence.py`.
- **Result:** `test_request_slot` 2 passed; `test_report_absence` passes.

**Design decision (public-display suppression):** the cover request / approve / deny exchange is deliberately staff-internal. It does NOT push a banner to the public class display, so students never see substitution negotiations. On approval the board is refreshed silently so the substitute teacher simply appears in the timetable, with no disruptive banner. This keeps the public display focused on the schedule while the negotiation stays between staff (in-app + Telegram, anonymised to leaders).

#### 30.3.10 Emergency override

- **Objective:** a panic-button press raises an alarm everywhere and broadcasts immediately.
- **Method:** backend agentic tests assert the emergency path auto-commits (no confirm) and raises the display alarm plus a Telegram broadcast; the edge simulator drives the GPIO26 button in simulate mode.
- **Representative cases:** button press triggers a continuous ring and display alarm; emergency broadcast goes out instantly with an all-clear control.
- **Artifacts:** `test_agentic_emergency.py` (backend); `test_emergency_override.py` (edge).
- **Result:** Pass.

#### 30.3.11 Status LED

- **Objective:** the GPIO27 LED reflects system state without hardware in tests.
- **Method:** the edge simulator drives the LED module, asserting the active-low default, colour/test diagnostics, and that the idle heartbeat floors at 20 percent brightness.
- **Artifacts:** `test_led_indicator.py` (edge).
- **Result:** Pass.

#### 30.3.12 Display renderer (2.8" ILI9341)

- **Objective:** the per-class board renders a clean, readable layout on a 320x240 panel with no hardware.
- **Method:** the pure-PIL renderer draws to an in-memory image; tests assert the idle layout (centered headline plus a prominent UP NEXT block), long idle text word-wraps, the pushed-notice banner appears, and the active-change status strip shows its status colour and reason. The status wording 'Next class soon' is asserted.
- **Representative cases:** idle screen centers the headline and shows UP NEXT; a pushed notice draws the banner; an active change (e.g. Assembly CANCELLED - reason) draws the coloured strip.
- **Artifacts:** `test_display_renderer.py` (edge).
- **Result:** `test_display_renderer` 8 passed.

#### 30.3.13 Proactivity, memory, learning & messaging

- **Objective:** the agent behaves proactively where appropriate, retains short conversation memory, applies learned preferences, and routes staff messaging correctly.
- **Method:** agentic tests exercise proactive prompts, per-conversation memory, learning behaviour, in-app messaging routing and the Telegram channel (approve-by-reply, channel awareness).
- **Representative cases:** a proactive suggestion surfaces when relevant; memory carries context across turns; a broadcast requests admin approval; Telegram replies stay concise plain text.
- **Artifacts:** `test_agentic_proactive.py`, `test_agentic_memory.py`, `test_agentic_learning.py`, `test_agentic_messaging.py`, `test_telegram.py`.
- **Result:** Pass.

#### 30.3.14 Admin configuration

- **Objective:** runtime admin configuration (LLM providers, messaging settings) is validated, persisted and masked so secrets never leak.
- **Method:** exercise the admin config endpoints; assert provider add/update/delete round-trips, that secrets are returned masked (has_<key> booleans / last-4 hints), and that a masked re-save never clobbers the stored value.
- **Representative cases:** add a provider (key validated), read it back masked, delete it; re-save messaging settings without re-entering a secret.
- **Artifacts:** `test_admin_config.py`.
- **Result:** `test_admin_config` 6 passed.

### 30.4 System / end-to-end integration test plan

The scenarios below exercise the whole appliance from a user action through the agent, database, notifier and edge modules. Scenarios marked Verified are covered by automated tests and/or simulators; scenarios marked Manual (on-device) require the assembled Pi because they depend on real audio, GPIO or wall-clock timing.

| ID | Scenario | Steps | Expected result | Status |
| --- | --- | --- | --- | --- |
| SIT-1 | Staff self-service query | Log in; ask for own periods | Caller-aware answer; a class teacher sees their board, a System Admin is told they have no class | Verified |
| SIT-2 | Teacher cancels own future period | Ask to cancel; review preview; reply 'yes' | Preview shown, commit on yes, audit row written, class display refreshes, bell queue updates | Verified (logic) / Manual (on-device) |
| SIT-3 | Whole-day event | Academic Master declares a whole-school event; confirm | Event committed school-wide; all displays refresh; leaders notified | Verified (logic) / Manual (on-device) |
| SIT-4 | Cover request lifecycle | Teacher requests cover; leader approves, then denies another | Approve shows the substitute via a silent board refresh with NO banner on the public display; deny closes the request; both stay staff-internal | Verified |
| SIT-5 | Manual bell ring | Trigger a manual ring | Selected event audio plays on the Pi speaker and mirrors on the bell-monitor page | Manual (on-device) |
| SIT-6 | Scheduled bell | Wait for a period boundary | Correct event bell fires at the scheduled time | Manual (on-device) |
| SIT-7 | Emergency button | Press GPIO26 | Alarm on every display + continuous ring + instant Telegram broadcast with all-clear | Verified (logic + simulator) / Manual (on-device) |
| SIT-8 | Connectivity drop | Cut upstream connectivity, chat, then restore | Router flips to the local 3B after the fail threshold, chat still answers, flips back ONLINE after recovery | Verified (router logic) / Manual (full offline) |
| SIT-9 | Frontier streaming | Ask a question under the frontier profile | Tokens stream live into the chat UI with the thinking/caret animation | Verified (stream logic) / Manual (UI) |

### 30.5 Test execution results (summary)

The results below are from the current run on a macOS host (Python 3.11), with the backend model always mocked and the edge suite in simulate mode. The run date matters for four cases and is called out below: this run was on **Sunday 2 August 2026**.

| Suite | Tests | Passed | Notes |
| --- | --- | --- | --- |
| Backend / agent (pytest + Hypothesis) | 303 | 299 | 4 calendar-dependent, detailed below |
| Edge / simulator | 54 | 54 | none |
| Frontend | `npm run typecheck` + `npm run build` | both clean | type + build gate, not a unit-test count |
| TOTAL automated | 357 | 353 | see notes |

The backend suite of 303 tests completes in roughly 282 seconds; the edge suite of 54 tests in roughly 3 seconds.

The backend total grew from 273 to 303 with the agent-hardening work in section 30.5a: 30 new tests covering the centralised authorization gate, pending-action ownership, and prompt-budget behaviour.

#### The four non-passing backend cases

These are a **calendar dependency in the tests, not a code defect**:

1. `test_two_phase.py::test_two_phase_school_event_modify_bell`
2. `test_two_phase.py::test_two_phase_school_event_cancel_day_whole_school`
3. `test_write_handlers.py::test_bell_duration_change_cascades_uniformly`
4. `test_write_handlers.py::test_school_event_modify_bell_example_commits`

Each fixture targets **the current week's Monday**. Production refuses to write into the past, so once that Monday has passed the guard correctly rejects the change and the preview never reaches `needs_confirmation`. The consequence is that these four fail whenever the suite is run on a **weekend** and pass on a weekday — the run above was on a Sunday.

The correct reading is that the product behaviour is right and the fixtures are date-fragile. The fix belongs in the fixtures (choose the target day relative to a pinned "today", or freeze the clock), **not** in the guard. Weakening the past-date guard to turn these green would remove a real safety property in order to satisfy a test artefact.

### 30.5a Agent-hardening test coverage

The safety layer added in this iteration is covered by three dedicated backend suites (30 tests, all passing):

| File | Tests | Covers |
| --- | --- | --- |
| `test_rbac_gate.py` | 16 | The role ladder, the single authorization gate in `execute_tool`, argument-sensitive escalation (`school_event(holiday)` requires Head Master; `manage_request(approve)` requires Academic Master), and denials being audited as `REJECTED` rather than discarded |
| `test_pending_action_ownership.py` | 7 | A pending write is bound to the `user_id` that raised it; another user's confirmation does not commit it; the commit is one-shot; the 300-second TTL cannot be bypassed |
| `test_prompt_memory_injection.py` | 7 | Memory and reminder injection, and the `MAX_PROMPT_TOKENS = 1200` budget — that trimming sheds detail in a fixed order and never sheds a correctness-critical rule such as the weekend rule |

Front-end verification for the same work is a type and build gate rather than a unit-test count: `npm run typecheck` (`tsc --noEmit`) and `npm run build` (Vite) both complete clean. (`npm run lint` is not usable in this checkout — eslint is not installed.)

### 30.6 Requirements traceability matrix

The matrix maps every requirement from section 30.1 to the artifact(s) or method that verify it, so a reader can confirm no requirement is left unverified.

| Requirement | Verified by |
| --- | --- |
| FR-1 Natural-language timetable management | `test_agent_loop`, `test_tool_catalogue`, `test_query_handlers` |
| FR-2 Two-phase preview/confirm on every write | `test_two_phase`, `test_deterministic_confirm`, `test_pending_action_ownership` |
| FR-3 RBAC in code | `test_rbac_gate`, `test_write_handlers`, `test_write_actions` |
| FR-4 School-topics only + warm tone | `test_prompt_builder` |
| FR-5 Caller-identity awareness | `test_prompt_builder`, `test_query_handlers` |
| FR-6 Ambiguity clarification + relative-date resolution | `test_week_routing`, `test_report_absence` |
| FR-7 Latest timetable, fit-for-question columns | `test_formatting` |
| FR-8 Bell on schedule + manual ring | `test_bell_events`, `test_bell_reschedule`, edge `test_bell_player`; SIT-5/6 |
| FR-9 Emergency override broadcast | `test_agentic_emergency`, edge `test_emergency_override`; SIT-7 |
| FR-10 Per-class public displays | edge `test_display_renderer`; SIT-2/3 |
| FR-11 Cover-request workflow off the public display | `test_request_slot`, `test_report_absence`; SIT-4 |
| FR-12 Offline operation via local 3B | `test_connectivity`, edge `test_llm_router`; SIT-8 |
| FR-13 Audit logging | `test_write_handlers` (ScheduleOverride assertions) |
| FR-14 Telegram staff messaging | `test_telegram`, `test_agentic_messaging` |
| FR-15 Event-specific bell audio + bell monitor | `test_bell_events`, edge `test_bell_player`; SIT-5 |
| NFR-1 Single Pi 5 | Manual (on-device deployment) |
| NFR-2 Offline resilience / hysteresis | `test_connectivity`, edge `test_llm_router` |
| NFR-3 Response latency / streaming | `test_frontier_streaming`, edge `test_llm_router` |
| NFR-4 Integrity (no false commit claims) | `test_two_phase`, `test_write_handlers`, `test_pending_action_ownership` |
| NFR-5 Security (RBAC, JWT, masked secrets) | `test_rbac_gate`, `test_write_handlers`, `test_admin_config` |
| NFR-6 Maintainability (single TOOL_DEFS) | `test_tool_standards`, `test_tool_catalogue` |
| NFR-7 Testability (357 tests, simulators) | whole suite; edge suite in simulate mode |
| NFR-8 Reliability (systemd Restart=always) | Manual (on-device systemd units) |

### 30.7 Known limitations & test notes

For transparency, the following limitations and testing caveats apply:

- **Four calendar-dependent backend tests.** Four fixtures in `test_two_phase` and `test_write_handlers` target the current week's Monday, so they fail when the suite runs on a weekend and pass on a weekday (303 collected, 299 passing on the Sunday run recorded in 30.5). The behaviour they trip over — refusing to write into the past — is correct; the fragility is in the fixtures' date arithmetic, and the fix is to pin the reference date rather than relax the guard.
- **Profile-sensitive backend tests (by design).** The backend suite targets two agent profiles (compact and frontier). Each subgroup is green under the profile it was written for; the deployed default is the primary reference.
- **Wall-clock-sensitive write-action tests.** `test_write_actions` edits fixed early-morning periods and depends on the host time of day (or a frozen clock). The underlying safety guard behaviour, refusing to edit an already-ended period, is correct.
- **The confirmation UI has not been exercised end-to-end in a browser.** The Confirm/Cancel card is verified by type-check, production build, and the backend-side tests for affirmative parsing and pending-action ownership; a live click-through against a running router is still outstanding.
- **Accessibility.** Full WCAG/accessibility conformance requires manual testing with assistive technologies and expert review; it is not covered by the automated suites.
- **Real-hardware timing.** Bell audio latency, button debounce, display refresh cadence and scheduled-bell timing need on-device manual validation on the assembled Pi.
- **Cloud provider availability.** freemodel.dev gpt-5.5 streaming was verified reachable, but remains subject to provider availability; the router mitigates this with the offline fallback.
- **Offline path prerequisite.** The offline route depends on a local llama.cpp 3B (qwen2.5-3b) being installed via `scripts/install_offline_model.sh`; without it, an outage degrades to an error rather than a local answer.

