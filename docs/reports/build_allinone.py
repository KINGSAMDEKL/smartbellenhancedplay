#!/usr/bin/env python3
"""
Build a professional all-in-one A4 multi-page .drawio from the 27 figure sources.

For each figure:
  - compute the content bounding box
  - pick page orientation (landscape if wider than tall, else portrait)
  - uniformly scale the whole diagram (geometry + fontSize + strokeWidth) so it
    fits inside one A4 page with margins, then centre it on the page
Fonts/strokes are scaled by the SAME factor as the geometry, so proportions and
readability are preserved exactly - the figure just fills one printable A4 sheet.
"""
import re
import xml.etree.ElementTree as ET

SRC = "docs/reports/drawio"

# A4 in px at ~96dpi (matches draw.io's A4 format), and page margin.
A4_W, A4_H = 826, 1169
MARGIN = 44
MAX_SCALE = 1.9          # don't blow tiny diagrams up absurdly
MIN_SCALE = 0.05

# ordered (file, page-name) — logical reading order, sequential page numbers
FIGURES = [
    ("01_architecture.drawio",              "01  System Architecture"),
    ("02_block_diagram.drawio",             "02  System Block Diagram"),
    ("03_component_diagram.drawio",         "03  Component Diagram"),
    ("04_deployment.drawio",                "04  Deployment Diagram"),
    ("05_rbac_ladder.drawio",               "05  RBAC Permission Ladder"),
    ("06_state_machine_router.drawio",      "06  Connectivity Router State Machine"),
    ("07_state_machine_bell.drawio",        "07  Bell Scheduler State Machine"),
    ("08_state_machine_emergency.drawio",   "08  Emergency Override State Machine"),
    ("28_flowchart_router.drawio",          "09  Connectivity Router Flowchart"),
    ("29_flowchart_agent_loop.drawio",      "10  Agent Tool-Calling Loop Flowchart"),
    ("30_flowchart_bell_scheduler.drawio",  "11  Bell Scheduler Flowchart"),
    ("31_flowchart_emergency.drawio",       "12  Emergency Override Flowchart"),
    ("32_flowchart_system_operational.drawio","13  System Operational Flowchart"),
    ("33_flowchart_full_system.drawio",     "14  Full System Flowchart"),
    ("09_iterative_process.drawio",         "15  Iterative Development Process"),
    ("10_package_dependency.drawio",        "16  Package Dependency Diagram"),
    ("11_dfd_level0.drawio",                "17  Data Flow Diagram - Level 0"),
    ("12_dfd_level1.drawio",                "18  Data Flow Diagram - Level 1"),
    ("13_agent_two_phase.drawio",           "19  Agent Two-Phase Tool Loop"),
    ("14_use_case.drawio",                  "20  Use-Case Diagram"),
    ("15_erd.drawio",                       "21  Entity-Relationship Diagram"),
    ("16_database_schema.drawio",           "22  Database Schema"),
    ("17_sequence_diagram.drawio",          "23  Sequence Diagram"),
    ("18_hardware_wiring.drawio",           "24  Hardware Wiring"),
    ("19_chart_display_tradeoff.drawio",    "25  Display Trade-off Analysis"),
    ("20_chart_audio_tradeoff.drawio",      "26  Audio Trade-off Analysis"),
    ("21_chart_llm_matrix.drawio",          "27  LLM Selection Matrix"),
    ("22_chart_gantt.drawio",               "28  Implementation Gantt Chart"),
    ("23_chart_memory_budget.drawio",       "29  Runtime Memory Budget"),
    ("24_chart_functional_tests.drawio",    "30  Functional Test Results"),
    ("25_chart_test_execution.drawio",      "31  Test Execution Results"),
    ("26_chart_performance_log.drawio",     "32  Performance vs Requirement"),
    ("27_chart_tone_envelopes.drawio",      "33  Bell Tone Envelopes"),
]


def fmt(v):
    r = round(v, 2)
    return str(int(r)) if abs(r - round(r)) < 1e-6 else str(r)


def scale_style(style, s):
    if style is None or abs(s - 1.0) < 1e-3:
        return style
    def rep(m):
        return f"{m.group(1)}={fmt(float(m.group(2)) * s)}"
    style = re.sub(r"(fontSize)=(\d+(?:\.\d+)?)", rep, style)
    style = re.sub(r"(strokeWidth)=(\d+(?:\.\d+)?)", rep, style)
    return style


def content_bbox(model):
    xs, ys = [], []
    for g in model.iter("mxGeometry"):
        rel = g.get("relative") == "1"
        x, y = g.get("x"), g.get("y")
        w = float(g.get("width") or 0)
        h = float(g.get("height") or 0)
        if x is not None and y is not None and not rel:
            X, Y = float(x), float(y)
            xs += [X, X + w]
            ys += [Y, Y + h]
    for p in model.iter("mxPoint"):
        if p.get("as") == "offset":
            continue
        if p.get("x") is not None and p.get("y") is not None:
            xs.append(float(p.get("x")))
            ys.append(float(p.get("y")))
    return min(xs), min(ys), max(xs), max(ys)


def transform(model, minx, miny, s, left, top):
    def tx(v):
        return (v - minx) * s + left
    def ty(v):
        return (v - miny) * s + top

    for g in model.iter("mxGeometry"):
        rel = g.get("relative") == "1"
        if not rel:
            if g.get("x") is not None:
                g.set("x", fmt(tx(float(g.get("x")))))
            if g.get("y") is not None:
                g.set("y", fmt(ty(float(g.get("y")))))
        if g.get("width") is not None:
            g.set("width", fmt(float(g.get("width")) * s))
        if g.get("height") is not None:
            g.set("height", fmt(float(g.get("height")) * s))
    for p in model.iter("mxPoint"):
        if p.get("as") == "offset":
            if p.get("x") is not None:
                p.set("x", fmt(float(p.get("x")) * s))
            if p.get("y") is not None:
                p.set("y", fmt(float(p.get("y")) * s))
        else:
            if p.get("x") is not None:
                p.set("x", fmt(tx(float(p.get("x")))))
            if p.get("y") is not None:
                p.set("y", fmt(ty(float(p.get("y")))))
    for c in model.iter("mxCell"):
        st = c.get("style")
        ns = scale_style(st, s)
        if ns is not None and ns != st:
            c.set("style", ns)


def build():
    out = ET.Element("mxfile", host="app.diagrams.net")
    summary = []
    for idx, (fname, pname) in enumerate(FIGURES, 1):
        tree = ET.parse(f"{SRC}/{fname}")
        root = tree.getroot()
        model = root.find(".//mxGraphModel")

        minx, miny, maxx, maxy = content_bbox(model)
        w, h = maxx - minx, maxy - miny
        landscape = w >= h
        PW, PH = (A4_H, A4_W) if landscape else (A4_W, A4_H)
        aw, ah = PW - 2 * MARGIN, PH - 2 * MARGIN

        s = min(aw / w, ah / h) if w and h else 1.0
        s = max(MIN_SCALE, min(s, MAX_SCALE))
        left = (PW - w * s) / 2.0
        top = (PH - h * s) / 2.0

        transform(model, minx, miny, s, left, top)

        model.set("pageWidth", str(PW))
        model.set("pageHeight", str(PH))
        model.set("page", "1")
        model.set("pageScale", "1")
        model.set("math", "0")
        model.set("grid", "0")
        model.set("dx", str(int(PW * 1.3)))
        model.set("dy", str(int(PH * 1.1)))

        diagram = ET.Element("diagram", id=f"fig{idx:02d}", name=pname)
        diagram.append(model)
        out.append(diagram)
        summary.append(f"  {pname:42s} {'landscape' if landscape else 'portrait ':>9} "
                       f"bbox={int(w)}x{int(h)} scale={round(s,2)}")

    xml = ET.tostring(out, encoding="unicode")
    with open("docs/reports/SmartBell_figures_A4_allinone.drawio", "w", encoding="utf-8") as f:
        f.write(xml)
    print("Wrote docs/reports/SmartBell_figures_A4_allinone.drawio")
    print(f"Pages: {len(FIGURES)}")
    print("\n".join(summary))


if __name__ == "__main__":
    build()
