#!/usr/bin/env python3
"""Replace the [FIGURE N:...] ASCII fenced blocks in the markdown with
generated image references, and replace the Figure 32 ASCII photo box."""
import re
import sys

MD = "GROUP_13_FINAL_YEAR_REPORT_v5.md"

# Map figure number -> generated PNG filename (without .png)
FIG_MAP = {
    1: "fig01_process_model",
    2: "fig02_block_diagram",
    3: "fig03_architecture",
    4: "fig04_component_layers",
    5: "fig05_flowchart",
    6: "fig06_wiring",
    7: "fig07_usecase",
    8: "fig08_db_layering",
    9: "fig09_er_diagram",
    10: "fig10_agent_loop",
    11: "fig11_rbac_ladder",
    12: "fig12_router_sm",
    13: "fig13_bell_sm",
    14: "fig14_emergency_sm",
    15: "fig15_timeline",
    16: "fig16_llm_matrix",
    17: "fig17_sequence",
    29: "fig29_display_tradeoff",
    30: "fig30_audio_tradeoff",
    31: "fig31_tone_envelopes",
    40: "fig40_memory_budget",
    41: "fig41_functional_tests",
    42: "fig42_performance",
    43: "fig43_test_execution",
    44: "fig44_dfd0",
    45: "fig45_dfd1",
}

with open(MD, encoding="utf-8") as f:
    text = f.read()

# Regex matching a fenced block that begins with ``` then [FIGURE N: ...]
# and continues (non-greedy) until the closing ``` fence.
pattern = re.compile(
    r"```[a-zA-Z]*\n\[FIGURE (\d+):[^\]]*\][\s\S]*?\n```",
    re.MULTILINE,
)

replaced = []
missing = []


def _repl(m):
    num = int(m.group(1))
    if num not in FIG_MAP:
        missing.append(num)
        return m.group(0)
    name = FIG_MAP[num]
    replaced.append(num)
    return f"![](./{name}.png)"


new_text, n = pattern.subn(_repl, text)
print(f"Replaced {n} figure blocks: {sorted(replaced)}")

# Replace the Figure 32 ASCII photo-placeholder box with a clean placeholder line.
box_pattern = re.compile(r"```\n\u2554[\s\S]*?\u255a[^\n]*\n```", re.MULTILINE)
placeholder = (
    "*(Photograph placeholder \u2014 the final assembled prototype in its "
    "enclosure will be inserted here.)*"
)
new_text, nb = box_pattern.subn(placeholder, new_text)
print(f"Replaced {nb} photo-placeholder box(es).")
if missing:
    print(f"WARNING: figures present in md but not mapped: {missing}")

not_found = sorted(set(FIG_MAP) - set(replaced))
if not_found:
    print(f"WARNING: mapped figures not found in md: {not_found}")

with open(MD, "w", encoding="utf-8") as f:
    f.write(new_text)
print("Wrote updated markdown.")
