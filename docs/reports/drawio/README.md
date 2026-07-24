# SmartBell — editable diagram sources (draw.io)

These `.drawio` files are the editable sources for the report figures. Open them at
[app.diagrams.net](https://app.diagrams.net) (File → Open) or in the draw.io desktop app /
VS Code extension. All were reconstructed from the actual code (pin maps, role ranks,
router thresholds, DB models, service flows) and use Times New Roman with a consistent
colour palette.

| File | Figure |
|------|--------|
| 01_architecture.drawio | Full system architecture (Pi + external cloud/staff) |
| 02_block_diagram.drawio | System block diagram (software inside Pi, hardware external) |
| 03_component_diagram.drawio | Layered component diagram (client / backend / LLM / drivers / hardware) |
| 04_deployment.drawio | Deployment diagram (processes on the Pi + external nodes) |
| 05_rbac_ladder.drawio | RBAC 5-tier permission ladder |
| 06_state_machine_router.drawio | Connectivity router state machine (2-fail/2-pass hysteresis) |
| 07_state_machine_bell.drawio | Bell scheduler state machine (Idle/Ringing/Cooldown) |
| 08_state_machine_emergency.drawio | Emergency override state machine (IDLE/ACTIVE/COOLDOWN) |
| 09_iterative_process.drawio | Iterative development process model |
| 10_package_dependency.drawio | Package / module dependency diagram |
| 11_dfd_level0.drawio | Data flow diagram — Level 0 (context) |
| 12_dfd_level1.drawio | Data flow diagram — Level 1 |
| 13_agent_two_phase.drawio | Agent two-phase tool-calling loop |
| 14_use_case.drawio | Use-case diagram (actors: teacher, admin, system admin, scheduler) |
| 15_erd.drawio | Entity-relationship diagram of the data model |
| 16_database_schema.drawio | Layered database schema (24 tables by domain) |
| 17_sequence_diagram.drawio | Sequence diagram (bell trigger / emergency flow) |
| 18_hardware_wiring.drawio | Point-to-point hardware wiring (every pin to the Pi GPIO header) |
| 19_chart_display_tradeoff.drawio | Display interface trade-off analysis (grouped bars) |
| 20_chart_audio_tradeoff.drawio | Audio output trade-off analysis (grouped bars) |
| 21_chart_llm_matrix.drawio | LLM selection decision matrix (RdYlGn heatmap) |
| 22_chart_gantt.drawio | Implementation phase Gantt chart |
| 23_chart_memory_budget.drawio | Runtime memory budget on the 8 GB Pi 5 (stacked bar) |
| 24_chart_functional_tests.drawio | Functional acceptance tests per subsystem (all PASS) |
| 25_chart_test_execution.drawio | Test-suite execution results (269/273, 54/54, 323/327) |
| 26_chart_performance_log.drawio | Measured vs required latency, log scale (grouped bars) |
| 27_chart_tone_envelopes.drawio | Schematic ADSR amplitude envelopes of the bell tones |
| 28_flowchart_router.drawio | Connectivity-aware router flowchart (probe hysteresis + request failover) |
| 29_flowchart_agent_loop.drawio | Agentic tool-calling loop flowchart (two-phase, 14-iteration cap) |
| 30_flowchart_bell_scheduler.drawio | Bell scheduler flowchart (schedule build + ring event) |
| 31_flowchart_emergency.drawio | Emergency override flowchart (IDLE/ACTIVE/COOLDOWN, backend + local fallback) |
| 32_flowchart_system_operational.drawio | System operational flowchart (boot to steady-state) |
| 33_flowchart_full_system.drawio | Full system flowchart (end-to-end event lifecycle across all layers) |

The print-ready compilation of every figure (each centred on its own A4 page, correct
orientation, scaled to fit) is generated at `../SmartBell_figures_A4_allinone.drawio` by
`../build_allinone.py`. Re-run that script after editing any source here to rebuild the book.

All 27 figures are now archived here as editable draw.io sources. Open any file at
[app.diagrams.net](https://app.diagrams.net) (File &rarr; Open) or with the draw.io
desktop app / VS Code extension. Charts are drawn as scaled vector shapes (draw.io has no
native chart primitives), so every bar, axis and label can be edited directly.
