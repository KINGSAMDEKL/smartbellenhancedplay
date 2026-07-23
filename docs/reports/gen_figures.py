#!/usr/bin/env python3
"""
gen_figures.py - Render every SmartBell report diagram and chart as a
high-quality, coloured PNG.

Diagrams (block, architecture, component, flowchart, wiring, use-case, ER,
agent loop, state machines, DFD) are drawn with Graphviz using straight
orthogonal edges (splines=ortho), no curves, no in-image titles, clear
arrow directions, and colour-coded blocks.

Charts (timeline, trade-off matrices, tone envelopes, memory budget,
test results, performance) are drawn with matplotlib as clean, coloured
figures.

All output PNGs are written next to this script in docs/reports/.
Captions live in the Word document, so figures carry NO embedded title.
"""

import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle
import graphviz

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------------------
# Shared palette
# ---------------------------------------------------------------------------
PAL = {
    "blue":   ("#2E5A88", "#D6E2F0"),
    "green":  ("#3C7A34", "#DEF0D8"),
    "orange": ("#C55A11", "#FCE1D0"),
    "purple": ("#6C2FA0", "#E7DBF3"),
    "teal":   ("#1C7C7C", "#D2EAEA"),
    "grey":   ("#4D4D4D", "#EDEDED"),
    "red":    ("#B01717", "#F7D6D6"),
    "gold":   ("#B8860B", "#FBEECB"),
}
BAR = ["#2E5A88", "#C55A11", "#3C7A34", "#6C2FA0", "#1C7C7C", "#B8860B", "#B01717"]

DPI = 200

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "axes.edgecolor": "#333333",
    "axes.linewidth": 0.9,
    "axes.grid": True,
    "grid.color": "#DDDDDD",
    "grid.linewidth": 0.7,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
    "savefig.bbox": "tight",
    "savefig.dpi": DPI,
})


def gv(name, engine="dot", rankdir="TB"):
    """Create a Graphviz Digraph pre-styled for engineering diagrams."""
    g = graphviz.Digraph(name, engine=engine, format="png")
    g.attr(rankdir=rankdir, splines="ortho", nodesep="0.45", ranksep="0.55",
           bgcolor="white", dpi=str(DPI), fontname="Helvetica")
    g.attr("node", shape="box", style="filled,rounded", fontname="Helvetica",
           fontsize="12", color="#333333", penwidth="1.3", margin="0.14,0.09")
    g.attr("edge", fontname="Helvetica", fontsize="10", color="#333333",
           penwidth="1.3", arrowsize="0.85")
    return g


def render(g, out):
    path = os.path.join(HERE, out)
    g.render(path, cleanup=True)
    print("wrote", out + ".png")


def node(g, nid, label, kind="blue", shape="box"):
    fg, bg = PAL[kind]
    g.node(nid, label, fillcolor=bg, color=fg, shape=shape)


# ===========================================================================
# GRAPHVIZ DIAGRAMS
# ===========================================================================

def fig01_process_model():
    g = gv("fig01", rankdir="LR")
    g.attr("node", shape="box")
    phases = [
        ("Phase 1", "Backend + DB"),
        ("Phase 2", "Agentic LLM"),
        ("Phase 3", "Router"),
        ("Phase 4", "Display"),
        ("Phase 5", "Bell"),
        ("Phase 6", "Integration"),
    ]
    kinds = ["blue", "green", "teal", "orange", "purple", "gold"]
    for i, (p, sub) in enumerate(phases):
        lbl = f"{p}\\n{sub}\\n\\nPlan\\nDesign\\nBuild\\nTest\\nReview"
        node(g, f"p{i}", lbl, kinds[i])
    for i in range(len(phases) - 1):
        g.edge(f"p{i}", f"p{i+1}", xlabel="increment")
    # feedback nodes below
    for i in range(1, len(phases)):
        node(g, f"f{i}", "Review\\nfeedback", "grey")
        g.edge(f"p{i}", f"f{i}", style="dashed", arrowhead="none",
               constraint="false")
        g.edge(f"f{i}", f"p{i}", style="dashed", constraint="false")
    render(g, "fig01_process_model")


def fig02_block_diagram():
    g = gv("fig02", rankdir="LR")
    with g.subgraph(name="cluster_pi") as c:
        c.attr(label="Raspberry Pi 5 (8 GB)", style="rounded", color="#2E5A88",
                penwidth="2", fontname="Helvetica-Bold", fontsize="13")
        node(c, "backend", "FastAPI Backend\\n+ Agent", "blue")
        node(c, "router", "Connectivity\\nRouter", "teal")
        node(c, "local", "llama.cpp\\n(local model)", "purple")
        node(c, "db", "SQLite\\nDatabase", "gold", shape="cylinder")
        node(c, "disp", "SPI Display", "green")
        node(c, "bell", "I2S Bell\\n+ Speaker", "orange")
        node(c, "gpio", "GPIO:\\nLED + Panic Button", "red")
    node(g, "staff", "Browser / Kiosk\\n/ Staff", "grey")
    node(g, "cloud", "Cloud LLM\\nProvider", "grey")
    g.edge("staff", "backend", xlabel="HTTP / WebSocket")
    g.edge("backend", "router", xlabel="OpenAI-compatible API")
    g.edge("router", "cloud", xlabel="HTTPS (online)")
    g.edge("router", "local", xlabel="HTTP (offline)")
    g.edge("backend", "db", xlabel="SQL")
    g.edge("backend", "disp", xlabel="WebSocket push")
    g.edge("backend", "bell", xlabel="Ring events")
    g.edge("backend", "gpio", xlabel="Alarm / status")
    render(g, "fig02_block_diagram")


def fig03_architecture():
    g = gv("fig03", rankdir="LR")
    with g.subgraph(name="cluster_pi") as c:
        c.attr(label="Raspberry Pi 5 (8 GB)", style="rounded", color="#2E5A88",
                penwidth="2", fontname="Helvetica-Bold", fontsize="13")
        node(c, "backend",
             "FastAPI Backend\\n"
             "\\u2022 REST API (/api/*)\\n"
             "\\u2022 WebSocket (/ws/*)\\n"
             "\\u2022 Agent loop (tool-calling)\\n"
             "\\u2022 APScheduler (bell cron)\\n"
             "\\u2022 Validation service\\n"
             "\\u2022 RBAC enforcement", "blue")
        node(c, "router",
             "Connectivity Router\\n"
             "\\u2022 Health monitor (10 s probe)\\n"
             "\\u2022 Hysteresis (2 fail / 2 pass)\\n"
             "\\u2022 Per-request timeout fallback", "teal")
        node(c, "local", "llama.cpp\\nQwen2.5-3B (local)", "purple")
        node(c, "db", "SQLite\\nDatabase (WAL)", "gold", shape="cylinder")
        node(c, "disp", "SPI Display\\nClient", "green")
        node(c, "bell", "I2S Bell\\nPlayer", "orange")
        node(c, "gpio", "GPIO Driver\\nLED + Panic Button", "red")
    node(g, "staff", "Browser / Kiosk\\n/ Staff", "grey")
    node(g, "cloud", "Cloud LLM\\nProvider", "grey")
    g.edge("staff", "backend", xlabel="chat messages")
    g.edge("backend", "router", xlabel="tool calls")
    g.edge("router", "cloud", xlabel="HTTPS (online)")
    g.edge("router", "local", xlabel="HTTP (offline)")
    g.edge("backend", "db", xlabel="schedule updates")
    g.edge("backend", "disp", xlabel="display frames")
    g.edge("backend", "bell", xlabel="ring commands")
    g.edge("backend", "gpio", xlabel="alarm trigger")
    render(g, "fig03_architecture")


def fig04_component_layers():
    g = gv("fig04", rankdir="TB")
    layers = [
        ("L4", "SOFTWARE DOMAIN (intelligent brain)", "purple",
         [("s_cloud", "Cloud LLM"), ("s_router", "Connectivity Router"),
          ("s_local", "Local LLM (llama.cpp)")]),
        ("L3", "COORDINATOR LAYER (core logic)", "blue",
         [("c_agent", "Agent Engine"), ("c_bell", "Bell Scheduler"),
          ("c_emg", "Emergency Override"), ("c_notif", "Notifier")]),
        ("L2", "BOUNDARY LAYER (drivers)", "teal",
         [("b_spi", "SPI Driver"), ("b_i2s", "I2S/ALSA Driver"),
          ("b_gpio", "GPIO Driver"), ("b_ws", "WebSocket Layer")]),
        ("L1", "HARDWARE DOMAIN (physical layer)", "orange",
         [("h_disp", "ILI9341 Display"), ("h_amp", "MAX98357A + Speaker"),
          ("h_led", "LED + Button"), ("h_rtc", "RTC Battery")]),
    ]
    for lid, title, kind, boxes in layers:
        with g.subgraph(name=f"cluster_{lid}") as c:
            fg, bg = PAL[kind]
            c.attr(label=title, style="filled,rounded", color=fg,
                   fillcolor="#FBFBFB", penwidth="2",
                   fontname="Helvetica-Bold", fontsize="12", labeljust="l")
            c.attr(rank="same")
            for nid, lbl in boxes:
                node(c, nid, lbl, kind)
    # vertical data-flow arrows between layers
    g.edge("c_agent", "s_router", dir="both", xlabel="LLM requests/responses")
    g.edge("c_bell", "b_i2s", xlabel="play commands")
    g.edge("c_emg", "b_gpio", xlabel="alarm trigger")
    g.edge("c_notif", "b_ws", xlabel="push updates")
    g.edge("b_spi", "h_disp", xlabel="frame data (SPI)")
    g.edge("b_i2s", "h_amp", xlabel="audio (I2S)")
    g.edge("b_gpio", "h_led", dir="both", xlabel="signals")
    render(g, "fig04_component_layers")


def fig05_flowchart():
    g = gv("fig05", rankdir="TB")
    node(g, "start", "START", "green", shape="oval")
    node(g, "msg", "User sends message\\nvia chat", "grey", shape="parallelogram")
    node(g, "recv", "Backend identifies\\nuser and role", "blue")
    node(g, "llm", "Agent sends request\\nto LLM via router", "blue")
    node(g, "net", "Internet\\navailable?", "gold", shape="diamond")
    node(g, "cloud", "Route to\\ncloud LLM", "teal")
    node(g, "localn", "Route to\\nlocal llama.cpp", "purple")
    node(g, "tool", "LLM returns tool call\\nwith arguments", "blue")
    node(g, "iswrite", "Write\\noperation?", "gold", shape="diamond")
    node(g, "read", "Execute read;\\nreturn result", "teal")
    node(g, "fmt", "Format and display\\nresponse", "teal")
    node(g, "preview", "Show preview\\nto user", "orange")
    node(g, "conf", "User\\nconfirms?", "gold", shape="diamond")
    node(g, "cancel", "Cancel; discard", "red")
    node(g, "write", "Validate args; check RBAC;\\nwrite to DB", "green")
    node(g, "cascade", "Cascade bell timings", "green")
    node(g, "push", "Push update to\\ndisplays (WebSocket)", "green")
    node(g, "log", "Log action to\\naudit table", "green")
    node(g, "retc", "Return confirmation\\nto user", "green")
    node(g, "end1", "END", "grey", shape="oval")
    node(g, "end2", "END", "grey", shape="oval")
    node(g, "end3", "END", "grey", shape="oval")
    g.edge("start", "msg")
    g.edge("msg", "recv")
    g.edge("recv", "llm")
    g.edge("llm", "net")
    g.edge("net", "cloud", xlabel="Yes")
    g.edge("net", "localn", xlabel="No")
    g.edge("cloud", "tool")
    g.edge("localn", "tool")
    g.edge("tool", "iswrite")
    g.edge("iswrite", "read", xlabel="No")
    g.edge("read", "fmt")
    g.edge("fmt", "end1")
    g.edge("iswrite", "preview", xlabel="Yes")
    g.edge("preview", "conf")
    g.edge("conf", "cancel", xlabel="No")
    g.edge("cancel", "end2")
    g.edge("conf", "write", xlabel="Yes")
    g.edge("write", "cascade")
    g.edge("cascade", "push")
    g.edge("push", "log")
    g.edge("log", "retc")
    g.edge("retc", "end3")
    render(g, "fig05_flowchart")


def fig06_wiring():
    g = gv("fig06", rankdir="LR")
    node(g, "pi",
         "Raspberry Pi 5\\n(40-pin GPIO header)\\n"
         "CE0(8) MISO(9) MOSI(10) SCLK(11)\\n"
         "DC(24) RST(25)\\n"
         "BCLK(18) LRC(19) DIN(21)\\n"
         "LED-B(22) LED-G(23) LED-R(27)\\n"
         "BTN(26)  5V  3V3  GND", "blue")
    node(g, "disp",
         "ILI9341 Display\\nCS RST D/C SDI SCK SDO\\nVCC(3V3) GND LED", "green")
    node(g, "amp",
         "MAX98357A Amp\\nBCLK LRC DIN\\nVin(5V) GND\\n-> 4\\u03a9 3 W Speaker", "orange")
    node(g, "led", "RGB LED\\n(220\\u03a9 / 100\\u03a9 x2\\nseries resistors)", "red")
    node(g, "btn", "Panic Button\\n(GPIO26 pull-up\\n100 nF debounce)", "purple")
    # data lines
    g.edge("pi", "disp", xlabel="SPI (MOSI/MISO/SCLK/CS/DC/RST)",
           color=PAL["green"][0], penwidth="1.6")
    g.edge("pi", "amp", xlabel="I2S (BCLK/LRC/DIN) + 5V",
           color=PAL["orange"][0], penwidth="1.6")
    g.edge("pi", "led", xlabel="GPIO 22/23/27 (via resistors)",
           color=PAL["red"][0], style="solid")
    g.edge("pi", "btn", xlabel="GPIO 26 (input, pull-up)",
           color=PAL["purple"][0], style="solid")
    render(g, "fig06_wiring")


def fig07_usecase():
    g = gv("fig07", rankdir="LR")
    g.attr("node", shape="box")
    # actors
    for aid, lbl in [("teacher", "Teacher"), ("am", "Academic Master"),
                     ("hm", "Head Master"), ("admin", "System Administrator")]:
        node(g, aid, "\\U0001F464\\n" + lbl, "grey")
    node(g, "sched", "<<actor>>\\nBell Scheduler\\n(daemon)", "gold")
    ucs = [
        ("u1", "Query own timetable"), ("u2", "Cancel own period"),
        ("u3", "Postpone own period"), ("u4", "Swap periods"),
        ("u5", "Report absence /\\nrequest cover"),
        ("u6", "Query any timetable"), ("u7", "Modify any period"),
        ("u8", "Assign substitute"),
        ("u9", "Declare school-wide\\nevent"),
        ("u10", "Ring / stop bell\\nmanually"), ("u11", "Emergency override"),
        ("u12", "Manage users & roles"), ("u13", "Configure LLM provider"),
        ("u14", "View audit logs"),
        ("u15", "Ring bell on schedule"), ("u16", "Cascade bell timings"),
        ("u17", "Generate weekly\\ntimetable"),
    ]
    with g.subgraph(name="cluster_sys") as c:
        c.attr(label="SmartBell System", style="rounded", color="#2E5A88",
               penwidth="2", fontname="Helvetica-Bold", fontsize="13")
        for uid, lbl in ucs:
            node(c, uid, lbl, "blue", shape="oval")
    # actor -> use case
    for u in ["u1", "u2", "u3", "u4", "u5"]:
        g.edge("teacher", u)
    for u in ["u6", "u7", "u8", "u9", "u10", "u11"]:
        g.edge("am", u)
    g.edge("hm", "u9")
    for u in ["u12", "u13", "u14"]:
        g.edge("admin", u)
    for u in ["u15", "u16", "u17"]:
        g.edge("sched", u)
    # inheritance
    g.edge("teacher", "am", xlabel="inherits", style="dashed", arrowhead="onormal")
    g.edge("am", "hm", xlabel="inherits", style="dashed", arrowhead="onormal")
    render(g, "fig07_usecase")


def fig08_db_layering():
    g = gv("fig08", rankdir="TB")
    node(g, "base", "BASE TIMETABLE\\n(immutable weekly template)", "blue")
    node(g, "live", "LIVE TIMETABLE\\n(editable; one copy per week)", "green")
    node(g, "audit", "AUDIT LOG\\n(append-only history)", "gold")
    node(g, "agent", "Agent write actions\\n(modify, cancel, postpone, swap)", "orange")
    g.edge("base", "live", xlabel="Weekly generation (copy base to live)")
    g.edge("live", "audit", xlabel="Every modification recorded")
    g.edge("agent", "live", xlabel="write")
    render(g, "fig08_db_layering")


def fig09_er_diagram():
    g = gv("fig09", rankdir="LR")
    g.attr(ranksep="1.0", nodesep="0.5")
    g.attr("node", shape="record", style="filled", fontsize="10")

    def ent(nid, title, fields, kind):
        fg, bg = PAL[kind]
        rows = "|".join(fields)
        g.node(nid, "{" + title + "|" + rows + "}", fillcolor=bg, color=fg)

    # GROUP 1 PEOPLE
    ent("User", "User (People)",
        ["PK id", "username", "email", "password_hash", "title", "full_name",
         "role", "phone", "is_active", "telegram_chat_id"], "blue")
    ent("UserSettings", "UserSettings",
        ["PK/FK user_id", "theme", "font_size", "speech_lang", "sound_alerts"], "blue")
    # GROUP 2 SCHOOL
    ent("SchoolClass", "SchoolClass (School)",
        ["PK id", "form_level", "stream", "name", "FK room_id", "FK class_teacher"], "green")
    ent("Subject", "Subject",
        ["PK id", "name", "code", "is_core"], "green")
    ent("Room", "Room",
        ["PK id", "name", "is_lab", "capacity"], "green")
    ent("TeachingAssignment", "TeachingAssignment",
        ["PK id", "FK teacher_id", "FK subject_id", "FK class_id"], "green")
    # GROUP 3 TIMETABLE
    ent("TimetableEntry", "TimetableEntry (BASE)",
        ["PK id", "version", "is_active", "FK class_id", "weekday",
         "period_number", "FK subject_id", "FK teacher_id", "FK room_id"], "teal")
    ent("ActiveWeekTimetable", "ActiveWeekTimetable (LIVE)",
        ["PK id", "week_start_date", "FK class_id", "weekday", "period_number",
         "FK subject_id", "FK teacher_id", "status", "reason", "FK modified_by"], "teal")
    ent("TimetableVersion", "TimetableVersion",
        ["PK id", "version", "label", "is_active", "FK created_by"], "teal")
    ent("NextWeekTimetable", "NextWeekTimetable",
        ["PK id", "(same as ActiveWeek)"], "teal")
    # GROUP 4 BELL
    ent("BellSlot", "BellSlot (BASE)",
        ["PK id", "sequence", "kind", "label", "period_number",
         "start_time", "end_time", "ring_pattern", "rings"], "orange")
    ent("ActiveBellQueue", "ActiveBellQueue (LIVE)",
        ["PK id", "week_start_date", "weekday", "sequence", "kind",
         "actual_start", "actual_end", "ring_pattern", "reason", "FK modified_by"], "orange")
    ent("NextWeekBellQueue", "NextWeekBellQueue",
        ["PK id", "(same as ActiveBellQueue)"], "orange")
    # GROUP 5 AUDIT & OPS
    ent("ScheduleOverride", "ScheduleOverride",
        ["PK id (UUID)", "event_type", "status", "target_date", "FK class_id",
         "period_number", "delta_minutes", "FK created_by", "FK approved_by"], "purple")
    ent("CommandLog", "CommandLog",
        ["PK id", "FK user_id", "raw_text", "interpreted_tool",
         "interpreted_args", "result", "FK override_id", "created_at"], "purple")
    ent("Conversation", "Conversation",
        ["PK id (UUID)", "FK user_id", "title", "created_at"], "purple")
    ent("Message", "Message",
        ["PK id", "FK conversation_id", "role", "content", "tool_calls"], "purple")
    ent("Device", "Device",
        ["PK id", "device_uid", "name", "device_type", "FK class_id", "status"], "gold")
    ent("StaffMessage", "StaffMessage",
        ["PK id", "FK to_user_id", "body", "channel", "status"], "gold")
    ent("AgentMemory", "AgentMemory",
        ["PK id", "scope", "FK user_id", "key", "value"], "gold")
    ent("AgentReminder", "AgentReminder",
        ["PK id", "FK user_id", "text", "due_at", "status"], "gold")
    ent("ScheduledAgentTask", "ScheduledAgentTask",
        ["PK id", "name", "action", "params", "cron_hour", "enabled"], "gold")
    ent("SubstituteOutcome", "SubstituteOutcome",
        ["PK id", "FK teacher_id", "FK class_id", "period_number", "accepted"], "gold")
    ent("AppSetting", "AppSetting",
        ["PK key", "value", "is_secret", "updated_at"], "gold")

    def rel(a, b, label=""):
        # crow's foot at the many end (b)
        g.edge(a, b, arrowhead="crow", arrowtail="none", dir="both",
               xlabel=label, color="#555555")

    rel("User", "TeachingAssignment")
    rel("Subject", "TeachingAssignment")
    rel("SchoolClass", "TeachingAssignment")
    rel("SchoolClass", "TimetableEntry")
    rel("SchoolClass", "ActiveWeekTimetable")
    rel("SchoolClass", "ScheduleOverride")
    rel("User", "ScheduleOverride", "created_by")
    rel("User", "CommandLog")
    rel("User", "Conversation")
    rel("Conversation", "Message")
    rel("SchoolClass", "Device")
    g.edge("User", "UserSettings", arrowhead="tee", arrowtail="tee",
           dir="both", xlabel="1:1", color="#555555")
    g.edge("BellSlot", "ActiveBellQueue", style="dashed", xlabel="generates",
           color="#555555")
    g.edge("TimetableEntry", "ActiveWeekTimetable", style="dashed",
           xlabel="generates", color="#555555")
    render(g, "fig09_er_diagram")


def fig10_agent_loop():
    g = gv("fig10", rankdir="TB")
    node(g, "s", "User sends message", "green", shape="oval")
    node(g, "call", "Agent calls LLM\\nwith tool catalogue", "blue")
    node(g, "ret", "LLM returns tool_call\\n(name + args)", "blue")
    node(g, "isw", "Write tool?", "gold", shape="diamond")
    node(g, "read", "Execute read;\\nreturn result", "teal")
    node(g, "val", "Validate args;\\ncheck RBAC", "orange")
    node(g, "vok", "Validation\\npassed?", "gold", shape="diamond")
    node(g, "err", "Return error\\nto user", "red")
    node(g, "prev", "Store pending action;\\nshow preview", "orange")
    node(g, "wait", "Wait for user response", "orange")
    node(g, "conf", "User\\nconfirmed?", "gold", shape="diamond")
    node(g, "disc", "Discard pending action", "red")
    node(g, "commit", "Commit to database", "green")
    node(g, "casc", "Cascade bell timings", "green")
    node(g, "push", "Push WebSocket updates", "green")
    node(g, "aud", "Write audit log entry", "green")
    node(g, "rc", "Return confirmation", "green")
    node(g, "e1", "END", "grey", shape="oval")
    node(g, "e2", "END", "grey", shape="oval")
    node(g, "e3", "END", "grey", shape="oval")
    node(g, "e4", "END", "grey", shape="oval")
    g.edge("s", "call"); g.edge("call", "ret"); g.edge("ret", "isw")
    g.edge("isw", "read", xlabel="No"); g.edge("read", "e1")
    g.edge("isw", "val", xlabel="Yes"); g.edge("val", "vok")
    g.edge("vok", "err", xlabel="No"); g.edge("err", "e2")
    g.edge("vok", "prev", xlabel="Yes"); g.edge("prev", "wait")
    g.edge("wait", "conf")
    g.edge("conf", "disc", xlabel="No"); g.edge("disc", "e3")
    g.edge("conf", "commit", xlabel="Yes")
    g.edge("commit", "casc"); g.edge("casc", "push")
    g.edge("push", "aud"); g.edge("aud", "rc"); g.edge("rc", "e4")
    render(g, "fig10_agent_loop")


def fig17_sequence():
    """UML-style sequence diagram drawn with matplotlib (straight lines only)."""
    lifelines = ["User", "Frontend", "Backend/\nAgent", "Router", "LLM",
                 "Database", "Display"]
    xs = {name: i for i, name in enumerate(lifelines)}
    msgs = [
        ("User", "Frontend", "Postpone my period 3 by 10 min", False),
        ("Frontend", "Backend/\nAgent", "WebSocket message", False),
        ("Backend/\nAgent", "Router", "LLM request (tools + context)", False),
        ("Router", "LLM", "forward (cloud or local)", False),
        ("LLM", "Router", "tool_call(modify_period,{p:3,delta:10})", True),
        ("Router", "Backend/\nAgent", "tool_call response", True),
        ("Backend/\nAgent", "Backend/\nAgent", "validate args, check RBAC", False),
        ("Backend/\nAgent", "Frontend", "preview: 'Period 3 -> 10:10. Confirm?'", True),
        ("User", "Frontend", "yes", False),
        ("Frontend", "Backend/\nAgent", "confirm", False),
        ("Backend/\nAgent", "Database", "UPDATE live; INSERT override", False),
        ("Backend/\nAgent", "Backend/\nAgent", "cascade bell timings", False),
        ("Backend/\nAgent", "Display", "WebSocket push (new schedule)", False),
        ("Backend/\nAgent", "Frontend", "'Done. Period 3 now starts 10:10.'", True),
    ]
    fig, ax = plt.subplots(figsize=(11, 8))
    top = len(msgs) + 1
    cols = {name: BAR[i % len(BAR)] for i, name in enumerate(lifelines)}
    for name, x in xs.items():
        ax.plot([x, x], [0.2, top], color="#999999", linestyle=(0, (4, 3)),
                linewidth=1.0, zorder=1)
        ax.add_patch(Rectangle((x - 0.42, top), 0.84, 0.7, facecolor=cols[name],
                     edgecolor="#333333", zorder=3))
        ax.text(x, top + 0.35, name, ha="center", va="center", color="white",
                fontsize=10, fontweight="bold", zorder=4)
    for k, (src, dst, label, dashed) in enumerate(msgs):
        y = top - 1 - k
        x1, x2 = xs[src], xs[dst]
        style = "-" if not dashed else (0, (5, 3))
        col = "#B01717" if dashed else "#2E5A88"
        if x1 == x2:  # self message
            ax.annotate("", xy=(x1 + 0.28, y - 0.18), xytext=(x1 + 0.28, y + 0.12),
                        arrowprops=dict(arrowstyle="-|>", color=col, linewidth=1.4))
            ax.plot([x1, x1 + 0.28, x1 + 0.28], [y + 0.12, y + 0.12, y - 0.18],
                    color=col, linewidth=1.4)
            ax.text(x1 + 0.35, y, label, ha="left", va="center", fontsize=8.5)
        else:
            ax.annotate("", xy=(x2, y), xytext=(x1, y),
                        arrowprops=dict(arrowstyle="-|>", color=col,
                                        linewidth=1.4, linestyle=style))
            mid = (x1 + x2) / 2
            ax.text(mid, y + 0.18, label, ha="center", va="bottom", fontsize=8.5)
    ax.set_xlim(-0.7, len(lifelines) - 0.3)
    ax.set_ylim(-0.3, top + 1.1)
    ax.axis("off")
    save_mpl(fig, "fig17_sequence")


def fig11_rbac_ladder():
    g = gv("fig11", rankdir="BT")
    rungs = [
        ("r1", "Teacher\\nquery own; cancel/postpone own; report own absence", "grey"),
        ("r2", "Senior Teacher\\n+ request cover for others", "teal"),
        ("r3", "Academic Master\\n+ modify any period; assign substitutes; shorten breaks", "green"),
        ("r4", "Head Master\\n+ declare school-wide events (holiday, assembly)", "blue"),
        ("r5", "System Administrator\\n+ manage users; configure LLM; view audit logs", "purple"),
    ]
    for rid, lbl, kind in rungs:
        node(g, rid, lbl, kind)
    for i in range(len(rungs) - 1):
        g.edge(rungs[i][0], rungs[i + 1][0], xlabel="inherits rights of level below")
    render(g, "fig11_rbac_ladder")


def fig12_router_sm():
    g = gv("fig12", rankdir="LR")
    node(g, "online", "ONLINE", "green", shape="oval")
    node(g, "offline", "OFFLINE", "orange", shape="oval")
    node(g, "s1", "System start\\n(probe succeeds)", "grey", shape="plaintext")
    node(g, "s2", "System start\\n(probe fails)", "grey", shape="plaintext")
    g.edge("s1", "online")
    g.edge("s2", "offline")
    g.edge("online", "offline", xlabel="2 consecutive probe failures")
    g.edge("offline", "online", xlabel="2 consecutive probe successes")
    g.edge("online", "online",
           xlabel="per-request timeout:\\nfall back to local for this request")
    render(g, "fig12_router_sm")


def fig13_bell_sm():
    g = gv("fig13", rankdir="LR")
    node(g, "start", "Service start", "grey", shape="plaintext")
    node(g, "idle", "IDLE", "blue", shape="oval")
    node(g, "rebuild", "REBUILDING", "orange", shape="oval")
    node(g, "ring", "RINGING", "green", shape="oval")
    g.edge("start", "idle")
    g.edge("idle", "rebuild", xlabel="midnight cron /\\nschedule change")
    g.edge("rebuild", "idle", xlabel="rebuild complete;\\ncron registered")
    g.edge("idle", "ring", xlabel="slot time reached")
    g.edge("ring", "idle", xlabel="ring duration elapsed")
    render(g, "fig13_bell_sm")


def fig14_emergency_sm():
    g = gv("fig14", rankdir="LR")
    node(g, "start", "Service start", "grey", shape="plaintext")
    node(g, "idle", "IDLE", "blue", shape="oval")
    node(g, "active", "ACTIVE\\ncontinuous alarm;\\nbroadcast to displays", "red", shape="oval")
    node(g, "cool", "COOLDOWN", "orange", shape="oval")
    g.edge("start", "idle")
    g.edge("idle", "active", xlabel="panic button pressed\\n(GPIO interrupt)")
    g.edge("active", "cool", xlabel="alarm cleared\\n(button / admin)")
    g.edge("cool", "idle", xlabel="cooldown timer\\nelapsed (5 s)")
    render(g, "fig14_emergency_sm")


def fig44_dfd0():
    g = gv("fig44", rankdir="LR")
    node(g, "staff", "Staff\\n(Teacher / AM / HM / Admin)", "grey")
    node(g, "sys", "SmartBell\\nSystem", "blue", shape="oval")
    node(g, "cloud", "Cloud LLM\\nProvider", "grey")
    node(g, "disp", "Classroom\\nDisplays & Bells", "green")
    g.edge("staff", "sys", xlabel="natural-language commands")
    g.edge("sys", "staff", xlabel="previews, confirmations, answers")
    g.edge("sys", "cloud", xlabel="reasoning requests")
    g.edge("cloud", "sys", xlabel="tool calls")
    g.edge("sys", "disp", xlabel="schedule + ring events")
    render(g, "fig44_dfd0")


def fig45_dfd1():
    g = gv("fig45", rankdir="LR")
    node(g, "staff", "Staff", "grey")
    node(g, "disp", "Displays\\n& Bells", "green")
    node(g, "cloud", "Cloud LLM", "grey")
    node(g, "p1", "1.0\\nInterpret command\\n(agent + router)", "blue", shape="oval")
    node(g, "p2", "2.0\\nValidate & confirm\\n(RBAC, two-phase)", "orange", shape="oval")
    node(g, "p3", "3.0\\nApply change\\n(cascade + notify)", "green", shape="oval")
    node(g, "d1", "D1  Live Timetable", "teal", shape="folder")
    node(g, "d2", "D2  Audit Log", "purple", shape="folder")
    g.edge("staff", "p1", xlabel="command")
    g.edge("p1", "cloud", xlabel="prompt", dir="both")
    g.edge("p1", "p2", xlabel="tool call + args")
    g.edge("p2", "staff", xlabel="preview / confirm request", dir="both")
    g.edge("p2", "p3", xlabel="confirmed action")
    g.edge("p3", "d1", xlabel="update", dir="both")
    g.edge("p3", "d2", xlabel="record")
    g.edge("p3", "disp", xlabel="schedule + ring events")
    render(g, "fig45_dfd1")


# ===========================================================================
# MATPLOTLIB CHARTS
# ===========================================================================

def save_mpl(fig, out):
    path = os.path.join(HERE, out + ".png")
    fig.savefig(path)
    plt.close(fig)
    print("wrote", out + ".png")


def fig15_timeline():
    phases = [
        ("Phase 1: Backend + DB", 0, 3, BAR[0]),
        ("Phase 2: Agentic LLM", 3, 4, BAR[1]),
        ("Phase 3: Router", 7, 2, BAR[2]),
        ("Phase 4: Display", 9, 2, BAR[3]),
        ("Phase 5: Bell", 9, 2, BAR[4]),
        ("Phase 6: Integration", 11, 3, BAR[5]),
    ]
    fig, ax = plt.subplots(figsize=(9, 4))
    for i, (name, start, dur, col) in enumerate(phases):
        y = len(phases) - i
        ax.barh(y, dur, left=start, height=0.55, color=col,
                edgecolor="#333333", linewidth=0.8)
        ax.text(start + dur / 2, y, f"{dur} wk", ha="center", va="center",
                color="white", fontweight="bold", fontsize=10)
        ax.text(-0.3, y, name, ha="right", va="center", fontsize=10)
    ax.set_xlim(0, 14)
    ax.set_ylim(0.3, len(phases) + 0.8)
    ax.set_yticks([])
    ax.set_xlabel("Project week")
    ax.set_xticks(range(0, 15, 1))
    ax.grid(axis="x")
    ax.grid(axis="y", visible=False)
    save_mpl(fig, "fig15_timeline")


def _matrix(out, rows, cols, data, winner_row):
    fig, ax = plt.subplots(figsize=(1.4 * len(cols) + 2, 0.7 * len(rows) + 1.6))
    arr = np.array(data, dtype=float)
    im = ax.imshow(arr, cmap="YlGnBu", aspect="auto", vmin=1, vmax=5)
    ax.set_xticks(range(len(cols)))
    ax.set_xticklabels(cols, rotation=20, ha="right")
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels(rows)
    for i in range(len(rows)):
        for j in range(len(cols)):
            v = arr[i, j]
            ax.text(j, i, f"{v:.0f}", ha="center", va="center",
                    color="white" if v >= 3.5 else "#222222", fontweight="bold")
    # highlight winner
    ax.add_patch(Rectangle((-0.5, winner_row - 0.5), len(cols), 1, fill=False,
                           edgecolor="#B01717", linewidth=3))
    ax.set_xticks(np.arange(-.5, len(cols), 1), minor=True)
    ax.set_yticks(np.arange(-.5, len(rows), 1), minor=True)
    ax.grid(which="minor", color="white", linewidth=1.5)
    ax.tick_params(which="minor", length=0)
    cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label("Score (1 = poor, 5 = excellent)")
    save_mpl(fig, out)


def fig16_llm_matrix():
    rows = ["Offline-only 3B", "Offline-only 7B", "Online-only", "Hybrid (chosen)"]
    cols = ["Accuracy", "Latency", "RAM usage", "Offline\nresilience", "Overall"]
    data = [
        [3, 4, 4, 5, 4.0],
        [4, 2, 2, 5, 3.25],
        [5, 5, 5, 1, 4.0],
        [5, 4, 4, 5, 4.5],
    ]
    _matrix("fig16_llm_matrix", rows, cols, data, winner_row=3)


def _tradeoff(out, options, criteria, scores, winner_idx):
    fig, ax = plt.subplots(figsize=(9, 4.2))
    n_opt = len(options)
    n_crit = len(criteria)
    x = np.arange(n_crit)
    w = 0.8 / n_opt
    for i, opt in enumerate(options):
        bars = ax.bar(x + i * w - 0.4 + w / 2, scores[i], w, label=opt,
                      color=BAR[i], edgecolor="#333333", linewidth=0.7,
                      hatch="//" if i == winner_idx else None)
    ax.set_xticks(x)
    ax.set_xticklabels(criteria)
    ax.set_ylabel("Score (1 = poor, 5 = best)")
    ax.set_ylim(0, 5.5)
    ax.legend(title="Option (hatched = chosen)", fontsize=9)
    ax.grid(axis="y")
    ax.grid(axis="x", visible=False)
    save_mpl(fig, out)


def fig29_display_tradeoff():
    options = ["HDMI/DSI monitor", "USB LCD", "SPI TFT (chosen)"]
    criteria = ["Cost", "GPIO usage", "Driver\nmaturity", "Power", "Suitability"]
    # higher = better (cost/power/gpio inverted to 'goodness')
    scores = [
        [1, 3, 5, 1, 2],   # HDMI
        [3, 2, 3, 3, 3],   # USB
        [5, 5, 4, 5, 5],   # SPI
    ]
    _tradeoff("fig29_display_tradeoff", options, criteria, scores, winner_idx=2)


def fig30_audio_tradeoff():
    options = ["GPIO PWM", "USB audio", "I2S + MAX98357A (chosen)"]
    criteria = ["Audio\nquality", "Cost", "Simplicity", "Port usage"]
    scores = [
        [2, 5, 4, 5],   # PWM
        [4, 3, 3, 2],   # USB
        [5, 4, 4, 5],   # I2S
    ]
    _tradeoff("fig30_audio_tradeoff", options, criteria, scores, winner_idx=2)


def fig31_tone_envelopes():
    patterns = [
        ("SINGLE (880 Hz, 3 s)", [(0, 3)], BAR[0]),
        ("DOUBLE (1047 Hz x2)", [(0, 1.5), (2.0, 3.5)], BAR[1]),
        ("LONG (660 Hz, 5 s)", [(0, 5)], BAR[2]),
        ("MELODY (C5-E5-G5-C6)", [(0, 2), (2, 4), (4, 6), (6, 8)], BAR[3]),
        ("CONTINUOUS (1200/800 Hz)", [(0, 8)], BAR[6]),
    ]
    fig, axes = plt.subplots(len(patterns), 1, figsize=(8, 8), sharex=True)
    t = np.linspace(0, 8, 2000)
    for ax, (name, bursts, col) in zip(axes, patterns):
        env = np.zeros_like(t)
        for (a, b) in bursts:
            env[(t >= a) & (t <= b)] = 1.0
        if "MELODY" in name:
            freqs = [523, 659, 784, 1046]
            y = np.zeros_like(t)
            for k, (a, b) in enumerate(bursts):
                m = (t >= a) & (t <= b)
                y[m] = np.sin(2 * np.pi * freqs[k] * (t[m] - a) / 8 * 6)
            y *= env
        elif "CONTINUOUS" in name:
            sw = (np.floor(t * 4) % 2)
            y = np.where(sw == 0, np.sin(2 * np.pi * 1200 * t / 8 * 6),
                         np.sin(2 * np.pi * 800 * t / 8 * 6)) * env
        else:
            f = 30
            y = np.sin(2 * np.pi * f * t) * env
        ax.plot(t, y, color=col, linewidth=1.0)
        ax.fill_between(t, y, 0, color=col, alpha=0.25)
        ax.set_ylabel(name, rotation=0, ha="right", va="center", fontsize=9)
        ax.set_yticks([])
        ax.set_ylim(-1.3, 1.3)
        ax.grid(axis="x")
    axes[-1].set_xlabel("Time (seconds)")
    fig.subplots_adjust(hspace=0.35, left=0.28)
    save_mpl(fig, "fig31_tone_envelopes")


def fig40_memory_budget():
    segs = [
        ("OS + system services", [1.0, 1.0], BAR[5]),
        ("FastAPI backend", [0.5, 0.5], BAR[0]),
        ("SQLite + WAL", [0.1, 0.1], BAR[2]),
        ("llama.cpp model", [0.0, 3.0], BAR[3]),
        ("Display + Bell client", [0.2, 0.2], BAR[1]),
        ("Free headroom", [6.2, 3.2], "#CFCFCF"),
    ]
    modes = ["Online mode", "Offline mode"]
    fig, ax = plt.subplots(figsize=(6.5, 5))
    bottom = np.zeros(2)
    x = np.arange(2)
    for name, vals, col in segs:
        vals = np.array(vals)
        ax.bar(x, vals, bottom=bottom, label=name, color=col,
               edgecolor="#333333", linewidth=0.7, width=0.55)
        for xi in x:
            if vals[xi] >= 0.4:
                ax.text(xi, bottom[xi] + vals[xi] / 2, f"{vals[xi]:.1f}",
                        ha="center", va="center", fontsize=9,
                        color="white" if col != "#CFCFCF" else "#333333")
        bottom += vals
    ax.axhline(6.0, color="#B01717", linestyle="--", linewidth=1.5)
    ax.text(1.35, 6.05, "6 GB working budget", color="#B01717", fontsize=9,
            ha="right")
    ax.set_xticks(x)
    ax.set_xticklabels(modes)
    ax.set_ylabel("Memory (GB)")
    ax.set_ylim(0, 8.4)
    ax.legend(fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=2)
    ax.grid(axis="y")
    ax.grid(axis="x", visible=False)
    save_mpl(fig, "fig40_memory_budget")


def fig41_functional_tests():
    areas = ["Timetable queries", "Schedule modifications", "Two-phase confirmation",
             "RBAC enforcement", "Bell scheduling", "Emergency override",
             "Display updates", "Cover-request workflow"]
    vals = [100] * len(areas)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    y = np.arange(len(areas))
    ax.barh(y, vals, color=BAR[2], edgecolor="#333333", linewidth=0.7, height=0.6)
    for yi, v in zip(y, vals):
        ax.text(v - 3, yi, "PASS", ha="right", va="center", color="white",
                fontweight="bold", fontsize=9)
    ax.set_yticks(y)
    ax.set_yticklabels(areas)
    ax.invert_yaxis()
    ax.set_xlim(0, 105)
    ax.set_xlabel("Pass rate (%)")
    ax.grid(axis="x")
    ax.grid(axis="y", visible=False)
    save_mpl(fig, "fig41_functional_tests")


def fig42_performance():
    metrics = ["Agent median", "Agent 95th pct", "Display refresh",
               "Bell latency", "DB query", "WS push", "Boot"]
    online = [1200, 3100, 500, 100, 15, 50, 45000]
    offline = [8500, 14200, 500, 100, 15, 50, 45000]
    targets = [10000, 20000, 1000, 1000, 100, 200, 120000]
    x = np.arange(len(metrics))
    w = 0.38
    fig, ax = plt.subplots(figsize=(9.5, 4.6))
    ax.bar(x - w / 2, online, w, label="Online", color=BAR[0],
           edgecolor="#333333", linewidth=0.7)
    ax.bar(x + w / 2, offline, w, label="Offline", color=BAR[1],
           edgecolor="#333333", linewidth=0.7)
    ax.plot(x, targets, "D--", color="#B01717", label="Target threshold",
            markersize=6)
    ax.set_yscale("log")
    ax.set_ylabel("Latency (ms, log scale)")
    ax.set_xticks(x)
    ax.set_xticklabels(metrics, rotation=20, ha="right")
    ax.legend(fontsize=9)
    ax.grid(axis="y", which="both")
    ax.grid(axis="x", visible=False)
    save_mpl(fig, "fig42_performance")


def fig43_test_execution():
    suites = ["Backend / agent", "Edge / simulator"]
    passed = [269, 54]
    envdep = [4, 0]
    x = np.arange(len(suites))
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    ax.bar(x, passed, 0.5, label="Passed", color=BAR[2],
           edgecolor="#333333", linewidth=0.7)
    ax.bar(x, envdep, 0.5, bottom=passed, label="Environment-dependent",
           color=BAR[1], edgecolor="#333333", linewidth=0.7)
    for xi, (p, e) in enumerate(zip(passed, envdep)):
        ax.text(xi, p / 2, str(p), ha="center", va="center", color="white",
                fontweight="bold")
        if e:
            ax.text(xi, p + e / 2, str(e), ha="center", va="center",
                    color="white", fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(suites)
    ax.set_ylabel("Number of tests")
    ax.legend(fontsize=9)
    ax.set_title("")
    ax.text(0.5, max(passed) + 12, "Total 323 / 327 passed (98.8%)",
            ha="center", fontsize=10, color="#333333", transform=ax.transData)
    ax.grid(axis="y")
    ax.grid(axis="x", visible=False)
    save_mpl(fig, "fig43_test_execution")


# ---------------------------------------------------------------------------
def main():
    # Graphviz diagrams
    fig01_process_model()
    fig02_block_diagram()
    fig03_architecture()
    fig04_component_layers()
    fig05_flowchart()
    fig06_wiring()
    fig07_usecase()
    fig08_db_layering()
    fig09_er_diagram()
    fig10_agent_loop()
    fig11_rbac_ladder()
    fig12_router_sm()
    fig13_bell_sm()
    fig14_emergency_sm()
    fig44_dfd0()
    fig45_dfd1()
    # matplotlib charts
    fig15_timeline()
    fig16_llm_matrix()
    fig17_sequence()
    fig29_display_tradeoff()
    fig30_audio_tradeoff()
    fig31_tone_envelopes()
    fig40_memory_budget()
    fig41_functional_tests()
    fig42_performance()
    fig43_test_execution()
    print("\nAll figures generated.")


if __name__ == "__main__":
    main()
