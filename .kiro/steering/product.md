# SmartBell — product context

An AI-assisted **school bell + timetable appliance** for a Tanzanian O-level
secondary school, running on a single **Raspberry Pi 5**. Staff manage the live
timetable and the physical bell by **chatting in natural language**; the agent
interprets, validates, and (after confirmation) commits changes.

## Who uses it (roles, low→high authority)
Teacher → Class Teacher → Academic Master → Head Master → System Admin. RBAC is
enforced **in code**, never by the model. Teachers act on their own periods;
Academic Master+ does timetable-wide events; Head Master+ does holidays/closures.

## Core behaviours the assistant must keep
- **School-topics only.** Greetings, small talk, and a warm tone are welcome;
  off-topic questions (sports, trivia, stories, general knowledge) are politely
  declined in one sentence.
- **Always show the latest timetable**, and **choose table columns that fit the
  question and data** — include a **Status/Reason** column only when a period is
  actually changed (cancelled/postponed/swapped/etc.); when everything is
  Normal, omit Status/Reason and never pad tables with empty/constant columns.
- **Caller-identity aware** — e.g. a System Admin asking "my periods" is told
  they are not assigned to a class.
- **Ask on ambiguity** ("which Form 1 class?"); resolve relative dates
  ("next Monday") automatically — never ask the user to restate a date.
- **Two-phase writes** — every change previews first and commits only on an
  explicit confirmation ("yes / ndiyo / sawa"). In the web chat that preview
  also appears as a **Confirm / Cancel** card stating that nothing has been
  applied yet; the buttons send the same ordinary chat reply a user would type,
  so both routes go through one server-side confirmation path.
- **A confirmation belongs to the person who asked.** A pending change can only
  be committed by the user who raised it, is consumed on first use, and expires
  after five minutes, so nobody can confirm someone else's change and a stale
  preview can't be applied to data that has since moved on.
- **School-wide events are admin-only** (System Admin, Head Master, Academic
  Master). Authorization is checked centrally before a tool runs, and a refusal
  is recorded in the audit log as an explicit `REJECTED` entry rather than
  disappearing — staff can see what was attempted and blocked, not just what
  succeeded.
- **Integrity** — never claim a change happened unless the tool committed it.

## Timetable domain rules staff expect the assistant to know
- **Religion has two teachers per class** — Islamic Knowledge (IRK) and Christian Religious Education (CRE), the two main faiths in Tanzania. Every class has both; the timetable shows the Religion row as `Islamic: <name> | Christian: <name>`. Do not present it as unassigned.
- **General Cleaning and Sports & Games are the week s teacher-on-duty** — one regular Teacher/Class Teacher (never a leader/admin), rotated every week. Timetable renders those periods as `<Name> (on duty)`.
- **Self Study and free periods intentionally have no teacher** — the assistant should present them as independent study, not as gaps or conflicts to fix.
- **Teachers may replace a missed period on their own** using `request_slot` — apply immediately on any FREE or self-study slot, no approval needed; Academic Master + Head Master are notified anonymously afterwards. Occupied slots are NOT auto-swapped; the assistant escalates to `manage_request` (cover) so the Academic Master decides.
- **Important committed changes anonymously notify the leaders** — school-wide events, teaching assignments, cover requests, absences, and slot claims go to the Academic Master + Head Master in-app + Telegram with a one-line summary, without the acting user having to ask. Routine per-period edits, bell rings and reverts stay quiet.
- **Approvals reach admins on both channels** — a broadcast to all staff routes through an Approve/Reject card on Telegram AND an in-app notification to every Academic/Head/Admin.
- **DPI-blocked Telegram networks are supported** — some Tanzanian ISPs SNI-block api.telegram.org; deploying the Cloudflare Worker relay (docs/TELEGRAM.md) makes the bot work anyway.

## Hardware (single Pi 5, no ESP32/MQTT)
2.8" ILI9341 SPI display, MAX98357A I²S amplifier + speaker (the bell), a GPIO26
panic button, a GPIO27 status LED, and an RTC. The bell plays audio files from
`assets/sounds/<event>/` on the Pi speaker and the SPA bell-monitor page
(`/app/bell-monitor`).

## User interface
The interface is a **React + TypeScript single-page app** (in `frontend/`),
served by the backend at **`/app`** — chat, settings, a full admin panel, the
public class display (`/app/display/<class>`), and the bell monitor. The old
Jinja/server-rendered UI has been removed; legacy URLs redirect to `/app`.
