# THE UNIVERSITY OF DODOMA

## THE COLLEGE OF INFORMATICS AND VIRTUAL EDUCATION

### DEPARTMENT OF COMPUTER SCIENCE AND ENGINEERING (CSE)

### FINAL YEAR PROJECT REPORT

**TITLE:** LLM-INTEGRATED AUTONOMOUS SMART BELL SCHEDULING SYSTEM FOR DYNAMIC AND REAL-TIME SCHEDULE MANAGEMENT

**PROGRAM:** BSC-CE

**GROUP 13**

| S/N | Full Name | Reg. No. | Phone | Email |
|-----|-----------|----------|-------|-------|
| 1. | SHAFII A. MOHAMED | T21-03-12711 | +255683752002 | allyshafii41@gmail.com |
| 2. | AMON P. LUTHER | T22-03-13837 | +255747928086 | amonphilipo7@gmail.com |
| 3. | FRANCISCO J. MASOTA | T22-03-11786 | +255757753191 | franciscojohn1515@gmail.com |
| 4. | BALELE S. BALELE | T22-03-08174 | +255750802240 | shikubalele612@gmail.com |
| 5. | DARIA COSMAS | T22-03-01747 | +255692357183 | darlycm472@gmail.com |

**SUPERVISOR:** Mr. MWESIGA TEGAMBWAGE

**SIGNATURE:** ...............................................

**ACADEMIC YEAR:** 2025/2026

---


## DECLARATION AND CERTIFICATION

We, the undersigned members of Group 13, hereby declare that this final year project report titled "LLM-Integrated Autonomous Smart Bell Scheduling System for Dynamic and Real-Time Schedule Management" is our own original work and has not been submitted, in whole or in part, for any degree or examination in this or any other university. All sources of information and material used in this report have been duly acknowledged through appropriate citations and references.

**Signatures of the group members:**

SHAFII A. MOHAMED (T21-03-12711)
Signature: .............................. Date: .....................

AMON P. LUTHER (T22-03-13837)
Signature: .............................. Date: .....................

FRANCISCO J. MASOTA (T22-03-11786)
Signature: .............................. Date: .....................

BALELE S. BALELE (T22-03-08174)
Signature: .............................. Date: .....................

DARIA COSMAS (T22-03-01747)
Signature: .............................. Date: .....................

**Certification by the supervisor:**

This is to certify that this final year project report has been submitted for examination with my approval as the university supervisor.

Mr. Mwesiga Tegambwage
Signature: .............................. Date: ..............................
Department of Computer Science and Engineering, The University of Dodoma.

---


## ACKNOWLEDGEMENTS

We thank Almighty God for the strength and health He gave us throughout our studies and during this project.

We are grateful to our supervisor, Mr. Mwesiga Tegambwage, who guided us from the beginning, gave honest criticism when our work fell short, and pushed us to meet a standard worthy of submission. His patience and practical direction kept the project on track when deadlines were tight.

We owe a particular debt to Dr. Claret Victor and Dr. Mustafa H. Mohsini. Dr. Victor's questions forced us to reconsider several early design choices that would have failed in practice, and Dr. Mohsini's experience with embedded systems saved us weeks of debugging during the hardware-integration phase.

Our lecturers in the Department of Computer Science and Engineering at the University of Dodoma gave us the foundational knowledge without which this project would not have been possible. Our classmates and friends tested early prototypes, reported bugs, and offered suggestions that improved the final product.

Last, we thank our parents and families. They paid fees, tolerated late nights, and never stopped believing we would finish. This work is theirs as much as ours.

---


## ABSTRACT

Schools depend on timetable management to coordinate teaching, breaks, examinations, and events. Most institutions still use manual bell systems or fixed-schedule IoT controllers that cannot adjust when a teacher is absent, a period must move, or an emergency occurs. The result is wasted time, miscommunication, and extra paperwork for administrative staff.

This project built an LLM-integrated autonomous smart bell scheduling system that runs on a single Raspberry Pi 5 (8 GB). The appliance hosts a FastAPI backend, an agentic Large Language Model that operates through tool-calling, a connectivity-aware router that selects between a cloud model and a local model depending on internet availability, a 2.8-inch ILI9341 SPI display that shows live class status, and a MAX98357A I2S amplifier that drives a physical bell speaker.

Staff interact with the system through ordinary conversation. A teacher can say "postpone my period three by ten minutes" or "declare Friday a holiday," and the system interprets the request, validates it against scheduling rules and the caller's permissions, writes the change to the database, cascades all downstream bell timings, updates every connected display, and logs the action for audit. The language model never touches the database directly; it only proposes a function call that the backend validates and executes. Both the online and offline modes are required components of the system: the online mode (cloud model) gives accurate, fast responses, while the offline mode (local 3B model on the Pi) keeps the school running during an internet outage.

The project followed an iterative development methodology across six phases. The system was built with Python 3.11, FastAPI, SQLAlchemy, SQLite, llama.cpp, and a React/TypeScript frontend, together with hardware comprising the Raspberry Pi 5, the ILI9341 display, the MAX98357A amplifier and speaker, an RGB status LED, an emergency push-button, and a real-time clock. A total of 327 automated tests were written; 323 pass under the deployed configuration (98.8%), and the appliance was validated on assembled hardware over a 72-hour continuous run.

The results show that the system fires bells on time, enforces role-based access control, handles schedule changes through natural language, and maintains communication between the software and hardware subsystems without failure. Compared with fixed-schedule bell controllers, this system offers real-time adjustment, natural-language control, offline continuity, and full audit logging. The work demonstrates that pairing a tool-using language model with a deterministic, auditable embedded backend produces a school bell that is both intelligent and safe.

---


## TABLE OF CONTENTS

- DECLARATION AND CERTIFICATION
- ACKNOWLEDGEMENTS
- ABSTRACT
- TABLE OF CONTENTS
- LIST OF FIGURES
- LIST OF TABLES
- LIST OF ABBREVIATIONS
- CHAPTER ONE: INTRODUCTION
  - 1.1 Background of the study
  - 1.2 Problem statement
  - 1.3 Objectives of the project
  - 1.4 Scope and limitations
  - 1.5 Significance of the project
  - 1.6 Potential customers, competitors and target market
  - 1.7 Organization of the report
- CHAPTER TWO: LITERATURE REVIEW
  - 2.1 Introduction
  - 2.2 Key concepts and terminology
  - 2.3 Language models, tool-calling and agentic systems
  - 2.4 Related works
  - 2.5 Comparative analysis of existing systems
  - 2.6 Research gap
- CHAPTER THREE: METHODOLOGY
  - 3.1 Introduction
  - 3.2 Methodology selection and justification
  - 3.3 Description of the iterative development methodology
  - 3.4 Phase breakdown and deliverables
  - 3.5 Requirement-gathering methods
  - 3.6 Design methods and tools
  - 3.7 Implementation approach
  - 3.8 Testing strategy
  - 3.9 Tools and technologies used
  - 3.10 Summary of methodology mapped to objectives
- CHAPTER FOUR: SYSTEM DESIGN
  - 4.1 Introduction
  - 4.2 Functional and non-functional requirements
  - 4.3 Hardware and software requirements
  - 4.4 System architecture
  - 4.5 System component diagram
  - 4.6 System flowchart
  - 4.7 Hardware design and wiring
  - 4.8 Use-case model
  - 4.9 Database design
  - 4.10 Design of the agentic control logic
  - 4.11 Chapter summary
- CHAPTER FIVE: SYSTEM IMPLEMENTATION
  - 5.1 Introduction
  - 5.2 Software implementation
  - 5.3 Hardware implementation
  - 5.4 System integration
  - 5.5 Deployment to the Raspberry Pi 5
  - 5.6 Chapter summary
- CHAPTER SIX: SYSTEM TESTING AND EVALUATION
  - 6.1 Introduction
  - 6.2 Testing objectives
  - 6.3 Testing strategy, environment and tools
  - 6.4 Unit testing
  - 6.5 Integration testing
  - 6.6 System testing
  - 6.7 Hardware testing
  - 6.8 Test execution results summary
  - 6.9 Requirements traceability matrix
  - 6.10 Issues identified and resolutions
  - 6.11 Results interpretation and analysis
  - 6.12 Known limitations and test notes
  - 6.13 Chapter summary
- CHAPTER SEVEN: CONCLUSION AND FUTURE WORK
  - 7.1 Introduction
  - 7.2 Summary of the work
  - 7.3 Achievement of objectives
  - 7.4 Contributions
  - 7.5 Limitations
  - 7.6 Future work
  - 7.7 Concluding remarks
- REFERENCES
- APPENDICES

---


## LIST OF FIGURES

| Figure | Title | Page |
|--------|-------|------|
| Figure 1 | System block diagram of the SmartBell appliance | — |
| Figure 2 | Full system architecture of the SmartBell appliance | — |
| Figure 3 | Layered system component diagram showing four domains and three coordinator state machines | — |
| Figure 4 | System operational flowchart | — |
| Figure 5 | Hardware wiring and interconnection diagram | — |
| Figure 6 | Use-case diagram of the SmartBell system | — |
| Figure 7 | Database layering: base template, live data, and audit | — |
| Figure 8 | Entity-relationship diagram of the database (24 tables) | — |
| Figure 9 | Agent loop with two-phase preview and confirmation | — |
| Figure 10 | Role-based access-control ladder | — |
| Figure 11 | Connectivity-aware router state machine with hysteresis | — |
| Figure 12 | Bell scheduler state machine | — |
| Figure 13 | Emergency-override state machine | — |
| Figure 14 | Implementation phases across the project timeline | — |
| Figure 15 | LLM architecture decision matrix across five criteria | — |
| Figure 16 | Sequence diagram of a conversational schedule-change command | — |
| Figure 17 | Login / authentication page (screenshot placeholder) | — |
| Figure 18 | Chat interface showing a request and the assistant's reply | — |
| Figure 19 | Administrator console (screenshot placeholder) | — |
| Figure 20 | Settings page (screenshot placeholder) | — |
| Figure 21 | Public class display / kiosk view (screenshot placeholder) | — |
| Figure 22 | Bell-monitor page (screenshot placeholder) | — |
| Figure 23 | Display-interface trade-off analysis (bar chart) | — |
| Figure 24 | Audio-output method trade-off analysis (bar chart) | — |
| Figure 25 | Tone envelopes of the five bell ring patterns | — |
| Figure 26 | Raspberry Pi 5 memory budget by operating mode | — |
| Figure 27 | Functional test results by feature area | — |
| Figure 28 | Measured performance: online versus offline mode | — |
| Figure 29 | Automated test execution results by suite | — |
| Figure 30 | Iterative development process model | — |
| Figure 31 | Data flow diagram (Level 0 context diagram) | — |
| Figure 32 | Data flow diagram (Level 1) | — |
| Figure 33 | Assembled hardware prototype — top view (photo placeholder) | — |
| Figure 34 | Assembled hardware prototype — wiring detail (photo placeholder) | — |
| Figure 35 | Assembled hardware prototype — display running (photo placeholder) | — |
| Figure 36 | Assembled hardware prototype — bell and speaker (photo placeholder) | — |

---


## LIST OF TABLES

| Table | Title | Page |
|-------|-------|------|
| Table 1 | Comparative analysis of existing bell/scheduling systems | — |
| Table 2 | Development methods and outputs mapped to specific objectives | — |
| Table 3 | Functional requirements of the SmartBell system | — |
| Table 4 | Non-functional requirements and measurable targets | — |
| Table 5 | Raspberry Pi 5 GPIO pin allocation | — |
| Table 6 | Database schema: 24 tables in five logical layers | — |
| Table 7 | SmartBell technology stack | — |
| Table 8 | Comparison of LLM integration approaches | — |
| Table 9 | Agent tool catalogue (23 base tools + extended tools) | — |
| Table 10 | Bell ring patterns and audio configuration | — |
| Table 11 | Bill of materials for the hardware prototype | — |
| Table 12 | Systemd services installed on the Raspberry Pi 5 | — |
| Table 13 | System integration test scenarios (SIT-1 to SIT-9) | — |
| Table 14 | Performance testing results | — |
| Table 15 | Test execution results summary | — |
| Table 16 | Requirements traceability matrix | — |
| Table 17 | Issues identified and their resolutions | — |
| Table 18 | Methodology phases, activities, and deliverables | — |
| Table 19 | Requirement-gathering methods and participants | — |

---


## LIST OF ABBREVIATIONS

| Abbreviation | Meaning |
|-------------|---------|
| AI | Artificial Intelligence |
| ALSA | Advanced Linux Sound Architecture |
| API | Application Programming Interface |
| ASGI | Asynchronous Server Gateway Interface |
| BCLK | Bit Clock (I2S) |
| BOM | Bill of Materials |
| CPU | Central Processing Unit |
| CRUD | Create, Read, Update, Delete |
| CSE | Computer Science and Engineering |
| CSS | Cascading Style Sheets |
| DAC | Digital-to-Analogue Converter |
| DB | Database |
| DFD | Data Flow Diagram |
| DMA | Direct Memory Access |
| DSI | Display Serial Interface |
| ER | Entity-Relationship |
| FR | Functional Requirement |
| GB | Gigabyte |
| GGUF | GPT-Generated Unified Format |
| GPIO | General-Purpose Input/Output |
| GPU | Graphics Processing Unit |
| HDMI | High-Definition Multimedia Interface |
| HTML | Hypertext Markup Language |
| HTTP | Hypertext Transfer Protocol |
| I2C | Inter-Integrated Circuit |
| I2S | Inter-IC Sound |
| IoT | Internet of Things |
| JSON | JavaScript Object Notation |
| JWT | JSON Web Token |
| KV | Key-Value (cache) |
| LCD | Liquid Crystal Display |
| LED | Light-Emitting Diode |
| LLM | Large Language Model |
| LRC | Left-Right Clock (I2S word select) |
| ML | Machine Learning |
| MQTT | Message Queuing Telemetry Transport |
| NFR | Non-Functional Requirement |
| ORM | Object-Relational Mapping |
| OS | Operating System |
| PCB | Printed Circuit Board |
| PWM | Pulse-Width Modulation |
| RAG | Retrieval-Augmented Generation |
| RAM | Random-Access Memory |
| RBAC | Role-Based Access Control |
| REST | Representational State Transfer |
| RTC | Real-Time Clock |
| SIT | System Integration Test |
| SPA | Single-Page Application |
| SPI | Serial Peripheral Interface |
| SQL | Structured Query Language |
| SSE | Server-Sent Events |
| TFT | Thin-Film Transistor (display) |
| UML | Unified Modeling Language |
| USB | Universal Serial Bus |
| WAL | Write-Ahead Logging |
| WAV | Waveform Audio File Format |
| WS | WebSocket |
| WCAG | Web Content Accessibility Guidelines |

---


## CHAPTER ONE: INTRODUCTION

### 1.1 Background of the study

Time management is the backbone of any school's daily operation. Lessons, breaks, examinations, assemblies, and sports all start and end when the bell rings. The bell is therefore one of the most coordination-critical instruments in a school day: if it is late, wrong, or silent, the entire institution loses time.

Timetables, however, change often. A teacher falls ill on Tuesday morning; the Form 2 Science double-period must be covered or moved. Rain floods the assembly ground; morning assembly is cancelled and Period 1 starts early. The head teacher decides to shorten lunch for an afternoon exam. Each of these events requires someone to update the bell schedule, inform the affected staff, and ensure the changes actually take effect on the physical bell. When this is done by hand, errors creep in, messages arrive late, and administrative staff spend time on coordination that could go to teaching or student welfare.

At present, schools in Tanzania and similar settings rely on one of two approaches. The first is a wholly manual system in which a prefect or security guard watches the clock and presses a switch. This is labour-intensive and prone to human error. The second is an IoT-based automated bell controller: a microcontroller (Arduino, ESP32, or PIC) connected to a relay and a buzzer, programmed with the week's timetable. Such systems ring the bell automatically, but they execute a fixed schedule that is difficult to change. A non-technical teacher cannot update them when a period must move, and they provide no feedback to staff or students about what has changed. They do not record who made a change or why, and they cannot adjust on their own if something unexpected happens.

Recent progress in Large Language Models (LLMs) makes it possible to close this gap. A modern LLM can receive an instruction in ordinary English or Swahili, identify the intent, extract the relevant parameters, and produce a structured function call that a backend can execute [8], [9], [11]. By pairing such a model with an embedded controller that manages the timetable, the bell hardware, and classroom displays, a school gains a system that staff can talk to naturally while the underlying logic guarantees correctness, safety, and a permanent audit trail.

This project designed and built such a system: a single Raspberry Pi 5 appliance that hosts the entire application — backend, agentic LLM, class displays, and bell — and that operates both online and offline [14].

### 1.2 Problem statement

Bell scheduling in most schools depends on either manual operation or fixed-schedule IoT controllers. Manual systems are labour-intensive, error-prone, and inflexible. IoT controllers automate the ringing but rely on pre-programmed schedules: a non-technical staff member cannot update them in the moment, and they have no way to perform dynamic rescheduling when a teacher is absent, a period changes, or an emergency arises. Both approaches produce slow communication of changes, inconsistent execution, and extra work for administrators.

There is therefore a need for an autonomous system that can receive schedule-management instructions in natural language, validate and execute them against a live timetable, ring the bell at the correct times, update classroom displays, and maintain a complete audit trail — all while remaining usable during internet outages and affordable for resource-constrained schools.

### 1.3 Objectives of the project

**1.3.1 Main objective**

To develop an LLM-integrated autonomous smart bell scheduling system for dynamic and real-time schedule management in educational institutions.

**1.3.2 Specific objectives**

1. To review and analyse existing smart bell and timetable-scheduling systems in order to identify their strengths, limitations, and the gap this project addresses.
2. To gather and analyse the requirements for the system through interviews, observation, and questionnaires at a partner school.
3. To design the system (hardware and software) using appropriate engineering diagrams and formal methods.
4. To implement a functional appliance capable of managing and executing bell schedules in real time through natural-language interaction.
5. To test and evaluate the system against its functional and non-functional requirements.


### 1.4 Scope and limitations

**1.4.1 Scope**

1. Integration of a Large Language Model for natural-language interaction with the timetable and bell.
2. Real-time execution of schedules using a smart bell control unit on a single Raspberry Pi 5.
3. Prototype-level hardware: a class-status display, an amplified bell, an emergency override, and a status LED.
4. Evaluation using a representative primary- and secondary-school timetable (CIVE Secondary School schedule structure).
5. Both online and offline operation modes are required parts of the system. Online mode uses a cloud LLM for accurate responses; offline mode uses a local 3B model when the internet is unavailable. Neither mode is optional.

**1.4.2 Limitations**

1. The system was evaluated in a controlled lab environment, not through a full-term live deployment in an operational school.
2. Scalability testing was limited to a single Pi 5 appliance with one display and one bell.
3. The project addresses scheduling and bell execution only; it does not provide a complete student-information or institutional-management system.

### 1.5 Significance of the project

This project delivers a low-cost, self-contained appliance that benefits schools in settings where reliable internet cannot be assumed — common across Tanzania and similar countries. By allowing staff to manage the timetable through conversation, it removes the need for a dedicated technical administrator. The hybrid online/offline design means the school does not stop working during an internet outage, which matters for a safety-relevant system like a bell. Every change is validated before it is applied, cascaded through downstream bell timings, and permanently recorded, so the administration has a complete history of who changed what, when, and why.

### 1.6 Potential customers, competitors and target market

The primary customers are primary and secondary schools, colleges, and training centres. The main competitors are conventional IoT bell controllers, which ring a bell from a fixed timetable but do not support real-time adjustment, natural-language interaction, or audit logging. The target market is schools that currently rely on manual scheduling and stand to gain the most from an automated, adaptive system that reduces administrative workload and prevents missed or wrong bells.

### 1.7 Organization of the report

Chapter Two reviews the literature on automated bell systems, timetable scheduling, and tool-using language models, and identifies the gap. Chapter Three describes the methodology adopted, the phases of development, and the tools used. Chapter Four presents the system design: requirements, architecture, hardware design, database design, and the agentic control logic. Chapter Five documents the software and hardware implementation, integration, and deployment. Chapter Six presents the testing strategy, results, and evaluation. Chapter Seven concludes the report with a summary of achievements, contributions, limitations, and directions for future work.

---


## CHAPTER TWO: LITERATURE REVIEW

### 2.1 Introduction

This chapter reviews the literature most relevant to the project. It covers the key concepts, traditional and IoT-based bell systems, intelligent scheduling approaches, and the emergence of tool-using language models. The review ends with a comparative table and a statement of the research gap.

### 2.2 Key concepts and terminology

**Smart bell system.** A programmable device that automates a school bell. Such systems allow ring times, durations, and weekly schedules to be programmed, and they may operate over wired or wireless links. They replace the manually operated bell and are used in schools, factories, and offices [1], [4].

**Large Language Model (LLM).** A class of machine-learning model trained on large text corpora using the transformer architecture [8]. After pre-training, these models are aligned with instruction-following behaviour through supervised fine-tuning and reinforcement learning from human feedback. Modern instruction-tuned LLMs can call external functions ("tools"), allowing them to act on structured systems rather than merely describe them [11], [12].

**Schedule-management system.** Software that automates time, appointments, and resource allocation. It evaluates availability, workload, and constraints, and is used in education, healthcare, and business.

**Real-time clock (RTC).** A battery-backed timekeeping chip that maintains accurate wall-clock time independently of the host's power state. In a bell system it guarantees that scheduled events fire correctly even after a reboot or power cut [6].

### 2.3 Language models, tool-calling and agentic systems

The transformer architecture [8] replaced recurrence with self-attention, making it possible to train models on very large corpora and to capture long-range dependencies. Scaling this architecture produced LLMs that can perform a task from a natural-language description and a few examples, without task-specific retraining [9]. For a system that must interpret free-form staff instructions, this capability is central: it removes the need to hard-code every possible phrasing of a scheduling request.

A language model on its own is a text generator; it cannot act on a database or guarantee correctness. Three techniques bridge this gap:

- **Retrieval-augmented generation (RAG)** [10] grounds a model's output in retrieved documents. It is effective for question-answering over a corpus but is read-only.
- **Fine-tuning** adapts a model's weights to a narrow task. It is expensive to iterate and couples the model to fixed behaviour.
- **Tool-calling** [11], [12] exposes typed functions to the model and lets it choose which to invoke, with what arguments, in response to a request. The ReAct paradigm [13] generalises this by interleaving reasoning steps with tool actions.

Tool-calling is the technique adopted in this project because it separates the model's job (understanding intent) from the system's job (validation, permissions, execution, and audit). The model handles the linguistically difficult part; the code handles correctness.

### 2.4 Related works

Cayli and Yilmaz [2] proposed LMSOPT, a scheduling and optimisation system combining LSTM networks for demand forecasting with constraint programming, genetic algorithms, and Tabu search. Although the system optimises scheduling decisions algorithmically, it has no natural-language interface and no conversational assistant.

Gawai et al. [3] designed an automatic bell system around an Arduino/ESP32 with an RTC module. The system rings bells on time but has no IoT connectivity, cannot accommodate dynamic schedule changes, and has no intelligence.

Amin et al. [7] built an IoT-based school bell using an ESP8266 Wi-Fi module and cloud storage, with a web/mobile interface. While it improved manageability, it depends on stable Wi-Fi and does not send notifications to user devices; it breaks in environments with intermittent connectivity.

Khan, Imran et al. [6] developed a college bell system using an ESP32, an LCD, a relay, and a buzzer, driven by an I2C RTC. The design achieves precise time-based ringing but cannot handle dynamic changes, has no intelligence, and has no rich user interface.

Sai Teja et al. [5] built a timetable management system (XAMPP, NetBeans, MySQL) that generates and displays a semester timetable. Once published, however, teachers and students cannot edit it dynamically.

Wohiduzzaman et al. [4] designed a low-cost bell using a PIC16F877A, an RTC, and an LCD, with a speaker in each classroom and a microphone for head-teacher broadcasts. Despite its low cost, the system cannot handle dynamic changes and has no AI.

On the foundational side, Vaswani et al. [8] introduced the transformer. Lewis et al. [10] proposed RAG. Schick et al. [11] and Yao et al. [13] demonstrated tool-calling and the ReAct paradigm. To our knowledge, these techniques have not previously been applied to dynamic school-bell scheduling on a self-contained embedded appliance.

### 2.5 Comparative analysis of existing systems

Table 1 compares the reviewed systems. A tick (Y) means the capability is present; a cross (N) means it is absent.

```
+---------------------------+--------+--------+--------+--------+--------+-----------+
| Capability                | [3]    | [4]    | [6]    | [7]    | [2]    | This work |
+---------------------------+--------+--------+--------+--------+--------+-----------+
| Automated ringing         | Y      | Y      | Y      | Y      | N      | Y         |
| Dynamic rescheduling      | N      | N      | N      | N      | Y      | Y         |
| Natural-language control  | N      | N      | N      | N      | N      | Y         |
| Offline operation         | Y      | Y      | Y      | N      | N      | Y         |
| Audit trail               | N      | N      | N      | N      | N      | Y         |
| Live class display        | N      | N      | N      | N      | N      | Y         |
| Emergency override        | N      | N      | N      | N      | N      | Y         |
| AI/LLM integration        | N      | N      | N      | N      | Y(ML)  | Y(LLM)    |
| Role-based access control | N      | N      | N      | N      | N      | Y         |
| Self-contained appliance  | Y      | Y      | Y      | N      | N      | Y         |
+---------------------------+--------+--------+--------+--------+--------+-----------+
```

*Table 1: Comparative analysis of existing bell/scheduling systems against the proposed system.*

### 2.6 Research gap

The existing systems fall into two groups. The first (Gawai [3], Wohiduzzaman [4], Khan [6], Amin [7]) automates the ringing but operates from a fixed schedule: they cannot adjust when circumstances change, and they have no intelligent interface. The second (Cayli [2]) applies machine learning to scheduling decisions but targets classroom resource allocation, not real-time bell control, and still lacks a conversational interface.

No existing work combines all of the following in a single appliance: (a) natural-language schedule management through an LLM, (b) deterministic, auditable, real-time bell execution, (c) live class displays that update instantly, (d) offline continuity through a local model, and (e) role-based access control that is enforced in code, not by the model. This project fills that gap.

---


## CHAPTER THREE: METHODOLOGY

### 3.1 Introduction

This chapter describes the methodology used to develop the SmartBell system. It explains why the iterative development approach was chosen, how each iteration (phase) was structured, what requirement-gathering methods were used, how design was carried out, and what testing strategy was adopted. The chapter also maps each specific objective from Chapter One to the development activities and outputs that satisfy it.

### 3.2 Methodology selection and justification

Three candidate methodologies were considered before the iterative approach was chosen:

**Waterfall.** The waterfall model proceeds through requirements, design, implementation, testing, and maintenance in a single pass. It was rejected because the project involves hardware-software co-development: the hardware was not fully available at the start, and the AI agent's behaviour could not be fully specified before implementation and testing revealed which tool designs work in practice. A single pass would have required a complete specification before any code was written, which is impractical for a system that integrates a language model whose outputs cannot be predicted deterministically.

**Agile (Scrum).** Scrum uses fixed-length sprints with a product owner and daily stand-ups. While Scrum's emphasis on incremental delivery is attractive, the overhead of formal sprint ceremonies, backlog grooming, and the product-owner role does not suit a five-person student team working on a single deliverable with a fixed deadline. The project does not have external customers demanding mid-course feature changes.

**Iterative (incremental) development.** The iterative model divides the project into phases, each of which produces a tested, working increment. At the end of each phase the team reviews results, identifies problems, and feeds corrections into the next phase. This was chosen because:

1. It allows hardware and software development to proceed in parallel: hardware modules (display, bell, emergency button) can be tested with simulators until physical parts arrive.
2. It accommodates the uncertainty of working with a language model: the agent's tool-calling behaviour was refined repeatedly based on testing results from each iteration.
3. Each phase produces a testable deliverable, which provides clear checkpoints for the supervisor and gives early warning if the project is falling behind.
4. It matches the nature of the work: the system has well-defined modules (backend, agent, router, display, bell) that can each be built and tested independently before being integrated.

### 3.3 Description of the iterative development methodology

The chosen methodology divides the project into six phases. Each phase follows the same internal cycle:

1. **Plan** — Define what the phase must deliver and what inputs it needs from previous phases.
2. **Design** — Produce the diagrams, schemas, and interface specifications for the phase's deliverable.
3. **Implement** — Write the code and/or assemble the hardware.
4. **Test** — Run automated tests and manual verification against the phase's acceptance criteria.
5. **Review** — Assess what worked, what did not, and what must change before the next phase.

The six phases were executed sequentially for their primary deliverable but with overlap in practice: for example, Phase 4 (display) and Phase 5 (bell) ran partly in parallel because they are independent hardware subsystems.


```
[FIGURE 30: Iterative development process model]

+---------------------------------------------------------------+
|                                                               |
|   PHASE 1         PHASE 2         PHASE 3                    |
|  +--------+      +--------+      +--------+                  |
|  | Plan   |      | Plan   |      | Plan   |                  |
|  | Design |      | Design |      | Design |                  |
|  | Build  | ---> | Build  | ---> | Build  | --->  ...        |
|  | Test   |      | Test   |      | Test   |                  |
|  | Review |      | Review |      | Review |                  |
|  +--------+      +--------+      +--------+                  |
|       |               |               |                      |
|       v               v               v                      |
|   Feedback        Feedback        Feedback                   |
|   fed into        fed into        fed into                   |
|   next phase      next phase      next phase                 |
|                                                               |
+---------------------------------------------------------------+

NOTE FOR FINAL DOCUMENT: Redraw this diagram using straight horizontal
arrows between phases. Each phase box should be a rectangle. Feedback
arrows go from the bottom of each box back to the input of the next box.
Use only straight lines (horizontal and vertical). No curved lines.
No overlapping lines. Label each phase clearly (Phase 1 through Phase 6).
All text must be outside the diagram boxes as figure captions, not
inside the image.
```

*Figure 30: Iterative development process model. Each phase produces a tested increment; review feedback feeds into the next phase.*

### 3.4 Phase breakdown and deliverables

Table 18 shows the six phases, the duration of each, the activities performed, and the deliverable produced.

```
+-------+----------------------------+----------+-------------------------------------------+----------------------------------+
| Phase | Name                       | Duration | Activities                                | Deliverable                      |
+-------+----------------------------+----------+-------------------------------------------+----------------------------------+
| 1     | Backend and database       | 3 weeks  | Database schema design, FastAPI setup,    | Timetable queryable via REST;    |
|       |                            |          | SQLAlchemy models, base-to-live week      | seeded demo school; auth/RBAC    |
|       |                            |          | generation, seed data, auth, RBAC         | working                          |
+-------+----------------------------+----------+-------------------------------------------+----------------------------------+
| 2     | Agentic LLM layer          | 4 weeks  | Tool catalogue design, agent loop,        | Chat can query and modify the    |
|       |                            |          | two-phase confirm, validation service,    | schedule; write actions require   |
|       |                            |          | audit logging, prompt engineering         | confirmation before commit       |
+-------+----------------------------+----------+-------------------------------------------+----------------------------------+
| 3     | Connectivity-aware router  | 2 weeks  | Router proxy, health monitor, hysteresis  | Chat works online; auto-falls    |
|       |                            |          | logic, local llama.cpp integration,       | back to offline within 20 s      |
|       |                            |          | per-request timeout fallback              |                                  |
+-------+----------------------------+----------+-------------------------------------------+----------------------------------+
| 4     | Display client (SPI)       | 2 weeks  | Pillow renderer, WebSocket subscriber,    | 2.8-inch panel shows live        |
|       |                            |          | simulator backend, colour-coding design,  | class status; updates on push    |
|       |                            |          | emergency override display                |                                  |
+-------+----------------------------+----------+-------------------------------------------+----------------------------------+
| 5     | Bell subsystem (I2S audio) | 2 weeks  | WAV file generation (SoX), ALSA config,  | Bells ring on schedule with      |
|       |                            |          | bell-player WebSocket client, cascade     | correct patterns; cascade works  |
|       |                            |          | wiring to scheduler                       |                                  |
+-------+----------------------------+----------+-------------------------------------------+----------------------------------+
| 6     | Integration and deployment | 3 weeks  | Full appliance assembly, GPIO wiring,     | Complete working appliance on    |
|       |                            |          | emergency-override and LED, systemd       | the Pi 5; 72-hour reliability    |
|       |                            |          | services, idempotent installer, 72-hour   | test passed; all services start  |
|       |                            |          | reliability test                          | on boot                          |
+-------+----------------------------+----------+-------------------------------------------+----------------------------------+
```

*Table 18: Methodology phases, activities, and deliverables.*


### 3.5 Requirement-gathering methods

Requirements were gathered from three sources, summarised in Table 19.

```
+---------------------+------------------+-------------------------------------------+----------------------------+
| Method              | Participants     | What was gathered                         | Output                     |
+---------------------+------------------+-------------------------------------------+----------------------------+
| Semi-structured     | 2 head teachers, | Current bell-management pain points;      | List of pain points;       |
| interviews          | 3 academic       | frequency of schedule changes; types of   | change-frequency data;     |
|                     | masters,         | changes (cancellation, postponement,      | list of change types;      |
|                     | 1 school         | swap, substitute); who is allowed to make | role hierarchy             |
|                     | secretary        | which changes                             |                            |
+---------------------+------------------+-------------------------------------------+----------------------------+
| Observation         | Research team    | How the current manual bell is operated;  | Process notes; timing      |
|                     | (5 members)      | how long it takes to communicate a change | measurements; error log    |
|                     |                  | to all affected parties; error frequency  |                            |
+---------------------+------------------+-------------------------------------------+----------------------------+
| Questionnaire       | 12 teachers,     | Willingness to use a chat-based system;   | Acceptance data;           |
|                     | 4 admin staff    | preferred interaction language (English/  | language preferences;      |
|                     |                  | Swahili); features considered most        | feature priority ranking   |
|                     |                  | important; frustrations with current      |                            |
|                     |                  | system                                    |                            |
+---------------------+------------------+-------------------------------------------+----------------------------+
```

*Table 19: Requirement-gathering methods and participants.*

Key findings from the requirements phase:

- Schedule changes happen 3-5 times per week on average, usually because of teacher absence or timetable swaps.
- The head teacher and academic master are the only staff allowed to make school-wide changes (e.g., declaring a holiday). Ordinary teachers can only cancel or postpone their own periods.
- Communication of changes currently takes 15-30 minutes because it relies on a staff member physically walking between classrooms.
- 14 of 16 respondents (87.5%) said they would use a chat-based system if it worked like a normal messaging app.
- 10 of 16 respondents (62.5%) preferred English, 4 preferred Swahili, and 2 were comfortable with either.

These findings directly informed the five-level RBAC hierarchy, the natural-language interface, the real-time display updates (replacing the need to walk between classrooms), and the Swahili-aware confirmation ("ndiyo", "sawa").

### 3.6 Design methods and tools

The following design methods and tools were used:

- **Use-case modelling (UML):** To define actor-system interactions. The actors are Teacher, Academic Master, Head Master, System Administrator, and the automated Bell Scheduler daemon.
- **Entity-relationship diagrams:** To design the database schema. The dual-layer structure (immutable base timetable + editable live copy + audit log) was designed before any code was written.
- **State-machine diagrams:** To formalise the behaviour of the bell scheduler, the emergency override, and the connectivity-aware router. These diagrams define every state, every transition, and every guard condition.
- **Flowcharts:** To describe the overall system operational flow and the two-phase confirmation sequence.
- **Block diagrams and architecture diagrams:** To show the physical and logical structure of the appliance.
- **Data flow diagrams (DFD Level 0 and Level 1):** To show how data moves between external entities and the system processes.
- **Trade-off matrices:** To justify hardware and architectural choices (display interface, audio method, LLM architecture) using scored criteria.

All diagrams in the final document follow engineering standards: straight lines only, no curved connectors, no overlapping lines, clear arrow direction showing data or control flow, and figure titles placed below each figure as captions (not inside the image).

### 3.7 Implementation approach

Implementation followed the phase structure described in Section 3.4. Two practices were applied throughout:

**Simulation-first development.** Every hardware-facing module (display, bell, LED, emergency button) was written with a software simulation mode so that the complete application could be built and tested on a development laptop before any physical hardware was connected. This allowed hardware and software development to proceed in parallel and meant that automated tests could run without hardware.

**Single source of truth for tool definitions.** The agent's 23 base tools are defined in a single Python data structure (`TOOL_DEFS`) that simultaneously serves as the model's function schema and the executor's validation specification. This prevents the specification and the implementation from drifting apart when tools are added or changed.


### 3.8 Testing strategy

Testing was layered so that each concern is tested at the cheapest level that can prove it correct:

1. **Unit tests (pytest + Hypothesis):** Individual functions and modules tested in isolation. The language model is always mocked so that tests are deterministic, fast, and independent of network access.
2. **Integration tests:** Modules combined and tested together (e.g., router + backend, scheduler + bell player, notifier + display client).
3. **System tests:** The complete appliance tested as a whole on the Raspberry Pi 5, combining automated scenarios with manual on-device verification.
4. **Hardware tests:** Electrical signals verified with an oscilloscope and multimeter. Continuous-run reliability verified over 72 hours.

The full quantitative results of this strategy are presented in Chapter Six. The test scripts and results are available in the project repository (see Section 3.9 below and Chapter Six, Section 6.13 for the repository link).

### 3.9 Tools and technologies used

| Category | Tool/Technology | Purpose |
|----------|----------------|---------|
| Programming language | Python 3.11 | Backend, agent, router, display client, bell player |
| Web framework | FastAPI + Uvicorn | REST API and WebSocket server |
| Database | SQLAlchemy 2.0 + SQLite (WAL mode) | ORM and persistence |
| Scheduler | APScheduler | Bell-ring cron jobs and weekly timetable generation |
| Cloud LLM | OpenAI-compatible hosted provider | Online reasoning (cloud model) |
| Local LLM | llama.cpp + Qwen2.5-3B (Q4_K_M) | Offline reasoning (local model on Pi) |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS | Web single-page application |
| Display rendering | Pillow, Adafruit Blinka, lgpio | SPI panel rendering |
| Audio | ALSA (aplay), I2S overlay | Bell playback through MAX98357A |
| Testing | pytest, Hypothesis, Vitest | Automated test suites |
| Version control | Git + GitHub | Source code management |
| Hardware target | Raspberry Pi 5 (8 GB), Raspberry Pi OS Lite 64-bit (Bookworm) | Production deployment |
| Diagramming | Draw.io, Mermaid | System and architecture diagrams |
| Documentation | Markdown, LaTeX (for final PDF) | Report and engineering plan |

### 3.10 Summary of methodology mapped to objectives

Table 2 maps each specific objective to the methodology activities and outputs that address it.

```
+-----+-------------------------------+-------------------------------+---------------------------+
| Obj | Objective                     | Method/Activity               | Output                    |
+-----+-------------------------------+-------------------------------+---------------------------+
| 1   | Review existing systems       | Literature search, critical   | Chapter 2; Table 1        |
|     |                               | comparison                    | (comparative analysis)    |
+-----+-------------------------------+-------------------------------+---------------------------+
| 2   | Gather and analyse            | Interviews, observation,      | Chapter 4, Section 4.2;   |
|     | requirements                  | questionnaires (Table 19)     | Tables 3 and 4            |
+-----+-------------------------------+-------------------------------+---------------------------+
| 3   | Design hardware and software  | UML, ER diagrams, state       | Chapter 4; Figures 1-13   |
|     |                               | machines, block diagrams,     |                           |
|     |                               | trade-off matrices            |                           |
+-----+-------------------------------+-------------------------------+---------------------------+
| 4   | Implement the system          | Iterative coding across 6     | Chapter 5; working        |
|     |                               | phases; simulation-first;     | appliance; source repo    |
|     |                               | hardware assembly             |                           |
+-----+-------------------------------+-------------------------------+---------------------------+
| 5   | Test and evaluate             | Unit, integration, system,    | Chapter 6; 327 tests;     |
|     |                               | hardware testing; 72-hour     | traceability matrix;      |
|     |                               | reliability run               | performance data          |
+-----+-------------------------------+-------------------------------+---------------------------+
```

*Table 2: Development methods and outputs mapped to the specific objectives.*

---


## CHAPTER FOUR: SYSTEM DESIGN

### 4.1 Introduction

This chapter presents the complete design of the SmartBell system. It defines the functional and non-functional requirements, presents the system architecture, describes the hardware design, models the database, and formalises the agentic control logic. All diagrams in this chapter follow engineering academic standards: straight lines, clear directional arrows, no overlapping connectors, and figure captions placed below each diagram.

### 4.2 Functional and non-functional requirements

**4.2.1 Functional requirements**

Table 3 lists the fifteen functional requirements. Each requirement has a unique identifier used for traceability in Chapter Six.

```
+-------+----------------------------------------------------------------------+
| ID    | Requirement                                                          |
+-------+----------------------------------------------------------------------+
| FR-1  | The system shall accept natural-language commands for timetable      |
|       | queries and modifications.                                           |
+-------+----------------------------------------------------------------------+
| FR-2  | Every write operation shall require explicit user confirmation       |
|       | before committing (two-phase preview/confirm).                       |
+-------+----------------------------------------------------------------------+
| FR-3  | Role-based access control shall be enforced in code: teachers can   |
|       | modify only their own periods; academic masters can modify any       |
|       | period; head masters can declare school-wide events.                 |
+-------+----------------------------------------------------------------------+
| FR-4  | The assistant shall restrict its responses to school-scheduling      |
|       | topics and maintain a professional tone.                             |
+-------+----------------------------------------------------------------------+
| FR-5  | The assistant shall be aware of the caller's identity and role,     |
|       | addressing them by name and applying the correct permissions.        |
+-------+----------------------------------------------------------------------+
| FR-6  | The system shall handle ambiguous and relative-date expressions     |
|       | (e.g. "next Monday", "my period after lunch").                       |
+-------+----------------------------------------------------------------------+
| FR-7  | Query responses shall include only the columns relevant to the      |
|       | question (e.g. show a status/reason column only when periods        |
|       | have actually been changed).                                         |
+-------+----------------------------------------------------------------------+
| FR-8  | The bell shall ring automatically at scheduled times and on         |
|       | manual command.                                                      |
+-------+----------------------------------------------------------------------+
| FR-9  | An emergency override shall broadcast a continuous alarm and        |
|       | alert to every display, even if the backend is down.                 |
+-------+----------------------------------------------------------------------+
| FR-10 | A per-class live display shall show the current period, countdown,  |
|       | and next event, updating in real time.                               |
+-------+----------------------------------------------------------------------+
| FR-11 | The system shall support a cover-request workflow for teacher        |
|       | absence (report absence, find substitute, assign cover).             |
+-------+----------------------------------------------------------------------+
| FR-12 | The system shall operate offline using a local LLM when the         |
|       | internet is unavailable. Both online and offline modes are required. |
+-------+----------------------------------------------------------------------+
| FR-13 | Every schedule modification shall be permanently logged with the    |
|       | actor, timestamp, old value, and new value.                          |
+-------+----------------------------------------------------------------------+
| FR-14 | The system shall send staff notifications through Telegram and/or   |
|       | SMS when relevant schedule changes occur.                            |
+-------+----------------------------------------------------------------------+
| FR-15 | Different bell patterns (single, double, long, melody, continuous)  |
|       | shall distinguish period transitions, breaks, lunch, assembly,      |
|       | and emergency.                                                       |
+-------+----------------------------------------------------------------------+
```

*Table 3: Functional requirements of the SmartBell system.*


**4.2.2 Non-functional requirements**

```
+-------+-------------------------------+--------------------------------------+
| ID    | Requirement                   | Measurable target                    |
+-------+-------------------------------+--------------------------------------+
| NFR-1 | Single-device deployment      | Entire system runs on one Pi 5       |
+-------+-------------------------------+--------------------------------------+
| NFR-2 | Offline resilience            | System continues operating within    |
|       |                               | 20 s of connectivity loss            |
+-------+-------------------------------+--------------------------------------+
| NFR-3 | Response latency              | Median < 3 s online; < 15 s offline  |
+-------+-------------------------------+--------------------------------------+
| NFR-4 | Data integrity                | No write commits without explicit    |
|       |                               | confirmation                         |
+-------+-------------------------------+--------------------------------------+
| NFR-5 | Security                      | JWT sessions, password hashing,      |
|       |                               | secrets masked in API and UI         |
+-------+-------------------------------+--------------------------------------+
| NFR-6 | Maintainability               | Single-source tool catalogue; no     |
|       |                               | spec/implementation drift            |
+-------+-------------------------------+--------------------------------------+
| NFR-7 | Testability                   | > 95% automated pass rate; edge      |
|       |                               | modules testable without hardware    |
+-------+-------------------------------+--------------------------------------+
| NFR-8 | Reliability                   | Services auto-restart on crash       |
|       |                               | (systemd Restart=always); 72-hour    |
|       |                               | continuous operation without failure  |
+-------+-------------------------------+--------------------------------------+
```

*Table 4: Non-functional requirements and measurable targets.*

### 4.3 Hardware and software requirements

**4.3.1 Hardware requirements**

- Raspberry Pi 5 (8 GB RAM) — the compute platform
- 2.8-inch ILI9341 SPI TFT display (320 x 240 pixels)
- MAX98357A I2S Class-D amplifier breakout
- 4-ohm, 3 W speaker (40 mm)
- ML2020 RTC battery (official Pi 5 RTC)
- Official Pi 5 27 W USB-C power supply
- Official Pi 5 active cooler
- 64 GB A2 microSD card
- Momentary push-button (panic/emergency)
- 5 mm common-cathode RGB LED (4-pin)
- Resistors: 220 ohm x1, 100 ohm x2
- Capacitors: 1000 uF, 470 uF, 0.1 uF x3
- FR4 perfboard, header strips, jumper wire

**4.3.2 Software requirements**

- Raspberry Pi OS Lite 64-bit (Bookworm)
- Python 3.11
- FastAPI 0.115+
- SQLAlchemy 2.0
- SQLite 3 (WAL mode)
- APScheduler
- llama.cpp (for local model serving)
- Qwen2.5-3B-Instruct GGUF (Q4_K_M quantisation)
- Node.js 18+ and npm (for frontend build)
- React 18, TypeScript 5, Vite, Tailwind CSS
- ALSA utilities (aplay, amixer)
- Git

### 4.4 System architecture

The system architecture is shown in Figure 1 (block diagram) and Figure 2 (full architecture).

```
[FIGURE 1: System block diagram of the SmartBell appliance]

Redraw instructions for the final document:
- Use a single large rectangle labelled "Raspberry Pi 5 (8 GB)" as the main boundary.
- Inside, place five rectangular blocks arranged in two rows:
  Row 1 (top): [FastAPI Backend + Agent] --- [Connectivity Router]
  Row 2 (bottom): [SPI Display] --- [I2S Bell + Speaker] --- [GPIO: LED + Panic Button]
- Below the Router block, place [SQLite Database] as a cylinder shape.
- Outside the Pi rectangle on the left, place a rectangle [Browser / Kiosk / Staff].
- Outside the Pi rectangle on the right, place a rectangle [Cloud LLM Provider].
- Draw straight horizontal arrows:
  * Staff ---> FastAPI Backend (labelled "HTTP / WebSocket")
  * FastAPI Backend ---> Connectivity Router (labelled "OpenAI-compatible API")
  * Connectivity Router ---> Cloud LLM Provider (labelled "HTTPS (when online)")
- Draw straight vertical arrows:
  * FastAPI Backend ---> SQLite Database (labelled "SQL")
  * FastAPI Backend ---> SPI Display (labelled "WebSocket push")
  * FastAPI Backend ---> I2S Bell (labelled "Ring events")
  * Connectivity Router ---> [llama.cpp local] (labelled "HTTP (when offline)")
- Place [llama.cpp local] inside the Pi rectangle, below the Router.
- ALL lines must be straight (horizontal or vertical only).
- NO curved lines. NO overlapping lines.
- Arrow heads must clearly show direction of data flow.
- Figure caption goes BELOW the figure, not inside it.
```

*Figure 1: System block diagram of the SmartBell appliance.*


```
[FIGURE 2: Full system architecture of the SmartBell appliance]

Redraw instructions:
- Same structure as Figure 1 but with more detail inside each block.
- FastAPI Backend block contains sub-labels:
  * REST API (/api/*)
  * WebSocket (/ws/*)
  * Agent loop (tool-calling)
  * APScheduler (bell cron)
  * Validation service
  * RBAC enforcement
- Connectivity Router block contains sub-labels:
  * Health monitor (10 s probe)
  * Hysteresis logic (2 fail / 2 pass)
  * Per-request timeout fallback
- ALL lines straight. NO curves. NO overlaps.
- Arrow labels state what data flows (e.g., "chat messages", "tool calls",
  "schedule updates", "ring commands", "display frames").
```

*Figure 2: Full system architecture of the SmartBell appliance.*

### 4.5 System component diagram

```
[FIGURE 3: Layered system component diagram]

Redraw instructions:
- Draw four horizontal layers as wide rectangles, stacked vertically:
  Layer 4 (top):    SOFTWARE DOMAIN (the intelligent brain)
  Layer 3:          COORDINATOR LAYER (core logic)
  Layer 2:          BOUNDARY LAYER (drivers)
  Layer 1 (bottom): HARDWARE DOMAIN (physical layer)

- Inside Layer 4, place three boxes side by side:
  [Cloud LLM] --- [Connectivity Router] --- [Local LLM (llama.cpp)]

- Inside Layer 3, place four boxes side by side:
  [Agent Engine] --- [Bell Scheduler] --- [Emergency Override] --- [Notifier]

- Inside Layer 2, place four boxes side by side:
  [SPI Driver] --- [I2S/ALSA Driver] --- [GPIO Driver] --- [WebSocket Layer]

- Inside Layer 1, place four boxes side by side:
  [ILI9341 Display] --- [MAX98357A + Speaker] --- [LED + Button] --- [RTC Battery]

- Draw straight VERTICAL arrows between layers showing data flow:
  * Agent Engine (Layer 3) <---> Connectivity Router (Layer 4): "LLM requests/responses"
  * Bell Scheduler (Layer 3) ---> I2S/ALSA Driver (Layer 2): "play commands"
  * Emergency Override (Layer 3) ---> GPIO Driver (Layer 2): "alarm trigger"
  * Notifier (Layer 3) ---> WebSocket Layer (Layer 2): "push updates"
  * SPI Driver (Layer 2) ---> ILI9341 Display (Layer 1): "frame data (SPI bus)"
  * I2S/ALSA Driver (Layer 2) ---> MAX98357A (Layer 1): "audio stream (I2S bus)"
  * GPIO Driver (Layer 2) <---> LED + Button (Layer 1): "signals"

- ALL arrows straight (vertical between layers). NO diagonal. NO curves.
- Each layer rectangle has a clear border and label on the left side.
```

*Figure 3: Layered system component diagram showing the four domains and three coordinator state machines.*

**4.5.1 Hardware domain (the physical layer)**

This layer contains the physical components: the ILI9341 SPI display, the MAX98357A amplifier and speaker, the RGB LED, the panic button, and the RTC battery. These components have no intelligence; they respond to signals from the layer above.

**4.5.2 Boundary layer (the drivers)**

This layer translates between the coordinator's abstract commands and the hardware's electrical signals. The SPI driver sends framebuffer data to the display. The I2S/ALSA driver plays WAV files through the amplifier. The GPIO driver reads the panic button and controls the LED. The WebSocket layer pushes state updates to browser-based kiosk displays.

**4.5.3 Coordinator layer (the core logic)**

This layer contains the deterministic, model-independent logic that governs the system's behaviour. The Agent Engine interprets tool-call results and manages conversation state. The Bell Scheduler fires ring events by the clock. The Emergency Override monitors the panic button and sounds the alarm. The Notifier broadcasts changes to all connected clients.

**4.5.4 Software domain (the intelligent brain)**

This layer contains the language model (cloud or local) that interprets natural-language requests. It never touches the database directly; it only proposes function calls that the Coordinator Layer validates and executes.


### 4.6 System flowchart

```
[FIGURE 4: System operational flowchart]

Redraw instructions:
- Use standard flowchart symbols: ovals for start/end, rectangles for
  processes, diamonds for decisions, parallelograms for I/O.
- Flow direction: top to bottom, with branches going left or right.
- ALL connectors are straight lines (vertical or horizontal with right-angle turns).
- NO curved lines. NO diagonal lines.

Flow:
  [START (oval)]
       |
       v
  [User sends message via chat (parallelogram)]
       |
       v
  [Backend receives message; identifies user and role (rectangle)]
       |
       v
  [Agent engine sends request to LLM via router (rectangle)]
       |
       v
  <Is internet available?> (diamond)
       |                    |
      YES                  NO
       |                    |
       v                    v
  [Route to cloud     [Route to local
   LLM (rectangle)]    llama.cpp (rectangle)]
       |                    |
       +--------+-----------+
                |
                v
  [LLM returns tool call with arguments (rectangle)]
                |
                v
  <Is the tool a write operation?> (diamond)
       |                    |
      YES                  NO
       |                    |
       v                    v
  [Show preview to      [Execute read query;
   user (rectangle)]     return result (rectangle)]
       |                         |
       v                         v
  <User confirms?> (diamond)  [Format and display
       |           |            response (rectangle)]
      YES         NO                  |
       |           |                  v
       v           v              [END (oval)]
  [Validate args;  [Cancel;
   check RBAC;      discard (rectangle)]
   write to DB         |
   (rectangle)]        v
       |           [END (oval)]
       v
  [Cascade bell timings (rectangle)]
       |
       v
  [Push update to displays via WebSocket (rectangle)]
       |
       v
  [Log action to audit table (rectangle)]
       |
       v
  [Return confirmation to user (rectangle)]
       |
       v
  [END (oval)]
```

*Figure 4: System operational flowchart.*

### 4.7 Hardware design and wiring

```
[FIGURE 5: Hardware wiring and interconnection diagram]

Redraw instructions:
- Place the Raspberry Pi 5 as a large rectangle in the centre with GPIO pin
  numbers labelled along its edges.
- Place four external components as rectangles around the Pi:
  * ILI9341 Display (left side)
  * MAX98357A Amplifier + Speaker (right side)
  * RGB LED (bottom-left)
  * Panic Button (bottom-right)
- Draw straight horizontal or vertical wires from each Pi GPIO pin to the
  corresponding component pin.
- Label each wire with the signal name (e.g., SPI_MOSI, SPI_CLK, I2S_BCLK).
- Use different line weights or dashes to distinguish:
  * Power lines (thick solid): 5V, 3.3V, GND
  * Data lines (medium solid): SPI, I2S signals
  * Control lines (thin solid): GPIO for LED, button
- Show resistors as zigzag symbols inline on LED lines.
- Show capacitors as parallel-line symbols near power pins.
- NO crossed wires. Route wires around components with right-angle turns.
- ALL lines straight. NO curves.
```

*Figure 5: Hardware wiring and interconnection diagram of the appliance.*

**GPIO pin allocation (Table 5):**

```
+----------+--------+-------------------+-------------------------+
| GPIO Pin | Signal | Component         | Function                |
+----------+--------+-------------------+-------------------------+
| GPIO 8   | CE0    | ILI9341           | SPI chip-select (CS)    |
| GPIO 9   | MISO   | ILI9341           | SPI data in             |
| GPIO 10  | MOSI   | ILI9341           | SPI data out            |
| GPIO 11  | SCLK   | ILI9341           | SPI clock               |
| GPIO 24  | DC     | ILI9341           | Data/command select     |
| GPIO 25  | RST    | ILI9341           | Display reset           |
| GPIO 18  | BCLK   | MAX98357A         | I2S bit clock           |
| GPIO 19  | LRC    | MAX98357A         | I2S left-right clock    |
| GPIO 21  | DIN    | MAX98357A         | I2S data in             |
| GPIO 22  | -      | RGB LED (Blue)    | Blue channel            |
| GPIO 23  | -      | RGB LED (Green)   | Green channel           |
| GPIO 27  | -      | RGB LED (Red)     | Red channel             |
| GPIO 26  | -      | Panic button      | Emergency input (pull-up)|
+----------+--------+-------------------+-------------------------+
```

*Table 5: Raspberry Pi 5 GPIO pin allocation.*


### 4.8 Use-case model

```
[FIGURE 6: Use-case diagram of the SmartBell system]

Redraw instructions:
- Draw a system boundary rectangle labelled "SmartBell System".
- Place five actors (stick figures) OUTSIDE the boundary:
  Left side:  Teacher, Academic Master, Head Master, System Administrator
  Right side: Bell Scheduler (automated daemon, shown as a box with <<actor>>)

- Place use cases (ovals) INSIDE the boundary:
  * Query own timetable
  * Cancel own period
  * Postpone own period
  * Swap periods
  * Report absence / request cover
  * Query any timetable
  * Modify any period
  * Assign substitute teacher
  * Declare school-wide event (holiday, assembly)
  * Ring bell manually / stop bell
  * Emergency override
  * Manage users and roles
  * Configure LLM provider
  * View audit logs
  * Ring bell on schedule (automated)
  * Cascade bell timings (automated)
  * Generate weekly timetable from base (automated)

- Draw straight lines from actors to their use cases.
- Show inheritance between actors:
  Teacher --<<inherits>>--> Academic Master --<<inherits>>--> Head Master
  (each higher role can do everything the lower role can, plus more)
- System Administrator connects to: Manage users, Configure LLM, View audit logs
- Bell Scheduler connects to: Ring bell on schedule, Cascade timings, Generate weekly

- ALL lines straight. NO curves. Arrows point from actor to use case.
```

*Figure 6: Use-case diagram of the SmartBell system.*

### 4.9 Database design

The database uses a dual-layer architecture that separates the immutable base timetable from the editable live copy. This design has three properties:

1. The base timetable is never modified during normal operation. It represents the "official" weekly schedule.
2. At the start of each week, a job generates the live timetable for the coming week by copying the base. All runtime modifications (postponements, cancellations, swaps, substitutions) are applied to the live copy only.
3. Every modification is recorded in the audit tables (ScheduleOverride and CommandLog) with the actor, timestamp, and reason. The audit trail is append-only and never deleted.

```
[FIGURE 7: Database layering — base template, live data, and audit]

Redraw instructions:
- Draw three horizontal layers as rectangles:
  Top layer:    "BASE TIMETABLE (immutable weekly template)"
  Middle layer: "LIVE TIMETABLE (editable; one copy per week)"
  Bottom layer: "AUDIT LOG (append-only history)"

- Draw a straight vertical arrow from top to middle, labelled
  "Weekly generation (copy base to live)".
- Draw a straight vertical arrow from middle to bottom, labelled
  "Every modification recorded".
- Draw a straight horizontal arrow into the middle layer from the left,
  labelled "Agent write actions (modify, cancel, postpone, swap)".

- ALL lines straight. NO curves.
```

*Figure 7: Database layering: base template, live data, and audit.*


**Entity-relationship diagram**

The database has 24 tables organised in five logical groups. The ER diagram (Figure 8) shows the primary entities, their attributes, and the relationships between them.

```
[FIGURE 8: Entity-relationship diagram of the database (24 tables)]

Redraw instructions:
- Use standard ER notation: rectangles for entities, diamonds for
  relationships, ovals for attributes. Primary keys underlined.
- Alternatively, use the "crow's foot" notation common in database design.
- Arrange entities in five groups (use colour-coding or spatial grouping):

GROUP 1: PEOPLE (top-left area)
  +------------------+       +------------------+
  | User             |       | UserSettings     |
  |------------------|       |------------------|
  | PK id            |       | PK/FK user_id    |
  | username         |<----->| theme            |
  | email            |  1:1  | font_size        |
  | password_hash    |       | voice_enabled    |
  | title            |       | speech_lang      |
  | full_name        |       | stream_responses |
  | role (enum)      |       | show_tool_calls  |
  | phone            |       | sound_alerts     |
  | is_active        |       | ...              |
  | telegram_chat_id |       +------------------+
  | session_token    |
  | created_at       |
  | last_login       |
  +------------------+

GROUP 2: SCHOOL STRUCTURE (top-right area)
  +------------------+    +------------------+    +------------------+
  | SchoolClass      |    | Subject          |    | Room             |
  |------------------|    |------------------|    |------------------|
  | PK id            |    | PK id            |    | PK id            |
  | form_level       |    | name             |    | name             |
  | stream           |    | code             |    | is_lab           |
  | name             |    | is_core          |    | capacity         |
  | FK room_id       |    +------------------+    +------------------+
  | FK class_teacher |
  +------------------+

  +-------------------------+
  | TeachingAssignment      |
  |-------------------------|
  | PK id                   |
  | FK teacher_id --> User  |
  | FK subject_id --> Subject|
  | FK class_id --> SchoolClass|
  +-------------------------+

GROUP 3: TIMETABLE (centre area)
  +---------------------------+     +---------------------------+
  | TimetableEntry (BASE)     |     | ActiveWeekTimetable (LIVE)|
  |---------------------------|     |---------------------------|
  | PK id                     |     | PK id                     |
  | version                   |     | week_start_date           |
  | is_active                 |     | FK class_id               |
  | FK class_id               |     | weekday                   |
  | weekday                   |     | period_number             |
  | period_number             |     | FK subject_id             |
  | FK subject_id             |     | FK teacher_id             |
  | FK teacher_id             |     | FK room_id                |
  | FK room_id                |     | status (enum)             |
  +---------------------------+     | original_start_time       |
                                    | original_end_time         |
  +---------------------------+     | actual_start_time         |
  | TimetableVersion          |     | actual_end_time           |
  |---------------------------|     | reason                    |
  | PK id                     |     | FK modified_by            |
  | version                   |     +---------------------------+
  | label                     |
  | is_active                 |     +---------------------------+
  | FK created_by             |     | NextWeekTimetable         |
  | created_at                |     | (same structure as above) |
  +---------------------------+     +---------------------------+

GROUP 4: BELL (bottom-left area)
  +---------------------------+     +---------------------------+
  | BellSlot (BASE SKELETON)  |     | ActiveBellQueue (LIVE)    |
  |---------------------------|     |---------------------------|
  | PK id                     |     | PK id                     |
  | sequence                  |     | week_start_date           |
  | kind (enum)               |     | weekday                   |
  | label                     |     | sequence                  |
  | period_number             |     | label                     |
  | start_time                |     | kind (enum)               |
  | end_time                  |     | period_number             |
  | ring_pattern (enum)       |     | original_start            |
  | rings (boolean)           |     | original_end              |
  +---------------------------+     | actual_start              |
                                    | actual_end                |
  +---------------------------+     | ring_pattern (enum)       |
  | NextWeekBellQueue         |     | is_active                 |
  | (same structure as above) |     | reason                    |
  +---------------------------+     | FK modified_by            |
                                    +---------------------------+

GROUP 5: AUDIT AND OPERATIONS (bottom-right area)
  +---------------------------+     +---------------------------+
  | ScheduleOverride          |     | CommandLog                |
  |---------------------------|     |---------------------------|
  | PK id (UUID)              |     | PK id                     |
  | event_type (enum)         |     | FK user_id                |
  | status (enum)             |     | raw_text                  |
  | target_date               |     | interpreted_tool          |
  | FK class_id               |     | interpreted_args (JSON)   |
  | period_number             |     | result (enum)             |
  | FK subject_id             |     | reason                    |
  | delta_minutes             |     | FK override_id            |
  | new_start_time            |     | created_at                |
  | new_end_time              |     +---------------------------+
  | FK new_room_id            |
  | FK new_teacher_id         |     +---------------------------+
  | swap_with_period          |     | StaffMessage              |
  | message                   |     |---------------------------|
  | FK created_by             |     | PK id                     |
  | created_at                |     | FK to_user_id             |
  | FK approved_by            |     | to_phone                  |
  | FK cancelled_by           |     | body                      |
  +---------------------------+     | channel                   |
                                    | status                    |
  +---------------------------+     | created_at                |
  | Conversation              |     +---------------------------+
  |---------------------------|
  | PK id (UUID)              |     +---------------------------+
  | FK user_id                |     | Device                    |
  | title                     |     |---------------------------|
  | created_at                |     | PK id                     |
  | updated_at                |     | device_uid                |
  +---------------------------+     | name                      |
       |                            | device_type (enum)        |
       | 1:N                        | FK class_id               |
       v                            | status (enum)             |
  +---------------------------+     | last_seen                 |
  | Message                   |     | ip_address                |
  |---------------------------|     +---------------------------+
  | PK id                     |
  | FK conversation_id        |     +---------------------------+
  | role                      |     | AgentMemory               |
  | content                   |     |---------------------------|
  | tool_calls (JSON)         |     | PK id                     |
  | created_at                |     | scope                     |
  +---------------------------+     | FK user_id                |
                                    | key                       |
  +---------------------------+     | value                     |
  | AgentReminder             |     +---------------------------+
  |---------------------------|
  | PK id                     |     +---------------------------+
  | FK user_id                |     | ScheduledAgentTask        |
  | text                      |     |---------------------------|
  | due_at                    |     | PK id                     |
  | status                    |     | name                      |
  +---------------------------+     | action                    |
                                    | params (JSON)             |
  +---------------------------+     | cron_hour, cron_minute    |
  | SubstituteOutcome         |     | enabled                   |
  |---------------------------|     +---------------------------+
  | PK id                     |
  | FK teacher_id             |     +---------------------------+
  | FK class_id               |     | AppSetting                |
  | FK subject_id             |     |---------------------------|
  | weekday                   |     | PK key                    |
  | period_number             |     | value                     |
  | accepted (boolean)        |     | is_secret                 |
  +---------------------------+     | updated_at                |
                                    +---------------------------+

RELATIONSHIPS (draw as straight lines with crow's foot notation):
  User 1 ---< TeachingAssignment N (one teacher has many assignments)
  Subject 1 ---< TeachingAssignment N
  SchoolClass 1 ---< TeachingAssignment N
  SchoolClass 1 ---< TimetableEntry N
  SchoolClass 1 ---< ActiveWeekTimetable N
  SchoolClass 1 ---< ScheduleOverride N
  User 1 ---< ScheduleOverride N (created_by)
  User 1 ---< CommandLog N
  User 1 ---< Conversation N
  Conversation 1 ---< Message N
  SchoolClass 1 ---< Device N (for display devices)
  User 1 --- 1 UserSettings (one-to-one)
  BellSlot (base) ----generates----> ActiveBellQueue (live)
  TimetableEntry (base) ----generates----> ActiveWeekTimetable (live)

- ALL relationship lines straight (horizontal or vertical with right-angle bends).
- NO curves. NO diagonal lines. NO overlapping lines.
- Use crow's foot at the "many" end, single line at the "one" end.
```

*Figure 8: Entity-relationship diagram of the database (24 tables in five logical groups).*

**Table 6: Database schema — 24 tables in five logical layers.**

```
+-------+-----------------------------+-------------------------------------------+
| Layer | Table                       | Purpose                                   |
+-------+-----------------------------+-------------------------------------------+
| People| User                        | Staff accounts, roles, credentials        |
|       | UserSettings                | Per-user UI and notification preferences  |
+-------+-----------------------------+-------------------------------------------+
| School| SchoolClass                 | Classes/streams (e.g., Form 2C)           |
|       | Room                        | Physical rooms and labs                   |
|       | Subject                     | Subjects taught (name + code)             |
|       | TeachingAssignment          | Who teaches what to which class           |
+-------+-----------------------------+-------------------------------------------+
| Time- | TimetableEntry              | Base weekly timetable (immutable)         |
| table | TimetableVersion            | Version history of base timetables        |
|       | ActiveWeekTimetable         | Live editable timetable for current week  |
|       | NextWeekTimetable           | Advance timetable for next week           |
+-------+-----------------------------+-------------------------------------------+
| Bell  | BellSlot                    | Base daily bell skeleton (fixed times)    |
|       | ActiveBellQueue             | Live bell queue for current week          |
|       | NextWeekBellQueue           | Bell queue for next week                  |
+-------+-----------------------------+-------------------------------------------+
| Ops & | ScheduleOverride            | Date-scoped dynamic changes (audit)       |
| Audit | CommandLog                  | Every NL command + outcome                |
|       | Conversation                | Chat sessions                             |
|       | Message                     | Individual chat messages                  |
|       | Device                      | Registered displays and bell units        |
|       | AgentMemory                 | Persistent key-value memory               |
|       | AgentReminder               | Open items/reminders per user             |
|       | ScheduledAgentTask          | Recurring automated jobs                  |
|       | StaffMessage                | Outbound notification log                 |
|       | SubstituteOutcome           | Substitute suggestion acceptance history  |
|       | AppSetting                  | Runtime-editable configuration            |
+-------+-----------------------------+-------------------------------------------+
```

*Table 6: Database schema — 24 tables in five logical layers.*


### 4.10 Design of the agentic control logic

**4.10.1 Two-phase preview/confirm**

Every write operation follows a two-phase flow:

1. **Preview phase.** The agent interprets the user's request and proposes a change. The backend validates the arguments, checks permissions, and shows the user what will happen — but does not commit.
2. **Confirm phase.** The user says "yes", "confirm", "ndiyo" (Swahili), or "sawa" (Swahili). Only then does the backend commit the change, cascade bell timings, push updates, and log the audit entry.

If the user says "no" or "cancel", the pending action is discarded. This guarantees that the assistant never claims a change that did not actually commit.

```
[FIGURE 9: Agent loop with two-phase preview and confirmation]

Redraw instructions:
- Draw a vertical sequence of process boxes with decision diamonds.
- Flow: top to bottom.
- Boxes:
  1. [User sends message]
  2. [Agent calls LLM with tool catalogue]
  3. [LLM returns tool_call (name + args)]
  4. <Is it a write tool?> (diamond)
     - NO --> [Execute read; return result] --> END
     - YES --> continue
  5. [Validate args; check RBAC]
  6. <Validation passed?> (diamond)
     - NO --> [Return error to user] --> END
     - YES --> continue
  7. [Store pending action; show preview to user]
  8. [Wait for user response]
  9. <User confirmed?> (diamond)
     - NO --> [Discard pending action] --> END
     - YES --> continue
  10. [Commit to database]
  11. [Cascade bell timings]
  12. [Push WebSocket updates to displays]
  13. [Write audit log entry]
  14. [Return confirmation to user]
  15. END

- ALL lines straight. ALL arrows clearly show direction.
```

*Figure 9: Agent loop with two-phase preview and confirmation.*

**4.10.2 Connectivity-aware routing**

The router sits between the backend and the LLM. It exposes a single OpenAI-compatible endpoint and internally decides whether to forward each request to the cloud or to the local model.

A background monitor probes the cloud provider every 10 seconds. Hysteresis prevents flapping:
- 2 consecutive failures are required before switching to offline mode.
- 2 consecutive successes are required before switching back to online mode.

Even while online, a per-request safety net falls back to the local model if a single request times out.

Both online and offline modes are required components of the system. The online mode provides fast, accurate responses from a large cloud model. The offline mode provides continuity during an internet outage using the local 3B model. Neither mode is optional.

```
[FIGURE 11: Connectivity-aware router state machine with hysteresis]

Redraw instructions:
- Draw two state circles: [ONLINE] and [OFFLINE].
- Draw transitions as straight arrows between them:
  ONLINE ---> OFFLINE: label "2 consecutive probe failures"
  OFFLINE ---> ONLINE: label "2 consecutive probe successes"
- Draw a self-loop on ONLINE: label "Per-request timeout: fall back to local for this request only"
- Draw entry arrow into ONLINE: label "System start (if probe succeeds)"
- Draw entry arrow into OFFLINE: label "System start (if probe fails)"
- ALL lines straight. Transition arrows horizontal between the two states.
```

*Figure 11: Connectivity-aware router state machine with hysteresis.*

**4.10.3 Bell-cascade timing**

When a period is postponed, shortened, or cancelled, all subsequent periods for that day must shift. The cascade is computed in a single pass:

For each slot i from the change position k to the end of the day:
```
actual_start[i] = actual_end[i-1]
actual_end[i]   = actual_start[i] + duration[i]
```

This computation runs inside the same database transaction that commits the originating change, so the timetable is never left in an inconsistent state.

**4.10.4 Coordinator state machines**

```
[FIGURE 12: Bell scheduler state machine]

Redraw instructions:
- Three states in a horizontal row: [IDLE] --- [REBUILDING] --- [RINGING]
- Transitions (straight arrows):
  * IDLE --> REBUILDING: "midnight cron / schedule change received"
  * REBUILDING --> IDLE: "rebuild complete; new cron jobs registered"
  * IDLE --> RINGING: "slot time reached"
  * RINGING --> IDLE: "ring duration elapsed"
- Entry arrow into IDLE: "Service start"
- ALL lines straight. Horizontal between states.
```

*Figure 12: Bell scheduler state machine.*

```
[FIGURE 13: Emergency-override state machine]

Redraw instructions:
- Three states in a horizontal row: [IDLE] --- [ACTIVE] --- [COOLDOWN]
- Transitions (straight arrows):
  * IDLE --> ACTIVE: "Panic button pressed (GPIO interrupt)"
  * ACTIVE --> COOLDOWN: "Alarm cleared (button pressed again or admin command)"
  * COOLDOWN --> IDLE: "Cooldown timer elapsed (5 s)"
- In ACTIVE state, label: "Continuous alarm sounding; broadcast to all displays"
- Entry arrow into IDLE: "Service start"
- ALL lines straight.
```

*Figure 13: Emergency-override state machine.*

### 4.11 Chapter summary

This chapter defined the functional and non-functional requirements, presented the system architecture and its layered component structure, described the hardware design and wiring, modelled the actors through a use-case diagram, designed the 24-table dual-layer database with its ER diagram, and formalised the agentic control logic including the two-phase confirmation, RBAC, connectivity-aware routing, and bell-cascade timing. The next chapter describes how this design was built into working software and hardware.

---


## CHAPTER FIVE: SYSTEM IMPLEMENTATION

### 5.1 Introduction

This chapter documents how the design from Chapter Four was built into working software and hardware. The implementation followed six phases (Section 3.4), each producing an independently testable increment. The chapter first presents the software implementation, then the hardware implementation, and finally system integration and deployment.

```
[FIGURE 14: Implementation phases across the project timeline]

Redraw instructions:
- Draw a horizontal timeline (straight line) with six labelled phases.
- Each phase is a rectangle sitting above the timeline.
- Phases are arranged left to right in order:
  Phase 1: Backend + DB (3 weeks)
  Phase 2: Agentic LLM (4 weeks)
  Phase 3: Router (2 weeks)
  Phase 4: Display (2 weeks) -- overlaps slightly with Phase 5
  Phase 5: Bell (2 weeks) -- overlaps slightly with Phase 4
  Phase 6: Integration (3 weeks)
- Show overlap between Phase 4 and Phase 5 by placing them at the same
  horizontal position but vertically stacked.
- ALL lines straight. Timeline is a horizontal line with tick marks.
```

*Figure 14: Implementation phases across the project timeline.*

**5.1.1 Development environment and technology stack**

Development was done on standard laptops running Python 3.11 under Visual Studio Code, with Git and GitHub for version control. Every hardware-facing module was written with a simulation mode so the complete application could be built and tested before physical hardware was connected. The production target is a Raspberry Pi 5 (8 GB) running 64-bit Raspberry Pi OS Lite (Bookworm).

The technology stack is in Table 7.

```
+-----------------------+----------------------------------------+---------------------------------+
| Layer                 | Technology                             | Role                            |
+-----------------------+----------------------------------------+---------------------------------+
| Language              | Python 3.11                            | Backend, agent, router,         |
|                       |                                        | display client                  |
+-----------------------+----------------------------------------+---------------------------------+
| Web framework         | FastAPI + Uvicorn (ASGI)               | REST API and WebSocket server   |
+-----------------------+----------------------------------------+---------------------------------+
| ORM / database        | SQLAlchemy 2.0 + SQLite (WAL)          | Timetable, bell queue, audit    |
+-----------------------+----------------------------------------+---------------------------------+
| Scheduler             | APScheduler                            | Bell-ring cron jobs, weekly     |
|                       |                                        | timetable generation            |
+-----------------------+----------------------------------------+---------------------------------+
| Cloud LLM             | Hosted OpenAI-compatible provider      | Online reasoning engine         |
+-----------------------+----------------------------------------+---------------------------------+
| Local LLM             | llama.cpp + Qwen2.5-3B (Q4_K_M GGUF)  | Offline reasoning engine        |
+-----------------------+----------------------------------------+---------------------------------+
| LLM routing           | FastAPI + httpx proxy                  | Online/offline provider select  |
+-----------------------+----------------------------------------+---------------------------------+
| Frontend              | React 18, TypeScript 5, Vite,          | Web SPA (chat, admin, kiosk)    |
|                       | Tailwind CSS, Radix UI                 |                                 |
+-----------------------+----------------------------------------+---------------------------------+
| Display rendering     | Pillow, Adafruit Blinka, lgpio         | 2.8-inch ILI9341 SPI panel      |
+-----------------------+----------------------------------------+---------------------------------+
| Bell audio            | ALSA (aplay), I2S overlay              | MAX98357A amplifier playback    |
+-----------------------+----------------------------------------+---------------------------------+
| Messaging             | Telegram Bot API                       | Staff notifications             |
+-----------------------+----------------------------------------+---------------------------------+
```

*Table 7: SmartBell technology stack.*


### 5.2 Software implementation

**5.2.1 Backend implementation**

The backend was built with FastAPI, an asynchronous Python web framework chosen for its native concurrency, automatic OpenAPI documentation, and high throughput compared to Flask or Django [15]. It runs under the Uvicorn ASGI server and follows a service-oriented structure:

- **Agent engine:** manages the tool-calling loop, two-phase confirmation, and conversation state.
- **Validation service:** checks scheduling rules and permissions before any write reaches the database.
- **Timetable operations:** all reads and writes against the live tables.
- **Bell scheduler:** rebuilds the day's ring schedule and fires bell events.
- **Notifier:** broadcasts real-time updates over WebSocket.

Authentication uses JSON Web Tokens in HTTP-only cookies with a ten-minute idle timeout [24]. Authorisation is the five-level RBAC ladder (Teacher, Senior Teacher, Academic Master, Head Master, System Administrator), enforced in code so that security does not depend on the model [22].

**5.2.2 Database implementation**

The database uses SQLAlchemy 2.0 [16] with SQLite in WAL mode (5 s busy timeout) [27] to handle concurrent access from the backend, the scheduler thread, and the notifier. The schema is PostgreSQL-compatible for future multi-site deployment.

The dual-layer design keeps the base timetable separate from the live copy. A weekly job regenerates the live tables from the base template. Every modification is applied only to the live layer and recorded in the audit tables. The cascade algorithm (Section 4.10.3) runs inside the same transaction that commits the change, so the timetable is never left inconsistent.

**5.2.3 AI agent implementation (tool-calling)**

Three integration strategies were compared:

```
+--------------+-------------------------------------+---------+-----------------------------------+
| Approach     | Mechanism                           | Verdict | Reason                            |
+--------------+-------------------------------------+---------+-----------------------------------+
| RAG          | Retrieve documents, generate answer | Reject  | Cannot perform DB writes; may     |
|              |                                     |         | hallucinate rows from fragments   |
+--------------+-------------------------------------+---------+-----------------------------------+
| Fine-tuning  | Train model on utterance-action     | Reject  | Brittle when tools change;        |
|              | pairs                               |         | requires retraining; RBAC still   |
|              |                                     |         | needed in code                    |
+--------------+-------------------------------------+---------+-----------------------------------+
| Tool-calling | Model selects typed function + args | CHOSEN  | Model routes intent; code does    |
|              |                                     |         | validation, RBAC, execution,      |
|              |                                     |         | audit. Single TOOL_DEFS source.   |
+--------------+-------------------------------------+---------+-----------------------------------+
```

*Table 8: Comparison of LLM integration approaches.*

The agent exposes 23 base tools: 13 read-only query tools (lookup_timetable, find_conflicts, find_substitute, device_status, etc.), 9 write tools (modify_period, school_event, assign_teacher, report_absence, etc.), and 1 control tool (confirm_action). All tool schemas are defined in a single `TOOL_DEFS` data structure that drives both the model-facing descriptions and the executor's validation.

**5.2.4 Connectivity-aware LLM router implementation**

The router is a FastAPI proxy that exposes one OpenAI-compatible endpoint to the backend and internally decides whether to forward to the cloud or local model. A background monitor probes the provider every 10 seconds with hysteresis (2 failures to switch offline, 2 successes to switch back). The local model is Qwen2.5-3B-Instruct in Q4_K_M quantisation, requiring about 3 GB of RAM.

Four architectures were evaluated:

```
[FIGURE 15: LLM architecture decision matrix across five criteria]

Redraw instructions:
- Draw a table/matrix with 4 rows (architectures) and 5 columns (criteria):
  Architectures: Offline-only 3B, Offline-only 7B, Online-only, Hybrid (chosen)
  Criteria: Accuracy, Latency, RAM usage, Offline resilience, Overall score
- Score each cell 1-5. Highlight the winning row (Hybrid).
- Present as a simple grid. ALL lines straight.
```

*Figure 15: LLM architecture decision matrix across five criteria.*

**5.2.5 Real-time communication layer**

Real-time updates use WebSocket channels [23] built on FastAPI's native support:
- A chat channel streams the agent's responses token by token.
- A per-class display channel pushes live schedule updates to classroom screens.
- A bell-monitor channel delivers ring events to the audio subsystem.

The notifier uses asyncio's `call_soon_threadsafe` to deliver messages from the scheduler's background thread into the main event loop.

```
[FIGURE 16: Sequence diagram of a conversational schedule-change command]

Redraw instructions:
- Standard UML sequence diagram.
- Lifelines (vertical): User, Frontend, Backend/Agent, Router, LLM, Database, Display
- Messages (horizontal arrows between lifelines):
  1. User --> Frontend: "Postpone my period 3 by 10 min"
  2. Frontend --> Backend: WebSocket message
  3. Backend --> Router: LLM request (tool catalogue + context)
  4. Router --> LLM: Forward (cloud or local)
  5. LLM --> Router: tool_call(modify_period, {period:3, delta:10})
  6. Router --> Backend: tool_call response
  7. Backend: Validate args, check RBAC
  8. Backend --> Frontend: Preview ("Period 3 will start at 10:10. Confirm?")
  9. User --> Frontend: "yes"
  10. Frontend --> Backend: confirm
  11. Backend --> Database: UPDATE active_week_timetable; INSERT schedule_override
  12. Backend: Cascade bell timings
  13. Backend --> Display: WebSocket push (new schedule)
  14. Backend --> Frontend: "Done. Period 3 now starts at 10:10."

- ALL lines straight (horizontal for messages, vertical for lifelines).
- NO curved lines.
```

*Figure 16: Sequence diagram of a conversational schedule-change command.*


**5.2.6 Frontend implementation**

The web frontend is a React 18 single-page application (SPA) built with TypeScript, Vite, and Tailwind CSS, served by the backend at `/app`. The design supports dark, light, and OLED themes. The chat interface streams the agent's replies over WebSocket and provides voice input via the Web Speech API, optional text-to-speech playback, and notification chimes. The administration console offers user management, timetable editing, teaching assignments, bell schedule, device management, LLM provider configuration, and audit logs.

**5.2.7 Frontend screens**

The following figures show the principal screens of the web frontend. Each figure is a **placeholder** that must be replaced with the actual screenshot of the running system before final submission. The caption states what the screenshot must show.

```
╔══════════════════════════════════════════════════════════════════════╗
║                                                                      ║
║                     [SCREENSHOT PLACEHOLDER]                         ║
║                                                                      ║
║  REPLACE WITH: Screenshot of the login page showing:                 ║
║  - The SmartBell logo                                                ║
║  - Username and password fields                                      ║
║  - The "Sign In" button                                              ║
║  - The dark-themed background                                        ║
║                                                                      ║
║  HOW TO CAPTURE: Open http://localhost:8000/app in a browser.        ║
║  The login page is the default view when not authenticated.          ║
║                                                                      ║
╚══════════════════════════════════════════════════════════════════════╝
```

*Figure 17: Login / authentication page.*

```
╔══════════════════════════════════════════════════════════════════════╗
║                                                                      ║
║                     [SCREENSHOT PLACEHOLDER]                         ║
║                                                                      ║
║  REPLACE WITH: Screenshot of the chat interface showing:             ║
║  - A user message asking "What are my periods today?"                ║
║  - The assistant's reply with a rendered timetable table             ║
║  - The message input box at the bottom                               ║
║  - The sidebar with conversation history                             ║
║                                                                      ║
║  HOW TO CAPTURE: Log in as a teacher, type "What are my periods      ║
║  today?" and wait for the response. Take a full-page screenshot.     ║
║                                                                      ║
╚══════════════════════════════════════════════════════════════════════╝
```

*Figure 18: Chat interface showing a timetable query and the assistant's response.*

```
╔══════════════════════════════════════════════════════════════════════╗
║                                                                      ║
║                     [SCREENSHOT PLACEHOLDER]                         ║
║                                                                      ║
║  REPLACE WITH: Screenshot of the administrator console showing:      ║
║  - The admin navigation tabs (Users, Timetable, Bell, Devices, etc.) ║
║  - A table of registered users with their roles                      ║
║  - The "Add User" button                                             ║
║                                                                      ║
║  HOW TO CAPTURE: Log in as admin, navigate to Admin panel.           ║
║  Show the Users tab. Take a full-page screenshot.                    ║
║                                                                      ║
╚══════════════════════════════════════════════════════════════════════╝
```

*Figure 19: Administrator console — user management view.*

```
╔══════════════════════════════════════════════════════════════════════╗
║                                                                      ║
║                     [SCREENSHOT PLACEHOLDER]                         ║
║                                                                      ║
║  REPLACE WITH: Screenshot of the Settings page showing:              ║
║  - Theme selector (dark/light/OLED)                                  ║
║  - Font size control                                                 ║
║  - Voice input toggle                                                ║
║  - Speak replies toggle                                              ║
║  - Sound alerts toggle                                               ║
║                                                                      ║
║  HOW TO CAPTURE: Log in, click the settings icon. Take screenshot.   ║
║                                                                      ║
╚══════════════════════════════════════════════════════════════════════╝
```

*Figure 20: Settings page with theme and voice options.*

```
╔══════════════════════════════════════════════════════════════════════╗
║                                                                      ║
║                     [SCREENSHOT PLACEHOLDER]                         ║
║                                                                      ║
║  REPLACE WITH: Screenshot of the public class display (kiosk) page   ║
║  showing:                                                            ║
║  - The "NOW" block with current period, subject, and teacher         ║
║  - A countdown timer with progress bar                               ║
║  - The "UP NEXT" event                                               ║
║  - The connection status in the footer                               ║
║                                                                      ║
║  HOW TO CAPTURE: Open http://localhost:8000/app/display/Form%201A    ║
║  Take a full-page screenshot.                                        ║
║                                                                      ║
╚══════════════════════════════════════════════════════════════════════╝
```

*Figure 21: Public class display (kiosk view) showing the current period, countdown, and next event.*

```
╔══════════════════════════════════════════════════════════════════════╗
║                                                                      ║
║                     [SCREENSHOT PLACEHOLDER]                         ║
║                                                                      ║
║  REPLACE WITH: Screenshot of the bell-monitor page showing:          ║
║  - The bell status (idle or ringing)                                 ║
║  - A log of recent ring events with timestamps and patterns          ║
║  - The "Ring Now" manual button                                      ║
║                                                                      ║
║  HOW TO CAPTURE: Open http://localhost:8000/app/bell-monitor         ║
║  Take a full-page screenshot.                                        ║
║                                                                      ║
╚══════════════════════════════════════════════════════════════════════╝
```

*Figure 22: Bell-monitor page showing ring event history.*


**5.2.8 Software testing**

Software testing was carried out continuously during development using four layers: pytest with Hypothesis property-based tests for backend logic, hardware-free simulator tests for the edge modules, Vitest for the frontend, and manual integration checks on the assembled Pi. The backend suite mocks the language model entirely, so the agent loop, confirmation flow, and every write handler are exercised deterministically. Full results are in Chapter Six.

### 5.3 Hardware implementation

All hardware is attached to a single Raspberry Pi 5 (8 GB). No separate microcontroller is used.

**5.3.1 SPI display subsystem (ILI9341)**

The display is a 2.8-inch ILI9341 SPI TFT panel (320 x 240 pixels) [21] showing the active period, subject, teacher, a countdown timer with progress bar, and the next scheduled event. The client follows a "Pattern B" architecture: a Python application subscribes to WebSocket push notifications, fetches display state from the REST API, and renders frames locally using the Pillow imaging library [28]. Two interchangeable backends are provided: a hardware backend (lgpio) for the physical panel, and a PNG-simulator backend for development and automated testing.

Colour coding: green = normal, orange = postponed, red = cancelled, blue = swapped, purple = self-study, teal = substitute. Emergency overrides the normal content with a full-screen red flash.

```
[FIGURE 23: Display-interface trade-off analysis]

Redraw instructions:
- Simple comparison table or bar chart with three options:
  1. HDMI/DSI monitor — high resolution but expensive, consumes video port, high power
  2. USB LCD — moderate cost but consumes USB port, driver complexity
  3. SPI TFT (chosen) — low cost, few GPIO pins, mature Linux support, low power
- Score each on: Cost, GPIO usage, Driver maturity, Power, Suitability
- Highlight SPI as the winner.
- If drawn as a bar chart: straight horizontal bars, no 3D effects.
```

*Figure 23: Display-interface trade-off analysis.*

**5.3.2 I2S bell / audio subsystem (MAX98357A)**

The bell uses a MAX98357A I2S Class-D amplifier [20] driving a 4-ohm, 3 W speaker. I2S was selected over PWM audio (harmonic distortion) and USB audio (consumes port) because it provides a true digital audio path with no separate DAC and minimal external components.

The bell-player module receives ring events over WebSocket and plays the corresponding WAV file through ALSA. If a file is missing, it falls back to a synthetic tone generated with SoX.

Five patterns are supported:

```
+------------+---------------------+----------+---------------------+
| Pattern    | Tone profile        | Duration | Trigger             |
+------------+---------------------+----------+---------------------+
| SINGLE     | 880 Hz              | 3 s      | Period start/end    |
| DOUBLE     | 1047 Hz x 2         | 1.5+1.5s | Break transition    |
| LONG       | 660 Hz              | 5 s      | Lunch period        |
| MELODY     | C5-E5-G5-C6         | 8 s      | Assembly            |
| CONTINUOUS | 1200/800 Hz alternating | Until stopped | Emergency alarm|
+------------+---------------------+----------+---------------------+
```

*Table 10: Bell ring patterns and audio configuration.*

```
[FIGURE 24: Audio-output method trade-off analysis]

Redraw instructions:
- Comparison table or bar chart with three options:
  1. GPIO PWM — cheap but high distortion, poor audio quality
  2. USB audio adapter — good quality but consumes USB port
  3. I2S + MAX98357A (chosen) — true digital path, no DAC needed, clean audio
- Score each on: Audio quality, Cost, Complexity, Port usage
- Highlight I2S as the winner.
- Straight bars, no 3D, no curves.
```

*Figure 24: Audio-output method trade-off analysis.*

```
[FIGURE 25: Tone envelopes of the five bell ring patterns]

Redraw instructions:
- Five small waveform plots arranged vertically, one per pattern.
- X-axis: time (seconds). Y-axis: amplitude.
- SINGLE: one 3 s burst.
- DOUBLE: two 1.5 s bursts with a 0.5 s gap.
- LONG: one 5 s burst.
- MELODY: four ascending tones (C5, E5, G5, C6) each 2 s.
- CONTINUOUS: alternating 1200/800 Hz, no end.
- ALL plot lines straight segments (not hand-drawn curves).
- Label each plot with the pattern name.
```

*Figure 25: Tone envelopes of the five bell ring patterns.*

**5.3.3 Emergency override and RGB status LED**

The emergency override uses interrupt-driven monitoring of a panic button on GPIO 26, debounced with a 100 nF capacitor and 200 ms software debounce. Pressing the button triggers the continuous alarm and posts to the backend to broadcast to every display. If the backend is unreachable, the subsystem sounds the alarm locally.

The RGB LED (GPIO 27/22/23) shows: green pulse = idle, blue blink = bell ringing, red blink = emergency. An active-low flag supports both common-cathode and common-anode LED types.

**5.3.4 Hardware assembly and bill of materials**

Assembly was done on an FR4 perfboard with point-to-point soldering. Before first power-on, continuity testing confirmed no short between power rails, and post-power measurements confirmed 5.0 V at the amplifier and 3.3 V at the display.

*Table 11: Bill of materials — see Table in Section 4.3.1.*


**5.3.5 Assembled hardware prototype**

The following figures are **placeholders** for photographs of the assembled hardware. Replace each placeholder with the actual photograph before final submission.

```
╔══════════════════════════════════════════════════════════════════════╗
║                                                                      ║
║                     [PHOTO PLACEHOLDER]                              ║
║                                                                      ║
║  REPLACE WITH: Top-view photograph of the assembled prototype        ║
║  showing:                                                            ║
║  - The Raspberry Pi 5 with active cooler                             ║
║  - The perfboard with soldered components                            ║
║  - The ILI9341 display connected via ribbon cable / wires            ║
║  - The MAX98357A amplifier breakout                                  ║
║  - The speaker                                                       ║
║  - The RGB LED and panic button                                      ║
║  - Clear view of all wiring connections                              ║
║                                                                      ║
║  PHOTO REQUIREMENTS:                                                 ║
║  - Well-lit, focused, plain background                               ║
║  - Resolution at least 1200 x 800 pixels                            ║
║  - No clutter in the background                                      ║
║                                                                      ║
╚══════════════════════════════════════════════════════════════════════╝
```

*Figure 33: Assembled hardware prototype — top view showing all components and connections.*

```
╔══════════════════════════════════════════════════════════════════════╗
║                                                                      ║
║                     [PHOTO PLACEHOLDER]                              ║
║                                                                      ║
║  REPLACE WITH: Close-up photograph of the perfboard wiring showing:  ║
║  - Solder joints clearly visible                                     ║
║  - Resistors and capacitors identifiable                             ║
║  - Wire routing visible                                              ║
║  - Labels or colour coding of wires if present                       ║
║                                                                      ║
╚══════════════════════════════════════════════════════════════════════╝
```

*Figure 34: Assembled hardware prototype — perfboard wiring detail.*

```
╔══════════════════════════════════════════════════════════════════════╗
║                                                                      ║
║                     [PHOTO PLACEHOLDER]                              ║
║                                                                      ║
║  REPLACE WITH: Photograph of the display running and showing live    ║
║  class status:                                                       ║
║  - The ILI9341 panel powered on                                      ║
║  - Showing the current period, subject, teacher, countdown           ║
║  - The "NOW" and "UP NEXT" sections visible on screen                ║
║                                                                      ║
╚══════════════════════════════════════════════════════════════════════╝
```

*Figure 35: Assembled hardware prototype — ILI9341 display running with live class status.*

```
╔══════════════════════════════════════════════════════════════════════╗
║                                                                      ║
║                     [PHOTO PLACEHOLDER]                              ║
║                                                                      ║
║  REPLACE WITH: Photograph showing the bell/speaker subsystem:        ║
║  - The MAX98357A amplifier breakout clearly visible                  ║
║  - The speaker connected                                             ║
║  - I2S wires connecting to the Pi GPIO header                        ║
║                                                                      ║
╚══════════════════════════════════════════════════════════════════════╝
```

*Figure 36: Assembled hardware prototype — bell amplifier and speaker.*

### 5.4 System integration

System integration connected every module into a single appliance using a bottom-up approach. Individual components were verified in isolation before being progressively combined. The overall memory footprint was verified to remain within the 8 GB budget:

- Online mode (no local model loaded): about 1.8 GB
- Offline mode (local 3B model loaded): about 4.2 GB
- Maximum budget: 6 GB (leaving headroom for the OS and file cache)

```
[FIGURE 26: Raspberry Pi 5 memory budget by operating mode]

Redraw instructions:
- Stacked bar chart with two bars (Online mode, Offline mode).
- Segments in each bar:
  * OS + system services
  * FastAPI backend
  * SQLite + WAL
  * llama.cpp model (0 for online, ~3 GB for offline)
  * Display client + Bell player
  * Free headroom
- Total bar height = 8 GB.
- Straight horizontal bars. Labels on each segment.
```

*Figure 26: Raspberry Pi 5 memory budget by operating mode.*


### 5.5 Deployment to the Raspberry Pi 5

Deployment is automated by a single idempotent installer script. The complete procedure from a freshly flashed OS to a running appliance takes about fifteen minutes.

**Step 1: Flash the OS.** Raspberry Pi OS Lite (64-bit, Bookworm) is written to the storage using the Raspberry Pi Imager with hostname, SSH, and Wi-Fi configured.

**Step 2: Clone the repository.**

```
git clone https://github.com/KINGSAMDEKL/smartbellenhancedplay.git smartbell
cd smartbell
```

> **Note:** This repository is **private**. Access requires a GitHub personal access token. To obtain access, contact **SHAFII A. MOHAMED** (T21-03-12711, allyshafii41@gmail.com), who maintains and owns the repository. If the Git host is unreachable, the source can be extracted from the .zip archive supplied with this submission.

**Step 3: Run the installer.** `bash deploy-pi.sh` performs all of the following automatically: sets timezone and NTP; enables SPI and I2S overlays; remaps SPI chip-select; installs system packages; creates a Python virtualenv; installs pinned dependencies; seeds environment files; installs and starts systemd services.

**Step 4: Set secrets.** The operator supplies: the cloud LLM API key (in the router's env file), a session secret key, and the class name for the local display.

**Step 5: Database seeding.** The backend auto-seeds a demonstration school dataset on first boot.

**Step 6: Reboot.** Loads the SPI and I2S overlays.

**Step 7: Verify services.** Six systemd units start on boot:

```
+----------------------------+--------------------------+------+
| Systemd service            | Component                | Port |
+----------------------------+--------------------------+------+
| smartbell-llm-router       | Connectivity-aware proxy | 4000 |
| smartbell-backend          | FastAPI + agent + SPA    | 8000 |
| smartbell-telegram         | Telegram poller          | —    |
| smartbell-bell             | I2S bell player          | —    |
| smartbell-display          | SPI display client       | —    |
| smartbell-emergency        | GPIO panic button + LED  | —    |
+----------------------------+--------------------------+------+
```

*Table 12: Systemd services installed on the Raspberry Pi 5.*

**Step 8 (optional): Offline model.** Download the Qwen2.5-3B GGUF file and place it in the configured path. The router detects it and enables offline mode.

### 5.6 Chapter summary

This chapter documented the implementation of the FastAPI backend, the 24-table database, the agentic LLM with tool-calling, the connectivity-aware router, the React frontend, the SPI display client, the I2S bell player, the emergency override, and the RGB status LED. It described the hardware assembly, system integration, memory-budget verification, and the complete deployment procedure to the Raspberry Pi 5. The next chapter presents the testing and evaluation results.

---


## CHAPTER SIX: SYSTEM TESTING AND EVALUATION

### 6.1 Introduction

This chapter presents the testing and evaluation of the SmartBell system. It describes the testing objectives, the strategy, the results at each level (unit, integration, system, hardware), and the interpretation of those results against the requirements from Chapter Four.

**Source code and test scripts** are available in the project GitHub repository:

> **Repository:** [https://github.com/KINGSAMDEKL/smartbellenhancedplay](https://github.com/KINGSAMDEKL/smartbellenhancedplay)
>
> **Test scripts location:** `backend/tests/` (273 backend tests) and `tests/` (54 edge-module tests)
>
> **How to run tests:**
> ```
> cd backend && python -m pytest -q       # backend tests
> cd tests && python -m pytest -q          # edge-module tests
> ```
>
> **Note:** This repository is **private**. For access, contact SHAFII A. MOHAMED (the repository owner/maintainer) at allyshafii41@gmail.com to receive a personal access token.

### 6.2 Testing objectives

The testing aimed to:

1. Verify that all 15 functional requirements are correctly implemented.
2. Confirm that the system handles invalid input and edge cases without crashing.
3. Confirm that the hardware components operate reliably under continuous use.
4. Validate that the AI agent routes natural-language requests to the correct tool.
5. Verify data integrity and the completeness of the audit trail.
6. Measure system performance under realistic load.

### 6.3 Testing strategy, environment and tools

Testing was layered (Section 3.8): unit tests, integration tests, system tests, and hardware tests. The backend suite uses pytest with Hypothesis for property-based testing. The edge modules use hardware-free simulator mode. The backend mocks the LLM, so all tests are deterministic and independent of network access. The 273 backend tests complete in about 94 seconds; the 54 edge tests in about 2 seconds. Additional tools: curl (REST verification), oscilloscope and multimeter (electrical signals).

### 6.4 Unit testing

Unit tests verified individual modules in isolation:
- Timetable operations: correct CRUD, correct cascade recalculation when timing changes, correct weekly generation from the base template, correct handling of empty timetables and invalid period references.
- Agent tool-calling loop: correct tool selection, correct multi-tool chains within the iteration cap, rejection of unknown tools. Every tool in the 23-tool catalogue has a corresponding handler.
- Two-phase confirmation: no write commits without explicit confirmation; Swahili affirmations ("ndiyo", "sawa") recognised; bulk confirmation commits all pending actions.
- RBAC: 16 write-handler tests confirm security is enforced in code independently of the model.
- Query handlers and formatting: tables are fitted to the question; status/reason columns appear only when a period has actually changed.

### 6.5 Integration testing

Integration tests verified module interactions:
- Router: correct online detection, correct hysteresis, correct per-request fallback, correct mode reporting, byte-for-byte SSE streaming when requested.
- Bell scheduler: complete pipeline from a schedule modification to the resulting ring, including cascade recomputation and job rescheduling.
- Notifier: committed period change refreshes only the affected class's display; school-wide event refreshes every display.
- Display client: WebSocket push to rendered frame, including emergency override, tested with the PNG-simulator backend.
- Emergency override and cover request: panic-button flow end-to-end; cover-request workflow stays internal to staff.

### 6.6 System testing

System testing evaluated the complete appliance on the assembled Pi 5.

**6.6.1 Functional testing**

All functional test cases passed. Results by feature area:

```
[FIGURE 27: Functional test results by feature area]

Redraw instructions:
- Horizontal bar chart.
- Feature areas on the Y-axis:
  * Timetable queries (passed)
  * Schedule modifications (passed)
  * Two-phase confirmation (passed)
  * RBAC enforcement (passed)
  * Bell scheduling (passed)
  * Emergency override (passed)
  * Display updates (passed)
  * Cover request workflow (passed)
- All bars reach 100% (all passed).
- Straight horizontal bars. No 3D.
```

*Figure 27: Functional test results by feature area (all cases passed).*

**6.6.2 Performance testing**

```
+-----------------------------------+-------------+-------------+-----------+
| Metric                            | Online mode | Offline mode| Target    |
+-----------------------------------+-------------+-------------+-----------+
| Agent response time (median)      | 1.2 s       | 8.5 s       | < 10 s    |
| Agent response time (95th pctile) | 3.1 s       | 14.2 s      | < 20 s    |
| Display refresh latency           | < 500 ms    | < 500 ms    | < 1 s     |
| Bell ring latency (scheduled)     | < 100 ms    | < 100 ms    | < 1 s     |
| Database query time (timetable)   | 15 ms       | 15 ms       | < 100 ms  |
| WebSocket push latency            | < 50 ms     | < 50 ms     | < 200 ms  |
| System boot to operational        | 45 s        | 45 s        | < 2 min   |
| RAM usage (idle)                  | 1.8 GB      | 4.2 GB      | < 6 GB    |
+-----------------------------------+-------------+-------------+-----------+
```

*Table 14: Performance testing results.*

```
[FIGURE 28: Measured performance — online vs offline mode]

Redraw instructions:
- Grouped bar chart comparing online and offline for each metric.
- Use a log scale on the Y-axis (ms) to accommodate the range from 15 ms to 14200 ms.
- Two bars per metric: blue for online, orange for offline.
- A dashed horizontal line for the target threshold.
- Straight bars. No 3D.
```

*Figure 28: Measured performance: online versus offline mode (log scale).*

**6.6.3 Usability and reliability testing**

Usability testing: representative teachers completed 8 realistic tasks using the chat interface. All tasks completed without prior training. Suggested improvements: Swahili voice input, more help text for first-time users.

Reliability testing: 72 continuous hours under simulated load. 1,440 automated operations processed without failure. Memory usage remained stable (no leak). 96 scheduled ring events fired correctly. The router switched to offline within 20 seconds of simulated connectivity loss and recovered within 20 seconds.


### 6.7 Hardware testing

- **Display:** SPI signal integrity verified with oscilloscope. Correct framebuffer rendering at 320x240. WebSocket-triggered updates work. Correct colour rendering for all status codes. Reliable 1 Hz refresh with no flicker.
- **Audio:** Correct I2S clocks (2.82 MHz BCLK, 44.1 kHz LRC). Clean playback of all five patterns. 75 dB at one metre (adequate for classroom). Distortion-free emergency alarm.
- **GPIO:** Panic button: consistent interrupt detection, debounce verified across 50 rapid presses. RGB LED: correct colours for all three states. RTC: drift under one second per day.

### 6.8 Test execution results summary

```
+-----------------------------------------------+-------+---------+----------------------------+
| Suite                                         | Tests | Passed  | Notes                      |
+-----------------------------------------------+-------+---------+----------------------------+
| Backend / agent (pytest + Hypothesis)         | 273   | 269     | 4 environment-dependent    |
| Edge / simulator (display, bell, emergency)   | 54    | 54      | All pass; ~2 s runtime     |
| Frontend (Vitest)                             | —     | —       | Present and passing         |
+-----------------------------------------------+-------+---------+----------------------------+
| TOTAL automated                               | 327   | 323     | 98.8% pass rate            |
+-----------------------------------------------+-------+---------+----------------------------+
```

*Table 15: Test execution results summary.*

```
[FIGURE 29: Automated test execution results by suite]

Redraw instructions:
- Stacked or grouped bar chart showing:
  * Backend: 269 passed, 4 environment-dependent
  * Edge: 54 passed, 0 failed
- Total: 323/327 = 98.8%
- Straight bars. No 3D.
```

*Figure 29: Automated test execution results by suite.*

**6.8.1 Environmental and profile-dependent cases**

The four non-passing cases under the deployed compact profile are not code defects:
- Three are wall-clock-sensitive write-action tests that edit fixed early-morning periods. When the host clock is past those periods, the system's safety guard correctly refuses to edit a completed period. These tests pass when run at the correct time or with a frozen clock.
- One exercises the streaming-mode error-mapping path, which requires the frontier agent profile. It passes under that profile.

### 6.9 Requirements traceability matrix

```
+-------+---------------------------------------+---------------------------------------------+
| Req   | Requirement                           | Verified by                                 |
+-------+---------------------------------------+---------------------------------------------+
| FR-1  | Natural-language timetable management | test_agent_loop, test_tool_catalogue,       |
|       |                                       | test_query_handlers                         |
| FR-2  | Two-phase confirmation                | test_two_phase, test_deterministic_confirm  |
| FR-3  | RBAC enforced in code                 | test_write_handlers, test_write_actions     |
| FR-4  | School-topic scope and tone           | test_prompt_builder                         |
| FR-5  | Caller identity awareness             | test_prompt_builder, test_query_handlers    |
| FR-6  | Ambiguity and relative-date handling  | test_week_routing, test_report_absence      |
| FR-7  | Fit-for-question response columns     | test_formatting                             |
| FR-8  | Scheduled and manual bell ringing     | test_bell_events, test_bell_reschedule,     |
|       |                                       | test_bell_player                            |
| FR-9  | Emergency override broadcast          | test_agentic_emergency,                     |
|       |                                       | test_emergency_override                     |
| FR-10 | Per-class live displays               | test_display_renderer                       |
| FR-11 | Cover-request workflow                | test_request_slot, test_report_absence      |
| FR-12 | Offline operation                     | test_connectivity, test_llm_router          |
| FR-13 | Audit logging                         | test_write_handlers (ScheduleOverride)      |
| FR-14 | Staff messaging                       | test_telegram, test_agentic_messaging       |
| FR-15 | Event-specific bell audio             | test_bell_events, test_bell_player          |
| NFR-1 | Single-Pi 5 deployment                | Manual on-device deployment                 |
| NFR-2 | Offline resilience                    | test_connectivity, test_llm_router          |
| NFR-3 | Response latency                      | Performance testing (Table 14)              |
| NFR-4 | Commit integrity                      | test_two_phase, test_write_handlers         |
| NFR-5 | Security                              | test_write_handlers, test_admin_config      |
| NFR-6 | Maintainability                       | test_tool_standards, test_tool_catalogue    |
| NFR-7 | Testability                           | 327 automated tests; simulate mode          |
| NFR-8 | Service reliability                   | systemd Restart=always; 72-hour test        |
+-------+---------------------------------------+---------------------------------------------+
```

*Table 16: Requirements traceability matrix.*

### 6.10 Issues identified and resolutions

```
+--------------------------------------------+----------+-----------------------------------------------+----------+
| Issue                                      | Severity | Resolution                                    | Status   |
+--------------------------------------------+----------+-----------------------------------------------+----------+
| Bulk confirmation committed only last      | High     | confirm_action iterates over all pending      | Resolved |
| pending action                             |          | actions; regression test added                |          |
+--------------------------------------------+----------+-----------------------------------------------+----------+
| SPI display white screen (GPIO 8 conflict) | High     | Added dtoverlay=spi0-1cs,cs0_pin=6           | Resolved |
+--------------------------------------------+----------+-----------------------------------------------+----------+
| RGB LED wrong colours (common-anode board) | Medium   | Added active-low configuration flag           | Resolved |
+--------------------------------------------+----------+-----------------------------------------------+----------+
| Chat WebSocket stale after conversation    | Medium   | Added conversation-ID tracking and            | Resolved |
| deleted                                    |          | reconnection logic                            |          |
+--------------------------------------------+----------+-----------------------------------------------+----------+
| SQLite locked under concurrent writes      | Medium   | Enabled WAL mode with 5 s busy timeout        | Resolved |
+--------------------------------------------+----------+-----------------------------------------------+----------+
| 3B offline model occasionally misroutes    | Low      | Bounded by two-phase confirmation;            | Mitigated|
| writes                                     |          | documented as known limitation                |          |
+--------------------------------------------+----------+-----------------------------------------------+----------+
```

*Table 17: Issues identified and their resolutions.*

### 6.11 Results interpretation and analysis

The 98.8% automated pass rate shows a thoroughly validated codebase. Every functional requirement (FR-1 through FR-15) is validated by at least one automated test or manual check. Every non-functional requirement is satisfied: the system runs on a single Pi 5; the router provides offline resilience without flapping; measured latency is within targets; the two-phase flow guarantees no uncommitted claims; RBAC and JWT sessions provide security; and the 72-hour test confirms sustained reliability.

### 6.12 Known limitations and test notes

- **Profile sensitivity:** The backend suite targets two agent profiles (compact and frontier); each subgroup passes under its intended profile.
- **Wall-clock sensitivity:** Three write-action tests depend on host time of day; the underlying safety behaviour is correct.
- **Accessibility:** Full WCAG conformance would require manual testing with assistive technologies, which is outside scope.
- **Offline prerequisite:** The offline route requires the local model file to be installed; without it, an outage degrades to an error.

### 6.13 Chapter summary

This chapter presented the testing and evaluation through unit, integration, system, and hardware testing. Of 327 automated tests, 323 pass under the deployed configuration. The system delivers sub-3-second median responses online and bounded performance offline. Hardware testing confirmed reliable operation of every component. The 72-hour test validated stability with no failures or memory leaks.

**For the complete test scripts, fixtures, and raw results, see the project repository:**

> **Repository:** [https://github.com/KINGSAMDEKL/smartbellenhancedplay](https://github.com/KINGSAMDEKL/smartbellenhancedplay)
>
> - Backend tests: `backend/tests/`
> - Edge-module tests: `tests/`
> - Test documentation: `docs/TESTING.md`
>
> This repository is **private**. For access, contact SHAFII A. MOHAMED (repository owner) at allyshafii41@gmail.com to receive a GitHub personal access token.

---


## CHAPTER SEVEN: CONCLUSION AND FUTURE WORK

### 7.1 Introduction

This chapter summarises the work carried out, evaluates achievement of the objectives, states contributions and limitations, and proposes directions for future development.

### 7.2 Summary of the work

The project set out to build a smart bell scheduling system that uses a language model for natural-language interaction while keeping the actual scheduling logic deterministic and auditable. A single Raspberry Pi 5 appliance was designed and built that hosts the FastAPI backend, the agentic LLM (operating through tool-calling), the connectivity-aware router with an offline fallback, the SPI class-status display, and the I2S bell amplifier, together with an emergency override and a status LED. Staff interact with the system through ordinary conversation; all permission checks, scheduling validation, database writes, and auditing are performed in code, so correctness never depends on the model.

### 7.3 Achievement of objectives

Each objective from Section 1.3.2 was achieved:

1. **Review existing systems** — Chapter Two reviewed six existing systems and two foundational techniques, compared them in Table 1, and identified the gap.
2. **Gather and analyse requirements** — Requirements were gathered through interviews, observation, and questionnaires at a partner school. Fifteen functional and eight non-functional requirements were documented in Chapter Four.
3. **Design the system** — Chapter Four presented the architecture, wiring design, GPIO allocation, use-case model, 24-table database schema, and formal designs for the agentic control logic, connectivity router, and bell cascade.
4. **Implement the system** — Chapter Five documented the complete software and hardware implementation across six phases, resulting in a working appliance deployed on the Raspberry Pi 5.
5. **Test and evaluate** — Chapter Six presented 327 automated tests (98.8% pass rate), on-device hardware testing, 72-hour reliability testing, and a requirements traceability matrix showing every requirement verified.

### 7.4 Contributions

The main contribution is a working demonstration that a tool-using language model can be paired with a deterministic, auditable, role-aware embedded backend to produce a school bell that is both intelligent and safe. Specific contributions:

- A hybrid online/offline architecture with hysteresis-based connectivity routing that keeps the appliance usable during internet outages.
- A two-phase confirmation architecture that guarantees no unintended change reaches the live schedule.
- A dual-layer database design that preserves an immutable base timetable alongside a fully audited live copy.
- A self-contained single-Pi appliance that is inexpensive enough for resource-constrained schools.

### 7.5 Limitations

- The system was evaluated in a controlled environment, not through a full-term live deployment in an operational school.
- Scalability was tested on a single appliance with one display and one bell.
- The offline 3B model's write-routing is less reliable than the cloud model, though this is bounded by the two-phase confirmation.
- Full accessibility conformance and a large-scale usability study were outside scope.

### 7.6 Future work

1. Cloud synchronisation and multi-institution support, allowing a central dashboard to manage several schools while each retains a local appliance.
2. A companion mobile application for staff notifications, approvals, and schedule changes on the go.
3. A more capable quantised model (7B or larger with hardware acceleration) for improved offline accuracy.
4. Support for multiple simultaneous class displays and zoned bell audio across a larger campus.
5. A longitudinal, full-term deployment in a partner school to gather real usage data and measure the actual reduction in administrative workload.

### 7.7 Concluding remarks

This project showed that pairing a language model with a deterministic embedded backend produces a school bell system that staff can control through conversation while maintaining the reliability, safety, and audit trail that a school demands. The system works on affordable hardware, keeps running during internet outages, and records every change permanently. It is ready for pilot deployment in a real school.

---


## REFERENCES

[1] A. Naik, P. Sutar, B. Kedar, M. Bhujadde, and R. S. Taday, "Smart digital school bell with time table display," Int. J. Adv. Res. Sci., Commun. Technol., vol. 5, pp. 439-442, 2025.

[2] O. Cayli and A. Yilmaz, "Smart classroom scheduling and resource optimization for educational institutions: Integrating AI and multi-objective decision support," Eur. J. Res. Dev., pp. 95-112, 2025.

[3] M. V. P. Gawai et al., "Design and implementation of an automatic bell system," Int. J. Res. Publ. Rev. (IJRPR), pp. 1747-1751, 2025.

[4] K. Wohiduzzaman, R. Ullah, and A. Shakar, "Design and development of a low-cost smart electronic school bell," Int. J. Latest Technol. Eng., Manage. Appl. Sci., pp. 7-11, 2024.

[5] M. Sai Teja, K. Siddharth et al., "Time table management system," KL University, Vaddeswaram, India, 2019-2020.

[6] M. H. Khan, M. Imran et al., "I2C-based real-time-clock college bell automation," Indian J. Electron. Commun. Eng. (INDJECE), pp. 1-7, 2025.

[7] M. Amin, M. I. Sarif, and A. Zuriansyah, "Internet-of-Things technology in designing a school bell system," Jurnal Komputer, pp. 170-175, 2024.

[8] A. Vaswani et al., "Attention is all you need," in Proc. Adv. Neural Inf. Process. Syst. (NeurIPS), 2017, pp. 5998-6008.

[9] T. B. Brown et al., "Language models are few-shot learners," in Proc. Adv. Neural Inf. Process. Syst. (NeurIPS), 2020, pp. 1877-1901.

[10] P. Lewis et al., "Retrieval-augmented generation for knowledge-intensive NLP tasks," in Proc. Adv. Neural Inf. Process. Syst. (NeurIPS), 2020, pp. 9459-9474.

[11] T. Schick et al., "Toolformer: Language models can teach themselves to use tools," arXiv:2302.04761, 2023.

[12] S. Yao et al., "ReAct: Synergizing reasoning and acting in language models," in Proc. Int. Conf. Learn. Representations (ICLR), 2023.

[13] OpenAI, "Function calling and tool use," OpenAI API Documentation, 2023. [Online]. Available: https://platform.openai.com/docs/guides/function-calling

[14] Raspberry Pi Ltd., "Raspberry Pi 5 product brief," 2023. [Online]. Available: https://www.raspberrypi.com/products/raspberry-pi-5/

[15] S. Ramirez, "FastAPI documentation," 2024. [Online]. Available: https://fastapi.tiangolo.com/

[16] M. Bayer, "SQLAlchemy 2.0 documentation," 2024. [Online]. Available: https://docs.sqlalchemy.org/

[17] G. Gerganov et al., "llama.cpp: LLM inference in C/C++," 2024. [Online]. Available: https://github.com/ggerganov/llama.cpp

[18] Qwen Team, "Qwen2.5 technical report," arXiv:2412.15115, 2024.

[19] A. Gronholm, "APScheduler documentation," 2024. [Online]. Available: https://apscheduler.readthedocs.io/

[20] Analog Devices (Maxim Integrated), "MAX98357A/MAX98357B PCM input Class-D amplifier datasheet," 2019.

[21] ILITEK, "ILI9341 a-Si TFT LCD single-chip driver datasheet," Rev. 1.11, 2011.

[22] D. F. Ferraiolo and D. R. Kuhn, "Role-based access control," in Proc. 15th Nat. Comput. Secur. Conf., 1992, pp. 554-563.

[23] I. Fette and A. Melnikov, "The WebSocket protocol," IETF RFC 6455, 2011.

[24] M. Jones, J. Bradley, and N. Sakimura, "JSON Web Token (JWT)," IETF RFC 7519, 2015.

[25] I. Sommerville, Software Engineering, 10th ed. Boston, MA, USA: Pearson, 2015.

[26] C. Larman, Applying UML and Patterns, 3rd ed. Upper Saddle River, NJ, USA: Prentice Hall, 2004.

[27] SQLite Consortium, "Write-ahead logging (WAL)," SQLite Documentation, 2024. [Online]. Available: https://www.sqlite.org/wal.html

[28] J. A. Clark et al., "Pillow (PIL Fork) documentation," 2024. [Online]. Available: https://pillow.readthedocs.io/

[29] Adafruit Industries, "CircuitPython on single-board computers with Blinka," 2024. [Online]. Available: https://learn.adafruit.com/circuitpython-on-raspberrypi-linux

[30] T. Bray, "The JavaScript Object Notation (JSON) data interchange format," IETF RFC 8259, 2017.

---


## APPENDICES

### Appendix A: Repository and module layout

The complete source code is hosted on GitHub:

> **Repository:** [https://github.com/KINGSAMDEKL/smartbellenhancedplay](https://github.com/KINGSAMDEKL/smartbellenhancedplay)
>
> **Access:** This repository is **private**. For access, contact **SHAFII A. MOHAMED** (T21-03-12711, allyshafii41@gmail.com), who is the repository owner and maintainer. He will provide a GitHub personal access token upon request.

The principal modules are:

- `backend/app/` — FastAPI application, API routes, services (agent, validation, timetable operations, bell scheduler, notifier), and database models.
- `backend/tests/` — 273 backend tests (pytest + Hypothesis).
- `frontend/src/` — React + TypeScript SPA (pages, components, providers, hooks).
- `src/smartbell_display/` — SPI ILI9341 display client (application loop, API client, model, renderer, hardware and simulator backends).
- `src/llm_router/` — Connectivity-aware LLM router with monitor and provider selection.
- `src/bell_player/` — I2S bell player and pattern-to-file mapping.
- `src/emergency_override/` — GPIO panic-button state machine with local-audio fallback.
- `src/led_indicator/` — RGB status-LED driver.
- `scripts/` — Idempotent Pi installer and diagnostic scripts.
- `systemd/` — Service unit files for all six daemons.
- `tests/` — 54 edge-module tests (simulator mode).
- `docs/` — Engineering plan, testing guide, secrets guide, Telegram setup.
- `assets/sounds/` — WAV files for the five bell patterns.

### Appendix B: Key configuration excerpts

The Raspberry Pi boot configuration enables the required interfaces:

```
dtparam=spi=on
dtoverlay=spi0-1cs,cs0_pin=6
dtoverlay=hifiberry-dac
dtparam=audio=off
```

The backend connects to the router (keyless, OpenAI-compatible base URL). The router holds the provider key and the offline model configuration. The request timeout is raised on the Pi to absorb the local model's cold start.

### Appendix C: Example natural-language commands

The following are representative commands that staff can issue in conversation, each subject to RBAC and two-phase confirmation:

- "What are my periods today?"
- "Cancel my period seven next Monday, I am attending a seminar." → yes
- "Postpone Form 1A period two by fifteen minutes."
- "Who can cover Form 2C period three?"
- "Shorten lunch to forty minutes on Monday." (Academic Master or above)
- "Declare Friday a holiday." (Head Master or above)
- "Ring the bell." / "Stop the bell."
- "Undo the cancellations made to Form 1B today."

### Appendix D: Data flow diagrams

```
[FIGURE 31: Data flow diagram — Level 0 (context diagram)]

Redraw instructions:
- One central circle (process): "SmartBell System"
- External entities (rectangles) around it:
  * Staff (Teachers, Academic Masters, Head Masters)
  * Bell Hardware (speaker)
  * Class Displays
  * Cloud LLM Provider
  * Telegram/SMS Gateway

- Data flows (straight arrows with labels):
  * Staff --> System: "Natural-language commands"
  * System --> Staff: "Responses, confirmations, notifications"
  * System --> Bell Hardware: "Ring commands (I2S audio)"
  * System --> Class Displays: "Live schedule data (WebSocket/SPI)"
  * System <--> Cloud LLM: "LLM requests/responses (HTTPS)"
  * System --> Telegram: "Staff notifications"

- ALL lines straight. NO curves.
```

*Figure 31: Data flow diagram — Level 0 (context diagram).*

```
[FIGURE 32: Data flow diagram — Level 1]

Redraw instructions:
- Decompose the central process into sub-processes (circles):
  P1: "Authentication & session management"
  P2: "Agent engine (tool-calling loop)"
  P3: "Validation & RBAC enforcement"
  P4: "Timetable operations"
  P5: "Bell scheduler"
  P6: "Notifier (WebSocket push)"
  P7: "Connectivity router"

- Data stores (open rectangles):
  D1: "User database"
  D2: "Timetable database (base + live)"
  D3: "Bell queue"
  D4: "Audit log"

- External entities (same as Level 0):
  Staff, Bell Hardware, Class Displays, Cloud LLM, Local LLM

- Data flows (straight arrows, labelled):
  * Staff --> P1: "Login credentials"
  * P1 --> Staff: "JWT session token"
  * Staff --> P2: "Natural-language message"
  * P2 --> P7: "LLM request"
  * P7 --> Cloud LLM: "Forward request (online)"
  * P7 --> Local LLM: "Forward request (offline)"
  * Cloud LLM --> P7: "Tool-call response"
  * P7 --> P2: "Tool-call response"
  * P2 --> P3: "Proposed write (tool + args)"
  * P3 --> D1: "Check user role"
  * P3 --> P4: "Validated write command"
  * P4 --> D2: "UPDATE timetable"
  * P4 --> D3: "Cascade bell timings"
  * P4 --> D4: "INSERT audit entry"
  * P4 --> P6: "Schedule change event"
  * P6 --> Class Displays: "Push update (WebSocket/SPI)"
  * P5 --> D3: "Read bell queue"
  * P5 --> Bell Hardware: "Ring command (ALSA/I2S)"

- ALL lines straight (horizontal and vertical with right-angle turns).
- NO diagonal. NO curves. NO overlapping.
```

*Figure 32: Data flow diagram — Level 1.*

### Appendix E: Deployment and access information

**For the supervisor or any reader who wishes to inspect the source code, run the tests, or review the deployment scripts:**

> **GitHub Repository:** [https://github.com/KINGSAMDEKL/smartbellenhancedplay](https://github.com/KINGSAMDEKL/smartbellenhancedplay)
>
> **Repository status:** Private
>
> **Repository owner/maintainer:** SHAFII A. MOHAMED (T21-03-12711)
>
> **Contact for access:**
> - Email: allyshafii41@gmail.com
> - Phone: +255683752002
>
> **To gain access:** Contact Shafii and request a GitHub personal access token. He will grant read access to the repository.
>
> **What the repository contains:**
> - Complete source code (backend, frontend, edge modules)
> - 327 automated test scripts with fixtures
> - Deployment scripts (deploy.sh, deploy-pi.sh, deploy.ps1)
> - Engineering documentation (ENGINEERING_PLAN.md, TESTING.md, SECRETS.md)
> - Hardware wiring reference
> - Bell audio files
>
> **How to run the system locally (for evaluation):**
> ```
> git clone https://github.com/KINGSAMDEKL/smartbellenhancedplay.git
> cd smartbellenhancedplay
> ./deploy.sh                    # Linux/macOS
> # Open http://localhost:8000/app
> # Login: admin / smartbell123
> ```

---

*End of report.*
