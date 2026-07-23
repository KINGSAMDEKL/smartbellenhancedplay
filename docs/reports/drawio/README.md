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

Additional figures (use-case, ERD, database-schema layering, sequence diagram,
point-to-point hardware wiring, and the trade-off / results charts) are provided as
generated PNGs alongside this folder and their draw.io XML is available in the project
chat history; they can be exported here on request.
