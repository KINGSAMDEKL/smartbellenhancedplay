---
inclusion: auto
---
# SmartBell — agent tool catalogue (23 base tools)

Active set on the frontier model (freemodel.dev gpt-5.5): **13 query · 9 write ·
1 control**. Single source of truth = `TOOL_DEFS` in `agent.py`; the optional
`smartbell_agent_upgrade` (granular aliases) is OFF by default.

## Query (read-only, run immediately)
- `lookup_timetable` — class/teacher/own timetable, day or week, with Status+Reason
- `lookup_person` — staff profile + contact
- `lookup_subject` — who teaches a subject (optionally in a class)
- `school_status` — what's on now / at a time / for a class
- `bell_schedule` — daily bell timing
- `list_staff` — staff list + roles + workload
- `search_info` — classes/subjects/overview/admins
- `check_availability` — who/what is free at a period
- `get_history` — recent action log
- `list_changes` — schedule changes/events for a week/day
- `find_conflicts` — teacher/room double-bookings + unassigned periods; scope labels this/next week; activity periods (Religion/Cleaning/Sports/Self Study) are NOT counted unassigned
- `find_substitute` — teachers free to cover a period, subject specialists first
- `device_status` — **NEW**: which bell players + class displays are connected RIGHT NOW (per class) + in-app clients, so the agent knows if a ring will actually sound and which classes have a live screen

## Write (two-phase preview→confirm, RBAC, audited)
- `modify_period` — postpone/cancel/swap/extend/shorten/self_study (single or batch) — teacher(own)→admin
- `notify_class` — display message / running-late — teacher
- `ring_bell` — manual/emergency bell ring — Academic+ — **IMMEDIATE (no preview/confirm): rings at once; CONTINUOUS also raises the display alarm**
- `manage_request` — request/approve/deny/list cover (pass day + week=next for the right date, not just today) — teacher→academic
- `assign_teacher` — assign teacher to subject+class — Academic+
- `school_event` — cancel_day/modify_bell/cancel_assembly/late_start/stop_bell/move_day/holiday/early_closure — Academic+ (holiday/closure → Head+). cancel_assembly takes shift=keep (silence assembly, keep other periods at normal times) or shift=compress (pull the day earlier); late_start sets an absolute first-bell time (at_time, e.g. 08:00). All bell/day changes are audited overrides and revertable. stop_bell applies IMMEDIATELY (no preview/confirm).
- `revert_change` — undo applied period change(s), restore to normal — Academic+
- `request_slot` — **NEW**: relocate a period to a free slot on another day, or claim a free/self-study slot for your subject — teacher(own) or admin. Both APPLY IMMEDIATELY on a free/self-study target (no approval needed); Academic Master + Head Master are notified anonymously afterwards. If the target is NOT free the tool returns needs_academic_master=True - route to manage_request(action=request) or the Academic Master directly.
- `report_absence` — **NEW**: report a teacher away for a day or a range and handle ALL their periods at once — cover (raise substitute requests) or self_study (set periods to self-study). Defaults to YOURSELF; Academic+ may pass teacher_name to act for another teacher; a range may span into next week via to_week — teacher(own)→admin (cover requests await Academic Master approval)

## Control
- `confirm_action` — commit a pending previewed write ("yes/ndiyo/sawa")

## Safety layer (applies to every tool, not per-handler)
- **One authorization gate.** `execute_tool` calls `_authorize` BEFORE the
  handler runs, so a tool cannot be reached by a role that may not run it even
  if its handler forgets to check. The required role is declared as data on the
  `TOOL_DEFS` entry, not in prose: `min_rank`, `also_allow` (roles outside the
  rank ladder, e.g. SYSTEM_ADMIN for `ring_bell`) and the argument-sensitive
  `rank_by_action` / `rank_by_event` (e.g. `manage_request(approve)` needs
  Academic Master; `school_event(holiday|early_closure)` needs Head Master).
  Set those keys when adding a tool — do not re-implement a check in the handler.
- **A pending write belongs to one user.** The preview is stored with the
  `user_id` that raised it and `confirm_action` will only commit a pending
  action owned by the confirming user, so one user's "yes" can never commit
  another's change. Commits are one-shot (consumed on use) and expire after
  300 s, so a stale preview cannot be replayed against changed data.
- **Denials are recorded, not silent.** A blocked call is written to
  `CommandLog` as `REJECTED` (see `CommandResult` in `models/enums.py`:
  `SUCCESS` / `REJECTED` / `PENDING_APPROVAL` / `ERROR`). All four render as
  distinct states in the admin Logs panel.
- **The prompt has a budget.** System-prompt assembly is capped at
  `MAX_PROMPT_TOKENS = 1200`, trimming in a fixed order (assignments →
  examples → reminders → memory). Domain rules that change correctness — the
  weekend rule especially — live in the never-trimmed core, so a long
  conversation degrades detail rather than dropping a safety rule.
- **The confirm step is visible in the UI.** A `needs_confirmation` envelope is
  forwarded to the browser as a `tool_result` event and the chat renders a
  Confirm/Cancel card (`ConfirmBar` in `frontend/src/pages/ChatPage.tsx`). The
  buttons send ordinary `"yes"` / `"no"` chat messages, so the backend keeps
  sole ownership of confirmation logic and the typed path is the same path.

## Rules when adding/editing a tool
1. Add one entry to `TOOL_DEFS` (`kind`, `description`, `parameters` with
 `enum`-constrained fixed values, accurate `required`, `handler: None`;
 write tools also `commit: None`). The projection adds
 `additionalProperties:false` automatically — don't add it by hand.
2. Implement the logic in `timetable_ops.py`; keep RBAC + DB writes there.
3. Query → `register_handler(name, handler)`. Write → a preview handler
 returning `{success, preview:True, tool, summary}` + a commit handler;
 `register_handler(name, preview, commit=commit)`. Commit pushes displays.
4. Don't add overlapping/alias tools — prefer few broad tools (keeps the prompt
 lean and routing reliable). Whole-day move already = `school_event(move_day)`.
5. Add tests in `backend/tests/test_new_tools.py` (or alongside) — deterministic,
 no live model. Keep `test_tool_standards`/`test_tool_catalogue` green.

## Example tasks the agent can do
"My periods today?" · "Cancel my period 7 next Monday" → yes · "Who can cover
Form 2C period 3?" · "Any clashes this week?" · "Undo what Mr Mussa did to Form
1B today" → yes · "Shorten lunch to 40 min" · "Move Form 1A's Monday to
Wednesday" · "Ring/stop the bell" · "Declare Friday a holiday" (Head+) ·
"Move my Form 2C Monday period 4 to Wednesday period 6" → yes · "Claim the free
slot in Form 3 Science period 5 Tuesday for Physics" → yes.
"I am sick today, arrange cover" → yes · "I am at a seminar Mon-Wed, set my
periods to self-study" → yes.
Off-topic (sports/trivia) is declined; greetings are welcomed.

## Agentic layer (always-on, installed at startup)

Four tools are appended to the live catalogue at boot via agentic_tools.install() (NOT gated by ENABLE_AGENT_UPGRADE), making the runtime set **27 tools (15 query, 11 write, 1 control)** — verified by counting `TOOL_DEFS` after `install()`, so use these figures rather than restating an older count. Files: agentic_tools.py (tools), messaging.py, agent_memory.py, proactive.py, agent_tasks.py.

- notify_staff (write, two-phase): SMS/WhatsApp/in-app message to a named staff member, or broadcast to all teachers. A Teacher may message a LEADER (Academic/Head/Admin) directly (e.g. request cover); Class Teacher+ to message a peer teacher; Academic+ to broadcast. SMS_BACKEND: sim (log+DB, default) or http (gateway).
- manage_memory (query): remember/recall/forget plus remind/reminders/done. Personal by default; scope=school needs Academic+.
- manage_schedule_task (query): create/list/enable/disable/delete recurring jobs (gap_scan, absence_substitutes, escalation). Academic+ to change; list open.
- auto_fill_gaps (write, two-phase, Academic+): plans a substitute for every unassigned live-week period, applies in one transaction (rollback on error), then re-queries find_conflicts to verify.

### Proactive autonomy (no LLM, runs on a schedule)
proactive.py acts without being asked, invoked by APScheduler jobs that agent_tasks.register_all() wires at startup (default daily gap scan when PROACTIVE_ENABLED).
- scan_gaps: alert admins to unassigned/double-booked periods.
- propose_substitutes_for_absences: suggest a free cover per gap.
- escalation_check: URGENT alert if an uncovered period starts within ESCALATION_LEAD_MINUTES.
- emergency_followup: on panic, SMS all staff + log it (from POST /api/display/emergency, after the LLM-independent bell).

### Learning
find_substitute ranks candidates by subject match, then most past covers, then name. SubstituteOutcome rows feed the cover count so reliable coverers surface first.

### History memory
run_agent feeds chat history through agent_memory.compact_history, which summarises older turns into one system note instead of a hard cut, keeping long chats within budget.

## Telegram channel (interactive)
- Linked staff chat with THIS agent directly in the Telegram bot: messages route to run_agent_simple (conversation tg:<chat_id>); all tools, RBAC and two-phase confirm apply, with a live typing indicator. Admins approve/reject pending broadcasts by replying approve/reject. Bot API works over a configurable proxy (Admin > Messaging > Telegram Proxy) with auto-failover.
- AUTO CHANGE-NOTICE (no LLM, no asking): every IMPORTANT committed change (school_event, assign_teacher, manage_request, report_absence) fires _notify_leaders_of_change in agent.py, which anonymously (created_by=None) messages the Academic Master + Head Master in-app + Telegram with a one-line summary. The acting user is skipped. Fire-and-forget.
- APPROVAL IN BOTH CHANNELS: telegram.request_approval now also pushes an in-app notification to every Academic/Head/Admin (kind=approval) so a pending broadcast approval shows in the web app as well as the Telegram Approve/Reject card.
- CHANNEL AWARENESS: run_agent/run_agent_simple take a `channel` param ("web" default, "telegram" from the bot). A "CHANNEL / MESSAGE ORIGIN" system line tells the agent where the message came from so it can adapt (concise plain text on Telegram) and knows admins can approve there.
- PURE-AGENTIC CONFIRM (frontier models): with MODEL_DRIVEN_CONFIRM=true there is NO deterministic auto-commit. When a preview is pending, run_agent injects a "PENDING CONFIRMATION" note listing the waiting change(s) and pre-loads the confirm_action schema, so the model itself calls confirm_action when the user agrees. The deterministic yes-shortcut only runs when MODEL_DRIVEN_CONFIRM=false.

## Activity periods (never marked unassigned or conflict)
- **Religion** has TWO teachers per class: Islamic Knowledge (IRK) and Christian Religious Education (CRE), the two main faiths in Tanzania. Stored as normal TeachingAssignment rows (subject_id=IRK/CRE, class_id=<class>, teacher_id=<teacher>) so each class has both. `ensure_religion_teachers(db)` runs at startup (main.py) and idempotently backfills any missing pairing. `get_religion_teachers(db, class_id)` returns {"islamic": User, "christian": User}. The class + weekly timetable show them as `Islamic: <name> | Christian: <name>` for the Religion row.
- **General Cleaning + Sports & Games** are covered by the weeks TEACHER ON DUTY (`get_teacher_on_duty(db, week_start)`, rotating deterministically, always a Teacher or Class Teacher - never a leader/admin), shown as `Name (on duty)`.
- **Self Study + free periods** genuinely have no teacher on purpose - stored as teacher_id=NULL and rendered as `—`. The assistant should treat them as independent study.
- The single helper `_activity_teacher_label(db, class_id, subj_code, teacher, duty_teacher)` decides which label to render.
- Codes: `NON_TEACHING_SUBJECT_CODES={REL, SELF, CLEAN, SPORT}` (find_conflicts skips these entirely); `DUTY_SUBJECT_CODES={CLEAN, SPORT}` (Religion is NOT on duty).
