```{=latex}
\begin{titlepage}
\centering
{\large THE UNIVERSITY OF DODOMA\par}
\vspace{2pt}
{\large THE COLLEGE OF INFORMATICS AND VIRTUAL EDUCATION\par}
\vspace{2pt}
{\normalsize DEPARTMENT OF COMPUTER SCIENCE AND ENGINEERING (CSE)\par}
\vspace{28pt}
{\normalsize FINAL YEAR PROJECT REPORT\par}
\vspace{28pt}
{\large\bfseries LLM-INTEGRATED AUTONOMOUS SMART BELL SCHEDULING SYSTEM FOR DYNAMIC AND REAL-TIME SCHEDULE MANAGEMENT\par}
\vspace{20pt}
{\normalsize PROGRAM: BSc-CE\par}
\vspace{6pt}
{\normalsize\bfseries GROUP 13\par}
\vspace{16pt}
{\small
\begin{tabular}{c l l l}
\textbf{S/N} & \textbf{Full Name} & \textbf{Reg. No.} & \textbf{Phone}\\[2pt]
1 & SHAFII A. MOHAMED & T21-03-12711 & +255683752002\\
2 & AMON P. LUTHER & T22-03-13837 & +255747928086\\
3 & FRANCISCO J. MASOTA & T22-03-11786 & +255757753191\\
4 & BALELE S. BALELE & T22-03-08174 & +255750802240\\
5 & DARIA COSMAS & T22-03-01747 & +255692357183\\
\end{tabular}\par}
\vspace{24pt}
{\normalsize SUPERVISOR: Mr. MWESIGA TEGAMBWAGE\par}
\vspace{6pt}
{\normalsize SIGNATURE: \dotfill\par}
\vspace{18pt}
{\normalsize ACADEMIC YEAR: 2025/2026\par}
\vfill
\end{titlepage}
\pagenumbering{roman}
```

# DECLARATION AND CERTIFICATION {.unnumbered}

We, the undersigned members of Group 13, declare that this final year project report titled "LLM-Integrated Autonomous Smart Bell Scheduling System for Dynamic and Real-Time Schedule Management" is our own original work and has not been submitted, in whole or in part, for any degree or examination in this or any other university. Where we have used the ideas or words of others, we have cited them in the text and listed them in the references.

**Signatures of the group members:**

SHAFII A. MOHAMED (T21-03-12711) &nbsp;&nbsp; Signature: ...................... Date: ..................

AMON P. LUTHER (T22-03-13837) &nbsp;&nbsp; Signature: ...................... Date: ..................

FRANCISCO J. MASOTA (T22-03-11786) &nbsp;&nbsp; Signature: ...................... Date: ..................

BALELE S. BALELE (T22-03-08174) &nbsp;&nbsp; Signature: ...................... Date: ..................

DARIA COSMAS (T22-03-01747) &nbsp;&nbsp; Signature: ...................... Date: ..................

**Certification by the supervisor:**

This is to certify that this final year project report has been submitted for examination with my approval as the university supervisor.

Mr. Mwesiga Tegambwage

Signature: .............................. Date: ..............................

Department of Computer Science and Engineering, The University of Dodoma.

# ACKNOWLEDGEMENTS {.unnumbered}

We thank Almighty God for the health and strength that carried us through our studies and this project.

We are grateful to our supervisor, Mr. Mwesiga Tegambwage. He guided the work from the start, told us plainly when our output fell short, and held us to a standard worth submitting. His direction kept the project on course when deadlines were tight.

We also thank Dr. Claret Victor and Dr. Mustafa H. Mohsini. Dr. Victor's questions made us rethink several early design choices that would have failed in practice. Dr. Mohsini's experience with embedded systems saved us weeks of debugging during hardware integration.

Our lecturers in the Department of Computer Science and Engineering gave us the foundation this project rests on. Our classmates tested early prototypes, reported bugs, and suggested improvements that found their way into the final build. Finally, we thank our parents and families, who paid fees, put up with late nights, and never stopped believing we would finish.

# ABSTRACT {.unnumbered}

Schools run on their timetable. Lessons, breaks, examinations, and assemblies all begin and end with the bell, yet most schools still ring it by hand or drive it from a fixed-schedule IoT controller that cannot adapt when a teacher is absent, a period has to move, or an emergency happens. The result is lost time, late communication, and extra work for the office.

This project designed and built an autonomous smart bell scheduling system that runs on a single Raspberry Pi 5 (8 GB). The appliance hosts a FastAPI backend, an agentic large language model that acts through tool-calling, a connectivity-aware router that chooses between a cloud model and a local model according to internet availability, a 2.8-inch ILI9341 SPI display that shows live class status, and a MAX98357A I2S amplifier that drives the bell speaker.

Staff work with the system by talking to it. A teacher can type or say "postpone my period three by ten minutes" or "declare Friday a holiday", and the system reads the request, checks it against the scheduling rules and the caller's permissions, writes the change, recomputes every downstream bell time, refreshes the displays, and records the action for audit. The model never touches the database. It only proposes a function call, which the backend validates and runs. The online mode gives fast, accurate answers from a large cloud model; the offline mode keeps the school running on a local 3B model during an internet outage. Both modes are part of the design, not optional extras.

The work followed an iterative, risk-driven development method across six phases. It was built with Python 3.11, FastAPI, SQLAlchemy, SQLite, llama.cpp, and a React and TypeScript frontend, together with the Raspberry Pi 5, the ILI9341 display, the MAX98357A amplifier and speaker, an RGB status LED, an emergency push-button, and a real-time clock. We wrote 357 automated tests; 353 pass under the deployed configuration (98.9 per cent), and the appliance ran for 72 hours without failure on the assembled hardware. Measured on the Pi 5 alone, the local 3B model answers in about 8.5 seconds at the median, which is usable for an outage fallback but shows why an on-board AI accelerator would be needed for fast, high-quality offline reasoning. The system rings on time, enforces role-based access control in code, handles schedule changes through ordinary language, and keeps the software and hardware in step. Against fixed-schedule controllers it adds real-time adjustment, spoken and typed control, offline continuity, and a complete audit trail.

```{=latex}
\tableofcontents
\listoffigures
\listoftables
\clearpage
```

# LIST OF ABBREVIATIONS {.unnumbered}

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
| DAC | Digital-to-Analogue Converter |
| DFD | Data Flow Diagram |
| ER | Entity-Relationship |
| FR | Functional Requirement |
| GGUF | GPT-Generated Unified Format |
| GPIO | General-Purpose Input/Output |
| GPU | Graphics Processing Unit |
| I2C | Inter-Integrated Circuit |
| I2S | Inter-IC Sound |
| IoT | Internet of Things |
| JSON | JavaScript Object Notation |
| JWT | JSON Web Token |
| KV | Key-Value (cache) |
| LLM | Large Language Model |
| LRC | Left-Right Clock (I2S word select) |
| NFR | Non-Functional Requirement |
| NPU | Neural Processing Unit |
| ORM | Object-Relational Mapping |
| RAG | Retrieval-Augmented Generation |
| RBAC | Role-Based Access Control |
| REST | Representational State Transfer |
| RTC | Real-Time Clock |
| SBC | Single-Board Computer |
| SLM | Small Language Model |
| SPI | Serial Peripheral Interface |
| TFT | Thin-Film Transistor (display) |
| TOPS | Tera-Operations Per Second |
| TPU | Tensor Processing Unit |
| UML | Unified Modeling Language |
| WAL | Write-Ahead Logging |
| WCAG | Web Content Accessibility Guidelines |
| WS | WebSocket |

```{=latex}
\clearpage
\pagenumbering{arabic}
```

# INTRODUCTION

## 1.1 Background of the study

Time keeps a school in order. Lessons, breaks, examinations, assemblies, and games all start and stop on the bell, so the bell is one of the most coordination-critical instruments in the building. When it is late, wrong, or silent, the whole institution loses time.

Timetables change often. A teacher falls ill on Tuesday morning and the Form 2 science double has to be covered or moved. Rain floods the assembly ground, morning assembly is cancelled, and period one starts early. The head teacher shortens lunch to fit an afternoon examination. Each of these needs someone to update the schedule, tell the affected staff, and make sure the change actually reaches the physical bell. Done by hand, this invites mistakes, messages arrive late, and office staff spend time on coordination that could go to teaching or to students.

Schools in Tanzania and similar settings today use one of two methods. The first is fully manual: a prefect or guard watches the clock and presses a switch. It is slow and easy to get wrong. The second is an IoT bell controller, usually a microcontroller such as an Arduino, ESP32, or PIC wired to a relay and a buzzer and loaded with the week's timetable. These ring on time, but they follow a fixed programme that is hard to change. A non-technical teacher cannot edit them when a period moves, they give staff and students no feedback about what changed, they keep no record of who changed what, and they cannot react on their own when something unexpected happens.

Progress in large language models over the last few years has opened a way to close this gap. A modern language model can take an instruction in ordinary English or Swahili, work out what the person wants, pull out the details, and produce a structured function call that a backend can carry out [8], [9], [11]. Since 2023 the field has moved past chatbots that only answer questions towards *agentic* systems: models that plan, call tools, observe the result, and act again until a task is done [11], [13]. Pairing such a model with an embedded controller that owns the timetable, the bell hardware, and the classroom displays gives a school something new: staff can talk to it in plain language, while the code underneath keeps the results correct, safe, and on the record.

This project designed and built that kind of system. It is a single Raspberry Pi 5 appliance that hosts the whole application, the backend, the agentic model, the class display, and the bell, and works both online and offline [14].

## 1.2 Problem statement

Bell scheduling in most schools depends on either manual operation or a fixed-schedule IoT controller. Manual systems are slow, error-prone, and inflexible. IoT controllers automate the ringing but run from a pre-programmed timetable: a non-technical staff member cannot change them in the moment, and they cannot reschedule on their own when a teacher is absent, a period changes, or an emergency arises. Both approaches communicate changes slowly, execute them inconsistently, and add work for administrators.

What is missing is a system that can take scheduling instructions in natural language, check and apply them against a live timetable, ring the bell at the right times, update the classroom displays, and keep a full audit trail, while staying usable during an internet outage and cheap enough for a resource-constrained school.

## 1.3 Objectives of the project

**1.3.1 Main objective**

To develop an LLM-integrated autonomous smart bell scheduling system for dynamic and real-time schedule management in educational institutions.

**1.3.2 Specific objectives**

1. To review existing smart bell and timetable-scheduling systems and identify their strengths, limitations, and the gap this project addresses.
2. To gather and analyse the system requirements through interviews, observation, and questionnaires at a partner school.
3. To design the hardware and software using appropriate engineering diagrams and formal models.
4. To implement a working appliance that manages and executes bell schedules in real time through natural-language interaction.
5. To test and evaluate the system against its functional and non-functional requirements.

## 1.4 Scope and limitations

**1.4.1 Scope**

The project covers the integration of a large language model for natural-language interaction with the timetable and bell, real-time execution of schedules on a single Raspberry Pi 5, and prototype hardware consisting of a class-status display, an amplified bell, an emergency override, and a status LED. Evaluation used a representative secondary-school timetable based on the CIVE Secondary School structure. Both online and offline operating modes are in scope and are treated as required parts of the system: the online mode uses a cloud model for fast, accurate answers, and the offline mode uses a local 3B model when the internet is down.

**1.4.2 Limitations**

The system was evaluated in a controlled laboratory rather than through a full-term deployment in a live school. Scalability testing was limited to one Pi 5 with a single display and a single bell. The project deals only with scheduling and bell execution; it is not a complete student-information or school-management system. These limits are examined again, with their engineering causes, in Section 7.5.

## 1.5 Significance of the project

The appliance is low-cost and self-contained, which suits schools where reliable internet cannot be assumed, as is common across Tanzania and neighbouring countries. Because staff manage the timetable by talking to it, a school does not need a dedicated technical administrator. The offline mode means the school keeps working during an outage, which matters for a safety-relevant device like a bell. Every change is checked before it is applied, cascaded through the downstream bell times, and recorded permanently, so the office has a complete history of who changed what, when, and why.

## 1.6 Potential customers, competitors and target market

The primary customers are primary and secondary schools, colleges, and training centres. The main competitors are conventional IoT bell controllers, which ring from a fixed timetable but offer no real-time adjustment, no natural-language interaction, and no audit logging. The target market is schools that currently schedule by hand and have the most to gain from an automated, adaptive system that cuts administrative work and prevents missed or wrong bells.

## 1.7 Organization of the report

Chapter Two reviews the literature on automated bell systems, timetable scheduling, tool-using language models, and on-device AI inference, and states the gap. Chapter Three sets out the engineering methodology, the development phases, the requirements and risk work, and the tools used. Chapter Four presents the design: requirements, engineering assumptions, architecture, hardware, database, model selection, and the agentic control logic. Chapter Five documents the software and hardware implementation, the reality of running a model on the edge, integration, deployment, and the challenges met along the way. Chapter Six presents the testing strategy, results, and evaluation. Chapter Seven concludes with the achievements, contributions, limitations, future work, and recommendations.

# LITERATURE REVIEW

## 2.1 Introduction

This chapter reviews the work most relevant to the project. It covers the key concepts, traditional and IoT bell systems, intelligent scheduling, tool-using and agentic language models, and the practical question of running a model on a small computer. It closes with a comparison of existing systems and a statement of the gap.

## 2.2 Key concepts and terminology

**Smart bell system.** A programmable device that automates a school bell. Ring times, durations, and weekly schedules can be programmed, and the device may work over wired or wireless links. It replaces the hand-operated bell and is used in schools, factories, and offices [1], [4].

**Large language model (LLM).** A machine-learning model trained on large text corpora with the transformer architecture [8]. After pre-training, such models are tuned to follow instructions through supervised fine-tuning and reinforcement learning from human feedback. Instruction-tuned models can call external functions, so they can act on structured systems rather than only describe them [11], [12].

**Small language model (SLM).** A language model small enough to run on modest hardware, typically between one and about eight billion parameters. Recent SLMs such as Qwen2.5-3B [18], Phi-3-mini [31], Llama-3.2-3B [32], and Gemma-2-2B [33] follow instructions and call tools well enough for narrow tasks, which makes them the practical choice for offline, on-device use.

**Agentic system.** A system in which a language model does not just answer but plans and acts. It chooses a tool, supplies arguments, reads the result, and decides the next step, looping until the task is finished [11], [13]. The model supplies the reasoning; the surrounding code supplies the tools, the checks, and the execution.

**Schedule-management system.** Software that manages time, appointments, and resource allocation against availability and constraints. It is used in education, healthcare, and business.

**Real-time clock (RTC).** A battery-backed timekeeping chip that holds accurate wall-clock time independently of the host's power state, so scheduled events still fire correctly after a reboot or power cut [6].

## 2.3 Language models, tool-calling and agentic systems

The transformer [8] replaced recurrence with self-attention, which made it possible to train on very large corpora and to capture long-range dependencies. Scaling the architecture produced models that can carry out a task from a plain description and a few examples, without task-specific retraining [9]. For a system that has to read free-form staff instructions, this matters: it removes the need to hard-code every way a person might phrase a scheduling request.

A language model on its own only generates text. It cannot change a database or guarantee that its answer is correct. Three techniques bridge that gap. Retrieval-augmented generation [10] grounds the output in retrieved documents; it is good for question-answering but is read-only. Fine-tuning adapts the weights to a narrow task, but it is slow to iterate and ties the model to fixed behaviour. Tool-calling [11], [12] gives the model a set of typed functions and lets it choose which to call, and with what arguments, in response to a request; the ReAct pattern [13] extends this by interleaving reasoning with tool actions.

This project uses tool-calling because it draws a clean line between the model's job and the system's job. The model interprets intent. The code validates arguments, enforces permissions, executes the change, and writes the audit record. The linguistically hard part goes to the model; correctness stays in the code.

Since 2023 the practical framing of these systems has shifted from "chatbot" to "agent". An agent is expected to complete a multi-step task, not just reply once, and to do so by calling tools against real systems. For a bell scheduler this is the right model: "find a cover for Form 2C period three and tell the class" is a sequence of tool calls (look up the period, find a free teacher, check for conflicts, assign the cover, notify the class), not a single question. The strength of the agentic approach is also its risk: an agent that can act can act wrongly, which is why this project keeps every state-changing action behind code-level validation and an explicit human confirmation (Section 4.13).

## 2.4 Requirements for an agentic system to work reliably

Building an agent that behaves well on modest hardware is an engineering problem in its own right, and the literature and our own testing point to a small set of conditions that have to hold. We list them here because they shaped the design in Chapter Four.

- **A typed, well-described tool interface.** The model can only be as reliable as the function schema it is given. Each tool needs a clear name, a short description, and typed parameters, so the model can match intent to the right call. Vague or overlapping tools cause misrouting, especially on smaller models.
- **Validation and permissions outside the model.** The model's output is a proposal, not a command. Arguments must be range-checked and permission-checked in code before anything is committed, so a wrong or malicious instruction cannot corrupt the schedule.
- **A bounded reasoning loop.** An agent that calls tools in a loop must have a hard cap on iterations and a timeout, or a confused model can loop forever. This is both a correctness and a cost control.
- **Explicit confirmation for state changes.** Because a model can misread intent, a write should be previewed and confirmed before it commits. This turns an occasional model error into a harmless "no" from the user rather than a wrong bell.
- **Enough model capability for tool-calling.** Not every small model can follow a tool schema. The model must reliably emit valid function-call JSON and pick the correct tool; below a certain capability this breaks down, which narrows the field of usable offline models (Section 4.14).
- **A latency and memory budget.** On an embedded device, the model competes with the rest of the system for CPU and RAM. The design has to fit the model, its key-value cache, and the application inside the available memory, and accept the resulting response time. This is where an AI accelerator changes what is possible, as discussed next.

## 2.5 On-device AI inference and the need for accelerators

Running a language model offline on a single-board computer is bounded by arithmetic, memory bandwidth, and memory size, not by cleverness. The Raspberry Pi 5 uses a quad-core Arm Cortex-A76 CPU with no dedicated neural accelerator, so every layer of the model is computed on general-purpose cores. Generating each token requires reading all of the model's weights from memory, which makes decode speed largely a function of memory bandwidth. Quantisation helps: storing weights at about four bits each (the Q4_K_M scheme used by llama.cpp [17]) roughly quarters both the memory footprint and the bytes moved per token compared with 16-bit weights, at a small accuracy cost. Even so, a 3B model on the Pi 5 CPU decodes only a handful of tokens per second, and a longer reply takes several seconds (Section 5.3). A 7B or larger model, which would answer more accurately, is slower still and strains the 8 GB memory budget once the operating system and application are accounted for.

This is the core hardware limitation of an offline, CPU-only design, and it is why dedicated inference accelerators exist. A neural processing unit (NPU) or edge tensor processor performs the matrix multiplications of a model in fixed-function hardware at far higher throughput per watt than a general CPU. Devices such as the Hailo-8 M.2 accelerator [34], the Google Coral Edge TPU [35], and single-board computers with an integrated NPU like the NVIDIA Jetson Orin Nano [36] deliver from several to dozens of tera-operations per second, enough to run larger models at interactive speed offline. The Raspberry Pi 5 exposes a PCIe lane precisely so that an accelerator such as the Hailo-8 can be attached. This project runs on the CPU alone to keep the prototype cheap and self-contained, and treats the accelerator as the clear upgrade path for high-quality offline inference (Sections 5.3 and 7.7).

## 2.6 Related works

Cayli and Yilmaz [2] proposed LMSOPT, a scheduling and optimisation system that combines LSTM demand forecasting with constraint programming, genetic algorithms, and Tabu search. It optimises scheduling decisions algorithmically but has no natural-language interface and no conversational assistant.

Gawai and colleagues [3] built an automatic bell around an Arduino/ESP32 with an RTC module. It rings on time but has no network connectivity, cannot take dynamic schedule changes, and has no intelligence.

Amin and colleagues [7] built an IoT school bell on an ESP8266 with cloud storage and a web and mobile interface. It improved manageability but depends on stable Wi-Fi, sends no device notifications, and breaks where connectivity is intermittent.

Khan, Imran and colleagues [6] developed a college bell on an ESP32 with an LCD, a relay, and a buzzer driven by an I2C RTC. It rings precisely on time but cannot take dynamic changes, has no intelligence, and offers only a thin user interface.

Sai Teja and colleagues [5] built a timetable-management system (XAMPP, NetBeans, MySQL) that generates and displays a semester timetable, but once published it cannot be edited dynamically by teachers or students.

Wohiduzzaman and colleagues [4] designed a low-cost bell on a PIC16F877A with an RTC and an LCD, a speaker in each classroom, and a microphone for head-teacher broadcasts. Despite its low cost it cannot handle dynamic changes and has no AI.

On the foundational side, Vaswani and colleagues [8] introduced the transformer, Lewis and colleagues [10] proposed retrieval-augmented generation, and Schick and colleagues [11] and Yao and colleagues [13] demonstrated tool-calling and the ReAct pattern. We are not aware of prior work that applies these techniques to dynamic school-bell scheduling on a self-contained embedded appliance.

## 2.7 Comparative analysis of existing systems

Table \ref{tbl:compare} compares the reviewed systems against this work across the capabilities that matter for a school bell. A tick (Y) means the capability is present and a cross (N) means it is absent.

| Capability | Gawai [3] | Wohiduzzaman [4] | Khan [6] | Amin [7] | Cayli [2] | This work |
|---|:--:|:--:|:--:|:--:|:--:|:--:|
| Automated ringing | Y | Y | Y | Y | N | Y |
| Dynamic rescheduling | N | N | N | N | Y | Y |
| Natural-language control | N | N | N | N | N | Y |
| Offline operation | Y | Y | Y | N | N | Y |
| Audit trail | N | N | N | N | N | Y |
| Live class display | N | N | N | N | N | Y |
| Emergency override | N | N | N | N | N | Y |
| AI / LLM integration | N | N | N | N | Y (ML) | Y (LLM) |
| Role-based access control | N | N | N | N | N | Y |
| Self-contained appliance | Y | Y | Y | N | N | Y |

: Comparative analysis of existing bell and scheduling systems against the proposed system.\label{tbl:compare}

## 2.8 Research gap

The existing systems fall into two groups. The first (Gawai [3], Wohiduzzaman [4], Khan [6], Amin [7]) automates the ringing but runs from a fixed schedule: it cannot adjust when circumstances change and has no intelligent interface. The second (Cayli [2]) applies machine learning to scheduling decisions but targets classroom resource allocation, not real-time bell control, and still has no conversational interface.

No existing work brings together, in one appliance, natural-language schedule management through a language model, deterministic and auditable real-time bell execution, live class displays that update at once, offline continuity through a local model, and role-based access control enforced in code rather than by the model. This project fills that gap.


# METHODOLOGY

## 3.1 Introduction

This chapter sets out how the SmartBell system was engineered. It describes the overall engineering design process, the reasons for choosing an iterative and risk-driven development method over the alternatives, and the structure of each development phase. It then covers the requirements engineering work, the hardware and software co-design approach, the modelling methods and the trade-off technique used to justify design choices, the implementation practices, and the verification and validation strategy. The chapter also records the risk management, the engineering assumptions and constraints that bounded the design, the tools used, and the quality standards applied. It closes by mapping each specific objective to the activities and outputs that satisfy it.

## 3.2 The engineering design process

The project was run as an engineering design exercise, not only a programming task. The team worked through the standard design stages: understand the problem and its context, elicit and specify requirements, generate and evaluate candidate solutions, produce a detailed design, build it, then verify and validate the result against the requirements. Because the system spans software, an embedded computer, and analogue and digital hardware, these stages were not run once from start to finish. They were repeated over several phases, so that lessons from building and testing one part fed back into the design of the next. The remainder of this chapter describes how that process was organised and controlled.

## 3.3 Methodology selection and justification

Three development methodologies were weighed before one was chosen.

The **waterfall** model moves once through requirements, design, implementation, testing, and maintenance. It was rejected because this project involves hardware and software developed together, and because the behaviour of a language-model agent cannot be fully specified in advance. The hardware was not all available at the start, and the agent's tool design could only be settled once testing showed which tools the model used correctly. A single forward pass would have forced a complete specification before any code was written, which is not realistic here.

**Agile Scrum** organises work into fixed sprints with a product owner and daily stand-ups. Its focus on incremental delivery is useful, but the ceremony around it, sprint planning, backlog grooming, and a formal product-owner role, does not fit a five-person student team delivering a single system against a fixed academic deadline with no external customer changing requirements mid-stream.

**Iterative and incremental development**, enriched with the risk-first thinking of Boehm's spiral model [38], was chosen. The project is divided into phases, each producing a tested, working increment; at the end of each phase the team reviews the outcome, addresses the highest remaining risk, and feeds corrections into the next phase. This suited the work for four reasons. It let hardware and software proceed in parallel, because each hardware module could be exercised in a software simulator until the physical part arrived. It absorbed the uncertainty of working with a language model, whose tool-calling behaviour was refined across iterations. It produced a testable deliverable at each phase, giving the supervisor clear checkpoints and early warning of slippage. And it matched a system made of well-separated modules (backend, agent, router, display, bell) that could each be built and proven before integration.

## 3.4 The iterative development lifecycle

Each phase runs the same internal cycle: **plan** the deliverable and its inputs; **design** the diagrams, schemas, and interfaces; **implement** the code or assemble the hardware; **test** against the phase's acceptance criteria; and **review** what worked, what did not, and what must change next. The highest-risk item is tackled earliest within each phase, following the spiral principle, so that a fatal problem surfaces while there is still time to react. Figure \ref{fig:iterative} shows the model. The phases ran in sequence for their primary deliverable but overlapped in practice; the display phase and the bell phase, for example, ran partly together because they are independent hardware subsystems.

![The iterative, risk-driven development process. Each phase produces a tested increment, and the review at the end of each phase feeds the next.](iterative.png){#fig:iterative width=70%}

## 3.5 Phase breakdown and deliverables

The work was split into six phases. Table \ref{tbl:phases} lists each phase with its duration, main activities, and deliverable.

| Phase | Name | Duration | Main activities | Deliverable |
|---|---|---|---|---|
| 1 | Backend and database | 3 weeks | Schema design, FastAPI setup, SQLAlchemy models, base-to-live week generation, seed data, authentication, RBAC | Timetable queryable over REST; seeded demo school; authentication and RBAC working |
| 2 | Agentic model layer | 4 weeks | Tool catalogue, agent loop, two-phase confirm, validation service, audit logging, prompt design | Chat can query and modify the schedule; writes require confirmation before commit |
| 3 | Connectivity-aware router | 2 weeks | Router proxy, health monitor, hysteresis logic, local llama.cpp integration, per-request fallback | Chat works online and falls back offline within 20 s |
| 4 | Display client (SPI) | 2 weeks | Pillow renderer, WebSocket subscriber, simulator backend, colour coding, emergency display | 2.8-inch panel shows live class status; updates on push |
| 5 | Bell subsystem (I2S) | 2 weeks | WAV generation, ALSA config, bell-player client, cascade wiring to scheduler | Bells ring on schedule with correct patterns; cascade works |
| 6 | Integration and deployment | 3 weeks | Full assembly, GPIO wiring, emergency override and LED, systemd services, installer, 72-hour test | Complete appliance on the Pi 5; 72-hour reliability test passed; services start on boot |

: Development phases, activities, and deliverables.\label{tbl:phases}

## 3.6 Requirements engineering

Requirements were treated as a distinct engineering activity with four steps: elicitation, analysis, specification, and validation, following the intent of ISO/IEC/IEEE 29148 [40].

**Elicitation** used three complementary methods so that findings from one could be checked against another. Table \ref{tbl:reqmethods} lists them. Interviews captured what staff need and who is allowed to do what; observation measured how the current manual process actually behaves; and a questionnaire tested whether staff would accept a chat-based tool and in which language.

| Method | Participants | What was gathered | Output |
|---|---|---|---|
| Semi-structured interviews | 2 head teachers, 3 academic masters, 1 secretary | Pain points; how often the schedule changes; types of change; who may make each change | Pain-point list; change-frequency data; change types; role hierarchy |
| Observation | Research team (5 members) | How the manual bell is run; time to communicate a change; error frequency | Process notes; timing data; error log |
| Questionnaire | 12 teachers, 4 admin staff | Willingness to use a chat tool; preferred language; most valued features | Acceptance data; language preference; feature ranking |

: Requirement-gathering methods and participants.\label{tbl:reqmethods}

**Analysis** turned the raw findings into decisions. The main findings were that the schedule changes three to five times a week, usually because of teacher absence or a swap; that only the head teacher and academic master may make school-wide changes while an ordinary teacher may change only their own periods; that communicating a change by walking between classrooms takes fifteen to thirty minutes; that fourteen of sixteen respondents (87.5 per cent) would use a chat tool that behaved like a messaging app; and that ten of sixteen (62.5 per cent) preferred English, four preferred Swahili, and two were comfortable with either. These fed directly into the five-level access hierarchy, the natural-language interface, the live displays that remove the need to walk between rooms, and the Swahili-aware confirmation words ("ndiyo", "sawa").

**Specification** recorded the result as fifteen functional requirements and eight non-functional requirements, each with a unique identifier for traceability (Chapter Four, Tables \ref{tbl:fr} and \ref{tbl:nfr}). **Validation** checked the specification back against the interview notes with the academic master before design began, to confirm the rules and roles were captured correctly.

## 3.7 Hardware and software co-design

Because the appliance is one device made of software and hardware, the two were designed together rather than in sequence. Three practices held them in step. First, the interfaces between software and hardware, the display state contract, the bell ring events, and the GPIO map, were defined early and treated as fixed points that both sides built towards. Second, every hardware-facing module was written with a software simulation mode, so that the software could be finished and tested before the physical parts arrived and so that automated tests could run on a laptop with no hardware attached. Third, the memory budget of the whole device was tracked as a shared constraint from the start, because the language model, the backend, and the display client all draw on the same 8 GB (Section 5.7). This co-design is what allowed Phases 1 to 3 (software) and Phases 4 to 5 (hardware) to overlap without the two drifting apart.

## 3.8 Design methods and modelling tools

The design was expressed through standard engineering models before it was coded. Use-case modelling defined the actors and their interactions with the system. Entity-relationship diagrams fixed the database schema, including the dual-layer structure of an immutable base timetable, an editable live copy, and an append-only audit log, before any table was created. State-machine diagrams formalised the bell scheduler, the emergency override, and the connectivity-aware router, defining every state, transition, and guard. Flowcharts described the overall operational flow and the two-phase confirmation. Block and architecture diagrams showed the physical and logical structure. Data-flow diagrams at Level 0 and Level 1 showed how data moves between external entities and the internal processes. All diagrams follow academic drawing standards: straight orthogonal connectors, clear arrow direction, no overlapping lines, and captions placed below the figure rather than inside it.

## 3.9 Design trade-off methodology

Where more than one hardware or architectural option was viable, the choice was made with a scored trade-off matrix rather than by preference. The candidate options formed the columns and the evaluation criteria formed the rows; each option was scored against each criterion, and the scores were compared to justify the decision on record. This method was applied to the display interface (Section 5.6), the audio output method (Section 5.6), the model integration approach (Section 5.2), and the offline model choice (Section 4.14). Recording the trade-off this way means each decision can be defended and revisited if the constraints change.

## 3.10 Implementation approach

Two practices ran through the whole build. **Simulation-first development**, described in Section 3.7, meant every hardware module had a software backend that produced the same outputs (a PNG frame for the display, a played file for the bell), so the full application could be exercised without hardware. **A single source of truth for the tool definitions** meant the agent's tools were defined once, in one Python data structure that is at the same time the model's function schema and the executor's validation specification. This stops the model's view of a tool and the code's view of it from drifting apart when tools are added or changed, which is a common source of agent bugs.

## 3.11 Verification and validation strategy

Verification (building the system right) and validation (building the right system) were planned as a layered test strategy that mirrors the V-model [39]: each level of design has a matching level of test. Unit tests check individual functions and modules against the detailed design, with the language model mocked so the tests are deterministic and need no network. Integration tests check that modules work together against the architectural design (router with backend, scheduler with bell player, notifier with display). System tests exercise the complete appliance on the Raspberry Pi 5 against the requirements, combining automated scenarios with manual on-device checks. Hardware tests verify the electrical behaviour with an oscilloscope and multimeter and confirm sustained operation over a 72-hour run. The quantitative results of this strategy are in Chapter Six, and the test scripts are in the project repository.

## 3.12 Risk management

The highest project risks were identified at the start and reviewed at each phase boundary, with the riskiest item scheduled earliest inside its phase. Table \ref{tbl:risk} is the risk register that guided this. Each risk records its likely impact and the mitigation that was put in place; the outcomes of these mitigations appear in Chapters Five and Six.

| Risk | Impact | Mitigation |
|---|---|---|
| Hardware parts arrive late | Blocks hardware phases | Simulation mode for every hardware module; software built and tested first |
| Offline model too slow or inaccurate on the Pi | Poor offline experience | Quantised 3B model; two-phase confirm bounds errors; accelerator identified as upgrade path |
| Model misreads intent and makes a wrong change | Wrong bell; lost trust | Validation and RBAC in code; explicit confirm before any commit |
| Internet drops during use | Chat stops working | Connectivity-aware router with automatic offline fallback |
| Concurrent writes corrupt the timetable | Data loss | SQLite WAL mode; cascade runs inside one transaction |
| Memory exhaustion on the 8 GB Pi | Crashes under load | Shared memory budget tracked from the start; model loaded only when needed |
| Scope creep beyond a bell scheduler | Deadline missed | Scope fixed in Section 1.4; extras deferred to future work |

: Project risk register and mitigations.\label{tbl:risk}

## 3.13 Engineering assumptions and constraints

The design rests on a set of stated engineering assumptions and works within fixed constraints. Making these explicit lets a reader judge where the results hold and where they would need rechecking. The main assumptions are that a single Raspberry Pi 5 (8 GB) is the compute platform and that no dedicated AI accelerator is fitted in the prototype; that mains power is available, with the RTC and systemd auto-restart covering short interruptions; that the school follows a weekly period-based timetable of the CIVE Secondary School form; that internet is available most of the time but not always, which is why both online and offline modes are required; that staff interact in English or Swahili through text or speech; that the number of concurrent users is small (a single school office), so a single SQLite database is sufficient; and that physical access to the appliance is limited to authorised staff. The binding constraints are the 8 GB memory ceiling, the CPU-only inference path, the cost target that keeps the device affordable for a resource-constrained school, and the fixed academic deadline. These assumptions and constraints are referred to again where they shape a specific design or limit a result.

## 3.14 Tools and technologies used

Table \ref{tbl:tools} lists the tools and technologies used, grouped by purpose.

| Category | Tool / technology | Purpose |
|---|---|---|
| Programming language | Python 3.11 | Backend, agent, router, display client, bell player |
| Web framework | FastAPI + Uvicorn | REST API and WebSocket server |
| Database | SQLAlchemy 2.0 + SQLite (WAL) | ORM and persistence |
| Scheduler | APScheduler | Bell-ring jobs and weekly timetable generation |
| Cloud model | OpenAI-compatible hosted provider | Online reasoning |
| Local model | llama.cpp + Qwen2.5-3B (Q4_K_M) | Offline reasoning on the Pi |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS | Web single-page application |
| Display rendering | Pillow, Adafruit Blinka, lgpio | SPI panel rendering |
| Audio | ALSA (aplay), I2S overlay | Bell playback through the MAX98357A |
| Testing | pytest, Hypothesis, Vitest | Automated test suites |
| Version control | Git and GitHub | Source-code management |
| Hardware target | Raspberry Pi 5 (8 GB), Raspberry Pi OS Lite 64-bit | Deployment platform |
| Diagramming | draw.io | System and engineering diagrams |
| Documentation | Markdown, LaTeX (final PDF) | Report and engineering plan |

: Tools and technologies used in the project.\label{tbl:tools}

## 3.15 Quality assurance and standards

Quality was maintained by convention and by measurement. The code follows a service-oriented layout with a single source of truth for tool definitions, so responsibilities are separated and specifications cannot drift. Requirements carry identifiers that are traced through to tests in a traceability matrix (Section 6.9). The automated suites run on every change, and the target was a pass rate above 95 per cent with the edge modules testable without hardware. Diagrams follow academic drawing standards, and the report follows the university's formatting rules. Security practices, code-enforced access control, hashed passwords, and masked secrets, were treated as requirements rather than afterthoughts (Chapter Four).

## 3.16 Methodology mapped to objectives

Table \ref{tbl:objmap} maps each specific objective to the methods used and the outputs that satisfy it.

| Obj | Objective | Method / activity | Output |
|---|---|---|---|
| 1 | Review existing systems | Literature search, critical comparison | Chapter 2; Table \ref{tbl:compare} |
| 2 | Gather and analyse requirements | Interviews, observation, questionnaire; analysis and validation | Chapter 4, Section 4.2; Tables \ref{tbl:fr}, \ref{tbl:nfr} |
| 3 | Design hardware and software | UML, ER, state machines, DFDs, trade-off matrices | Chapter 4; design figures |
| 4 | Implement the system | Iterative build over six phases; simulation-first; hardware assembly | Chapter 5; working appliance; source repository |
| 5 | Test and evaluate | Unit, integration, system, and hardware testing; 72-hour run | Chapter 6; 327 tests; traceability matrix; performance data |

: Development methods and outputs mapped to the specific objectives.\label{tbl:objmap}


# SYSTEM DESIGN

## 4.1 Introduction

This chapter presents the design of the SmartBell system. It states the functional and non-functional requirements, records the engineering assumptions and constraints that bound the design, lists the hardware and software requirements, and then presents the architecture, the hardware design, the database, the offline model choice, and the agentic control logic. The diagrams follow academic drawing standards, with straight connectors, clear arrow direction, and captions below each figure.

## 4.2 Functional and non-functional requirements

**4.2.1 Functional requirements.** Table \ref{tbl:fr} lists the fifteen functional requirements. Each has an identifier used for traceability in Chapter Six.

| ID | Requirement |
|---|---|
| FR-1 | The system shall accept natural-language commands for timetable queries and modifications. |
| FR-2 | Every write shall require explicit confirmation before it commits (two-phase preview and confirm). |
| FR-3 | Role-based access control shall be enforced in code: teachers may change only their own periods; academic masters may change any period; head masters may declare school-wide events. |
| FR-4 | The assistant shall keep to school-scheduling topics and hold a professional tone. |
| FR-5 | The assistant shall know the caller's identity and role, address them by name, and apply the correct permissions. |
| FR-6 | The system shall handle ambiguous and relative dates (for example "next Monday", "my period after lunch"). |
| FR-7 | A query response shall show only the columns relevant to the question. |
| FR-8 | The bell shall ring automatically at scheduled times and on manual command. |
| FR-9 | An emergency override shall sound a continuous alarm and alert every display, even if the backend is down. |
| FR-10 | A per-class live display shall show the current period, a countdown, and the next event, updating in real time. |
| FR-11 | The system shall support a cover-request workflow for teacher absence. |
| FR-12 | The system shall operate offline on a local model when the internet is unavailable. Both modes are required. |
| FR-13 | Every schedule change shall be logged permanently with the actor, timestamp, old value, and new value. |
| FR-14 | The system shall send staff notifications through Telegram and/or SMS when relevant changes occur. |
| FR-15 | Distinct bell patterns shall mark period transitions, breaks, lunch, assembly, and emergencies. |

: Functional requirements of the SmartBell system.\label{tbl:fr}

**4.2.2 Non-functional requirements.** Table \ref{tbl:nfr} lists the non-functional requirements with measurable targets.

| ID | Requirement | Measurable target |
|---|---|---|
| NFR-1 | Single-device deployment | Whole system runs on one Pi 5 |
| NFR-2 | Offline resilience | Continues operating within 20 s of connectivity loss |
| NFR-3 | Response latency | Median under 3 s online; under 15 s offline |
| NFR-4 | Data integrity | No write commits without explicit confirmation |
| NFR-5 | Security | JWT sessions, hashed passwords, secrets masked in API and UI |
| NFR-6 | Maintainability | Single-source tool catalogue; no spec/implementation drift |
| NFR-7 | Testability | Over 95 per cent automated pass rate; edge modules testable without hardware |
| NFR-8 | Reliability | Services auto-restart on crash; 72 hours of continuous operation without failure |

: Non-functional requirements and measurable targets.\label{tbl:nfr}

## 4.3 Engineering assumptions and design constraints

The design follows the assumptions and constraints stated in Section 3.13. The ones that bear most on this chapter are these: the platform is a single Raspberry Pi 5 (8 GB) with no AI accelerator fitted; inference runs on the CPU; the school uses a weekly period-based timetable; internet is usually but not always available, so both online and offline modes are required; and the whole system, the model, its cache, the backend, and the display client, must fit inside the 8 GB memory budget. These points drive the architecture that follows, in particular the choice of a quantised 3B offline model (Section 4.14) and the connectivity-aware router (Section 4.12.2).

## 4.4 Hardware and software requirements

**4.4.1 Hardware.** Raspberry Pi 5 (8 GB); 2.8-inch ILI9341 SPI TFT display (320 x 240); MAX98357A I2S Class-D amplifier; 4-ohm, 3 W speaker; ML2020 RTC battery; official 27 W USB-C supply; official active cooler; 64 GB A2 microSD card; momentary panic push-button; 5 mm common-cathode RGB LED; resistors (220 ohm, 100 ohm x2); capacitors (1000 uF, 470 uF, 0.1 uF x3); FR4 perfboard, headers, and jumper wire.

**4.4.2 Software.** Raspberry Pi OS Lite 64-bit (Bookworm); Python 3.11; FastAPI 0.115+; SQLAlchemy 2.0; SQLite 3 (WAL); APScheduler; llama.cpp; Qwen2.5-3B-Instruct GGUF (Q4_K_M); Node.js 18+; React 18, TypeScript 5, Vite, Tailwind CSS; ALSA utilities; Git.

## 4.5 System architecture

The appliance is organised as one process group on a single board. Figure \ref{fig:block} gives the block view, and Figure \ref{fig:arch} the full architecture. Staff reach the system through a web single-page application or a Telegram bot; requests enter the FastAPI backend, which owns the database and the coordinator logic; the agent proposes tool calls that the backend validates and runs; the connectivity-aware router places model requests with either the cloud model or the local model; and the coordinator drives the display, the bell, and the status LED.

![System block diagram of the SmartBell appliance.](block.png){#fig:block width=85%}

![Full system architecture of the SmartBell appliance.](arch.png){#fig:arch width=90%}

## 4.6 System components

Figure \ref{fig:component} shows the layered component structure. The design separates four domains so that intelligence and correctness never mix.

![Layered component diagram showing the four domains and the coordinator state machines.](component.png){#fig:component width=85%}

The **hardware domain** holds the physical parts (display, amplifier and speaker, RGB LED, panic button, RTC); they carry no logic and only respond to signals. The **boundary layer** holds the drivers that translate between abstract commands and electrical signals: the SPI driver for the display, the I2S/ALSA driver for audio, the GPIO driver for the button and LED, and the WebSocket layer for browser displays. The **coordinator layer** holds the deterministic, model-independent logic: the agent engine that manages the tool loop and conversation state, the bell scheduler that fires ring events by the clock, the emergency override that watches the panic button, and the notifier that broadcasts changes. The **software domain** holds the language model, cloud or local, which interprets requests and proposes function calls but never touches the database.

## 4.7 Deployment view

Figure \ref{fig:deploy} shows how the running system is deployed on the board as a set of systemd services that start on boot and restart on failure. Keeping each concern (router, backend, bell, display, emergency, messaging) in its own service means one failing component does not take down the others.

![Deployment diagram of the services running on the Raspberry Pi 5.](deployment.png){#fig:deploy width=80%}

## 4.8 System flow

Figure \ref{fig:sysflow} shows the operational flow of a request from staff input through interpretation, validation, execution, and feedback. Figure \ref{fig:fullflow} expands this into the full system flow, including the offline path and the bell cascade.

![System operational flowchart.](sysflow.png){#fig:sysflow width=70%}

![Full system flowchart including the offline path and bell cascade.](fullflow.png){#fig:fullflow width=85%}

## 4.9 Hardware design and wiring

All parts attach to one Raspberry Pi 5; no separate microcontroller is used. Figure \ref{fig:wiring} shows the wiring, and Table \ref{tbl:gpio} gives the GPIO allocation.

![Hardware wiring and interconnection diagram of the appliance.](wiring.png){#fig:wiring width=85%}

| GPIO | Signal | Component | Function |
|---|---|---|---|
| 8 | CE0 | ILI9341 | SPI chip-select |
| 9 | MISO | ILI9341 | SPI data in |
| 10 | MOSI | ILI9341 | SPI data out |
| 11 | SCLK | ILI9341 | SPI clock |
| 24 | DC | ILI9341 | Data/command select |
| 25 | RST | ILI9341 | Display reset |
| 18 | BCLK | MAX98357A | I2S bit clock |
| 19 | LRC | MAX98357A | I2S left-right clock |
| 21 | DIN | MAX98357A | I2S data in |
| 27 | Red | RGB LED | Red channel |
| 22 | Green | RGB LED | Green channel |
| 23 | Blue | RGB LED | Blue channel |
| 26 | Input | Panic button | Emergency input (pull-up) |

: Raspberry Pi 5 GPIO pin allocation.\label{tbl:gpio}

## 4.10 Use-case model

Figure \ref{fig:usecase} shows the actors and their interactions. The human actors are the Teacher, Academic Master, Head Master, and System Administrator; the Bell Scheduler daemon is an automated actor that fires ring events without human input.

![Use-case diagram of the SmartBell system.](usecase.png){#fig:usecase width=75%}

## 4.11 Database design

The database separates an immutable base timetable from an editable live copy. The base timetable holds the official weekly schedule and is not changed during normal running. At the start of each week a job builds the live timetable from the base, and all runtime changes (postponements, cancellations, swaps, substitutions) apply to the live copy only. Every change is recorded in the audit tables with the actor, timestamp, and reason; the audit trail is append-only. Figure \ref{fig:schema} shows the schema layering and Figure \ref{fig:er} the entity-relationship model. The database has 24 tables in five logical groups, summarised in Table \ref{tbl:dbtables}.

![Database schema: base template, live data, and audit layers.](schema.png){#fig:schema width=80%}

![Entity-relationship diagram of the database (24 tables in five groups).](er.png){#fig:er width=90%}

| Group | Representative tables | Purpose |
|---|---|---|
| People | User, UserSettings | Staff accounts, roles, credentials, preferences |
| School | SchoolClass, Room, Subject, TeachingAssignment | Classes, rooms, subjects, and who teaches what |
| Timetable | TimetableEntry, TimetableVersion, ActiveWeekTimetable, NextWeekTimetable | Base (immutable) and live editable timetables |
| Bell | BellSlot, ActiveBellQueue, NextWeekBellQueue | Base bell skeleton and live bell queues |
| Ops and audit | ScheduleOverride, CommandLog, Conversation, Message, Device, AgentMemory, AgentReminder, ScheduledAgentTask, StaffMessage, SubstituteOutcome, AppSetting | Dynamic changes, command log, chat, devices, agent memory, and configuration |

: Database schema, 24 tables in five logical groups.\label{tbl:dbtables}

## 4.12 Design of the agentic control logic

The agentic subsystem was designed against the reliability conditions set out in Section 2.4. The two that shape the control logic most are validation outside the model and explicit confirmation of writes.

**4.12.1 Two-phase preview and confirm.** Every write follows two phases. In the preview phase the agent interprets the request and proposes a change; the backend validates the arguments, checks permissions, and shows the caller what will happen, but does not commit. In the confirm phase the caller says "yes", "confirm", "ndiyo", or "sawa", and only then does the backend commit the change, cascade the bell timings, push updates, and write the audit entry. A "no" or "cancel" discards the pending action. This guarantees the assistant never claims a change that did not commit. Figure \ref{fig:agentloop} shows the loop.

![Agent loop with two-phase preview and confirmation.](agent_twophase.png){#fig:agentloop width=75%}

Role-based access control is checked in code before a write is even previewed. The system defines five roles, each inheriting the rights of the one below it, as shown in Figure \ref{fig:rbac}. Because the check is in code, security does not depend on the model behaving well.

![Role-based access-control ladder; each role inherits the rights of the role below it.](rbac.png){#fig:rbac width=60%}

**4.12.2 Connectivity-aware routing.** The router sits between the backend and the model and exposes one OpenAI-compatible endpoint, deciding internally whether to forward each request to the cloud or the local model. A background monitor probes the cloud provider every ten seconds, and hysteresis stops it flapping: two consecutive failures are needed to switch offline, and two consecutive successes to switch back. Even while online, a per-request safety net falls back to the local model if a single request times out. Both modes are required parts of the system: the cloud gives fast, accurate answers, and the local 3B model keeps the school running during an outage. Figure \ref{fig:routersm} shows the router state machine and Figure \ref{fig:routerflow} the routing flow.

![Connectivity-aware router state machine with hysteresis.](router_sm.png){#fig:routersm width=70%}

![Connectivity-aware router decision flowchart.](router_flow.png){#fig:routerflow width=70%}

**4.12.3 Bell-cascade timing.** When a period is postponed, shortened, or cancelled, every later period that day must shift. The cascade is computed in one pass: for each slot from the change position to the end of the day, the new start equals the previous slot's end and the new end equals the new start plus the slot's duration. It runs inside the same database transaction that commits the originating change, so the timetable is never left inconsistent. Figure \ref{fig:bellsm} shows the scheduler state machine and Figure \ref{fig:bellflow} the scheduler flow.

![Bell scheduler state machine.](bell_sm.png){#fig:bellsm width=65%}

![Bell scheduler flowchart.](bell_flow.png){#fig:bellflow width=70%}

**4.12.4 Emergency override.** The emergency path is deliberately independent of the model and, as far as possible, of the backend. Figure \ref{fig:emergsm} shows its state machine and Figure \ref{fig:emergflow} its flow. Pressing the panic button sounds the alarm and alerts every display; if the backend is unreachable, the subsystem still sounds the alarm locally.

![Emergency-override state machine.](emergency_sm.png){#fig:emergsm width=65%}

![Emergency-override flowchart.](emergency_flow.png){#fig:emergflow width=70%}

## 4.13 Selection of the offline model

The offline model is constrained by Section 4.3: it must fit the memory budget alongside the application, run on the CPU at a usable speed, and still call tools reliably. These rule out both very large models (too slow, too big) and the smallest models (unreliable at tool-calling). Four candidate small models were compared, as summarised in Table \ref{tbl:candidates}.

| Model | Params | Q4 memory | Tool-calling on CPU | Verdict |
|---|---|---|---|---|
| TinyLlama-1.1B | 1.1B | ~0.7 GB | Unreliable; often emits malformed calls | Reject |
| Gemma-2-2B | 2.6B | ~1.7 GB | Fair, but weaker multi-tool routing | Reject |
| Phi-3-mini | 3.8B | ~2.3 GB | Good reasoning; larger footprint and slower decode | Runner-up |
| Llama-3.2-3B | 3.2B | ~2.0 GB | Good; slightly weaker on our tool schema in testing | Runner-up |
| Qwen2.5-3B-Instruct | 3.1B | ~3.0 GB (Q4_K_M working set) | Reliable function-call JSON; best tool routing in our tests | Chosen |

: Comparison of candidate offline models against the project constraints.\label{tbl:candidates}

Qwen2.5-3B-Instruct [18] was chosen for three reasons. First, in our testing it produced valid function-call JSON and selected the correct tool more consistently than the other 2B to 3B candidates against our 23-tool schema, which is the single most important property for an agent (Section 2.4). Second, at Q4_K_M quantisation [17] it fits the memory budget with room for the key-value cache and the application. Third, it is openly available in GGUF form and runs directly under llama.cpp on the Pi. Phi-3-mini and Llama-3.2-3B were kept as runners-up: both are capable, but Phi-3-mini's larger footprint decodes more slowly on the CPU, and Llama-3.2-3B was slightly weaker on our specific tool schema during testing. The scored trade-off across the full set of criteria is shown in Figure \ref{fig:llmmatrix}.

![Offline model selection matrix across the evaluation criteria.](llm_matrix.png){#fig:llmmatrix width=75%}

## 4.14 Package structure

Figure \ref{fig:pkgdep} shows the dependency structure of the software packages. The dependencies point one way, from the edge clients and the agent towards the backend services and the database, so that the deterministic core has no dependency on the model or the hardware clients.

![Package dependency diagram of the software.](package_dep.png){#fig:pkgdep width=80%}

## 4.15 Chapter summary

This chapter specified the functional and non-functional requirements, recorded the engineering assumptions and constraints, and presented the architecture, the layered components, the deployment view, the hardware wiring, the use-case model, and the dual-layer 24-table database. It justified the choice of Qwen2.5-3B as the offline model against stated constraints and alternatives, and formalised the agentic control logic: two-phase confirmation, code-level RBAC, connectivity-aware routing, the bell cascade, and the independent emergency path. Chapter Five describes how this design was built.


# SYSTEM IMPLEMENTATION

## 5.1 Introduction

This chapter documents how the design of Chapter Four was built into working software and hardware. The build followed the six phases of Section 3.5, each producing an independently testable increment. Figure \ref{fig:gantt} shows the phases across the project timeline. The chapter covers the software, the reality of running a model on the edge, the frontend, the hardware, integration, deployment, and the main challenges met and how they were resolved.

![Implementation phases across the project timeline.](gantt.png){#fig:gantt width=85%}

Development was done on laptops running Python 3.11 under Visual Studio Code, with Git and GitHub for version control. Every hardware-facing module has a simulation mode, so the whole application could be built and tested before hardware was connected. The deployment target is a Raspberry Pi 5 (8 GB) running 64-bit Raspberry Pi OS Lite. Table \ref{tbl:stack} lists the technology stack.

| Layer | Technology | Role |
|---|---|---|
| Language | Python 3.11 | Backend, agent, router, display client |
| Web framework | FastAPI + Uvicorn (ASGI) | REST API and WebSocket server |
| ORM / database | SQLAlchemy 2.0 + SQLite (WAL) | Timetable, bell queue, audit |
| Scheduler | APScheduler | Bell-ring jobs, weekly generation |
| Cloud model | Hosted OpenAI-compatible provider | Online reasoning |
| Local model | llama.cpp + Qwen2.5-3B (Q4_K_M) | Offline reasoning |
| Model routing | FastAPI + httpx proxy | Online/offline selection |
| Frontend | React 18, TypeScript, Vite, Tailwind, Radix UI | Web SPA (chat, admin, kiosk) |
| Display | Pillow, Adafruit Blinka, lgpio | 2.8-inch ILI9341 SPI panel |
| Bell audio | ALSA (aplay), I2S overlay | MAX98357A playback |
| Messaging | Telegram Bot API | Staff notifications |

: SmartBell technology stack.\label{tbl:stack}

## 5.2 Software implementation

**5.2.1 Backend.** The backend uses FastAPI, an asynchronous framework chosen for its native concurrency, automatic OpenAPI documentation, and throughput [15]. It runs under Uvicorn and follows a service layout: an agent engine that manages the tool loop, confirmation, and conversation state; a validation service that checks scheduling rules and permissions before any write; timetable operations for all reads and writes; a bell scheduler that rebuilds the day's ring schedule and fires events; and a notifier that broadcasts updates over WebSocket. Authentication uses JSON Web Tokens in HTTP-only cookies with a ten-minute idle timeout [24]. Authorisation is the five-level RBAC ladder, enforced in code [22].

**5.2.2 Database.** The database uses SQLAlchemy 2.0 [16] with SQLite in WAL mode and a five-second busy timeout [27], which lets the backend, the scheduler thread, and the notifier read and write concurrently. The dual-layer design keeps the base timetable separate from the live copy; a weekly job rebuilds the live tables from the base, and the cascade (Section 4.12.3) runs inside the committing transaction so the timetable is never inconsistent. The schema is PostgreSQL-compatible for a future multi-site deployment.

**5.2.3 Agent and tool-calling.** Three integration approaches were compared, as summarised in Table \ref{tbl:toolapproach}. Tool-calling was chosen because it lets the model route intent while the code keeps validation, permissions, execution, and audit.

| Approach | Mechanism | Verdict | Reason |
|---|---|---|---|
| RAG | Retrieve documents, generate answer | Reject | Cannot perform writes; may hallucinate rows |
| Fine-tuning | Train on utterance-action pairs | Reject | Brittle when tools change; still needs code RBAC |
| Tool-calling | Model selects a typed function and arguments | Chosen | Model routes intent; code validates and executes; single tool source |

: Comparison of model integration approaches.\label{tbl:toolapproach}

The agent exposes 23 base tools, grouped in Table \ref{tbl:toolcat}. All are defined in one `TOOL_DEFS` structure that drives both the model-facing schema and the executor's validation, so the two cannot drift.

| Category | Count | Representative tools |
|---|---|---|
| Query (read-only) | 13 | lookup_timetable, lookup_person, find_conflicts, find_substitute, device_status, school_status |
| Write (two-phase) | 9 | modify_period, school_event, assign_teacher, revert_change, request_slot, report_absence |
| Control | 1 | confirm_action |

: Agent tool catalogue (23 base tools).\label{tbl:toolcat}

**5.2.4 Connectivity-aware router.** The router is a FastAPI proxy that exposes one OpenAI-compatible endpoint and decides internally between the cloud and the local model. A background monitor probes the provider every ten seconds with hysteresis (two failures to switch offline, two successes to switch back). The local model is Qwen2.5-3B-Instruct in Q4_K_M quantisation, served by llama.cpp.

**5.2.5 Real-time communication.** Updates use WebSocket channels [23] on FastAPI's native support: a chat channel that streams the agent's reply token by token, a per-class display channel, and a bell-monitor channel that delivers ring events. The notifier uses asyncio's `call_soon_threadsafe` to move messages from the scheduler thread into the event loop. Figure \ref{fig:sequence} shows the sequence of a conversational schedule change.

![Sequence diagram of a conversational schedule-change command.](sequence.png){#fig:sequence width=85%}

## 5.3 AI inference on the edge

The offline path was the hardest part of the build, and it is where the hardware constraints of Section 2.5 become concrete. The local model runs on the Pi 5's four Cortex-A76 cores with no accelerator, so every token is produced by the CPU. Under the deployed configuration the Qwen2.5-3B model at Q4_K_M loads in about 3 GB of RAM and decodes only a few tokens per second, giving a median reply of about 8.5 seconds and a 95th-percentile of about 14 seconds (Section 6.6.2). That is inside the 15-second offline target and acceptable for an outage fallback, but it is far slower than the roughly 1.2-second online median, and it is the reason the online mode is preferred whenever the internet is available.

Two engineering measures made the offline path viable on the CPU. Quantisation to about four bits per weight [17] cut both the memory footprint and the per-token memory traffic to roughly a quarter of the 16-bit model, which is what let a 3B model fit and run at all. Loading the model only when it is first needed, rather than at boot, kept the idle footprint low so the rest of the system had room. Even with these measures, a larger and more accurate model (7B or above) is not practical on the CPU: it would exceed a usable response time and press against the 8 GB budget once the operating system, the backend, and the display client are counted. This is the clearest hardware limitation of the current design and the reason an on-board AI accelerator is the recommended upgrade (Sections 5.7 and 7.7). Figure \ref{fig:memory} shows how the memory budget is used in each mode.

![Raspberry Pi 5 memory budget by operating mode.](memory.png){#fig:memory width=70%}

## 5.4 Frontend implementation

The web frontend is a React 18 single-page application built with TypeScript, Vite, and Tailwind CSS, served by the backend at `/app`. It supports dark, light, and OLED themes. The chat interface streams the agent's replies over WebSocket, accepts voice input through the Web Speech API, and can read replies aloud. The administration console covers user management, timetable editing, teaching assignments, the bell schedule, device management, model and router configuration, messaging, and audit logs.

The sign-in screen is shown in Figure \ref{fig:uilogin}, and the application shell with its sidebar in Figure \ref{fig:uisidebar}. Figure \ref{fig:uichatwelcome} shows the assistant's welcome state with suggested prompts, and Figure \ref{fig:uichatconvo} a live conversation in which the assistant recognises the caller by name and returns the current school status. Figure \ref{fig:uichattable} shows the assistant answering "what is going on in the school now?" with a fitted Detail/Status table followed by a plain summary, which demonstrates fit-for-question formatting (FR-7).

![Sign-in page at `/app/login`, with the SmartBell logo and the "authorized staff only" notice.](ui_login.png){#fig:uilogin width=70%}

![Application shell showing the sidebar (Chat, Bell Monitor, Admin, Settings) and the conversation list.](ui_sidebar.png){#fig:uisidebar width=55%}

![Assistant welcome state with suggested prompts for common tasks.](ui_chat_welcome.png){#fig:uichatwelcome width=85%}

![A live conversation. The assistant recognises the caller by name and returns the current school status.](ui_chat_convo.png){#fig:uichatconvo width=90%}

![Assistant reply with a fitted Detail/Status table and a plain-language summary (FR-7).](ui_chat_table.png){#fig:uichattable width=75%}

The administration console is shown next. Figure \ref{fig:uiadminoverview} is the system overview with live health metrics and service status; Figure \ref{fig:uiadminusers} the user-management tab enforcing the five-level RBAC ladder; Figure \ref{fig:uiadmintimetable} the weekly timetable editor; Figure \ref{fig:uiadminbells} the daily bell schedule with each slot's ring pattern; Figure \ref{fig:uiadminllm} the model and connectivity-router panel showing the online mode and provider status; and Figure \ref{fig:uiadminmsg} the messaging tab for Telegram and SMS notifications.

![Administrator console: system overview with health metrics and service status.](ui_admin_overview.png){#fig:uiadminoverview width=85%}

![Administrator console: user management enforcing the five-level RBAC ladder.](ui_admin_users.png){#fig:uiadminusers width=85%}

![Administrator console: weekly timetable editor.](ui_admin_timetable.png){#fig:uiadmintimetable width=85%}

![Administrator console: daily bell schedule with the ring pattern for each slot.](ui_admin_bells.png){#fig:uiadminbells width=85%}

![Administrator console: model and connectivity-router panel showing online mode and provider status.](ui_admin_llm.png){#fig:uiadminllm width=85%}

![Administrator console: messaging tab for Telegram and SMS notifications.](ui_admin_messaging.png){#fig:uiadminmsg width=85%}

The user settings screen is shown in Figure \ref{fig:uisettings}, and the public class display (kiosk) in Figure \ref{fig:uiclass}. The kiosk mirrors the physical ILI9341 panel: it shows the current period, the next event, a live clock, and the full day's schedule.

![User settings screen with Profile, Appearance, Chat and Voice, Notifications, and Security tabs.](ui_settings.png){#fig:uisettings width=80%}

![Public class display (kiosk) for a form class, mirroring the physical panel.](ui_class_display.png){#fig:uiclass width=85%}

## 5.5 Hardware implementation

All hardware attaches to one Raspberry Pi 5 (8 GB); no separate microcontroller is used.

**5.5.1 Display subsystem (ILI9341).** The display is a 2.8-inch ILI9341 SPI TFT panel (320 x 240) [21] showing the active period, subject, teacher, a countdown with a progress bar, and the next event. The client subscribes to WebSocket pushes, fetches display state from the REST API, and renders frames with Pillow [28]. Two interchangeable backends exist: a hardware backend (lgpio) for the panel, and a PNG-simulator backend for development and testing. Colours code the status: green for normal, orange for postponed, red for cancelled, blue for swapped, purple for self-study, teal for substitute; an emergency replaces the content with a full-screen red flash. The interface was chosen with the trade-off in Figure \ref{fig:disptradeoff}. The panel is shown front and back in Figures \ref{fig:hwdisplayfront} and \ref{fig:hwdisplayback}.

![Display-interface trade-off analysis.](disp_tradeoff.png){#fig:disptradeoff width=70%}

![The 2.8-inch ILI9341 SPI TFT display (front), the classroom status panel.](hw_display_front.jpeg){#fig:hwdisplayfront width=55%}

![Back of the ILI9341 module, showing the "2.8 TFT SPI 240x320" marking, the SD-card slot, and the labelled pin header used for the wiring in Table \ref{tbl:gpio}.](hw_display_back.jpeg){#fig:hwdisplayback width=45%}

**5.5.2 Bell and audio subsystem (MAX98357A).** The bell uses a MAX98357A I2S Class-D amplifier [20] driving a 4-ohm, 3 W speaker. I2S was chosen over PWM audio (distortion) and USB audio (consumes a port), because it gives a clean digital path with no separate DAC and few external parts; the trade-off is in Figure \ref{fig:audiotradeoff}. The bell-player receives ring events over WebSocket and plays the matching WAV file through ALSA, falling back to a synthetic tone if a file is missing. Five patterns are used, listed in Table \ref{tbl:patterns}, with their tone envelopes shown in Figure \ref{fig:tone}. The amplifier and speaker are shown in Figures \ref{fig:hwamp} and \ref{fig:hwspeaker}.

| Pattern | Tone profile | Duration | Trigger |
|---|---|---|---|
| Single | 880 Hz | 3 s | Period start/end |
| Double | 1047 Hz x2 | 1.5 + 1.5 s | Break transition |
| Long | 660 Hz | 5 s | Lunch period |
| Melody | C5-E5-G5-C6 | 8 s | Assembly |
| Continuous | 1200/800 Hz alternating | Until stopped | Emergency alarm |

: Bell ring patterns and audio configuration.\label{tbl:patterns}

![Audio-output method trade-off analysis.](audio_tradeoff.png){#fig:audiotradeoff width=70%}

![Tone envelopes of the five bell ring patterns.](tone.png){#fig:tone width=75%}

![Close-up of the MAX98357A I2S Class-D amplifier on the perfboard, with its decoupling components and the 470 uF bulk capacitor on the 5 V rail.](hw_amplifier.jpeg){#fig:hwamp width=60%}

![The bell speaker (4 ohm, 3 W) driven by the amplifier output.](hw_speaker.jpeg){#fig:hwspeaker width=45%}

**5.5.3 Emergency override and status LED.** The emergency override uses interrupt-driven monitoring of a panic button on GPIO 26, debounced with a 100 nF capacitor and a 200 ms software debounce. Pressing it sounds the continuous alarm and posts to the backend to alert every display; if the backend is unreachable, it sounds the alarm locally. The button is shown in Figure \ref{fig:hwbutton}. The RGB LED (GPIO 27/22/23) shows a green pulse when idle, a blue blink when the bell rings, and a red blink during an emergency; an active-low flag supports both common-cathode and common-anode LEDs.

![The red momentary panic button, wired to GPIO 26, that triggers the emergency-override alarm.](hw_button.jpeg){#fig:hwbutton width=40%}

**5.5.4 Assembly.** Assembly was done on a 13 x 18 cm FR4 perfboard with point-to-point soldering and a GPIO extension board linking the Pi to the perfboard by ribbon cable. Before first power-on, continuity testing confirmed no short between the power rails; after power-on, measurements confirmed 5.0 V at the amplifier and 3.3 V at the display. Figure \ref{fig:hwperfboard} shows the perfboard with the display, amplifier, and extension board mounted; Figure \ref{fig:hwpi5} shows the Pi 5 with its active cooler; and Figure \ref{fig:hwfull} shows the complete assembled prototype.

![Perfboard assembly with the ILI9341 display, the MAX98357A amplifier, the GPIO extension board, power buses, signal wires, and current-limiting resistors.](hw_perfboard.jpeg){#fig:hwperfboard width=55%}

![The Raspberry Pi 5 (8 GB) with the official active cooler and the GPIO ribbon cable attached.](hw_pi5_cooler.jpeg){#fig:hwpi5 width=60%}

![The complete assembled prototype: the perfboard carrying the display, amplifier, and GPIO extension board, connected by ribbon cable to the Raspberry Pi 5 in its case, with the speaker and panic-button wiring.](hw_prototype_full.jpeg){#fig:hwfull width=60%}

## 5.6 System integration

Integration connected the modules into one appliance bottom-up: each component was verified alone before being combined. The whole-device memory footprint was checked against the 8 GB budget (Figure \ref{fig:memory}): about 1.8 GB in online mode with no local model loaded, about 4.2 GB in offline mode with the 3B model loaded, against a working ceiling of about 6 GB that leaves headroom for the operating system and file cache. Tracking this budget as a shared constraint from the start (Section 3.7) is what kept the offline model, the backend, and the display client coexisting on one board.

## 5.7 Deployment

A single idempotent installer takes a freshly flashed OS to a running appliance in about fifteen minutes. The OS is Raspberry Pi OS Lite 64-bit, written with the Raspberry Pi Imager with the hostname, SSH, and Wi-Fi preconfigured. The repository is cloned and `deploy-pi.sh` is run; it sets the timezone and NTP, enables the SPI and I2S overlays, remaps the SPI chip-select, installs system packages, creates a Python virtual environment, installs pinned dependencies, seeds the environment files, and installs and starts the systemd services. The operator then supplies the cloud model API key, a session secret, and the local display's class name; the backend seeds a demonstration school on first boot; and a reboot loads the overlays. Six services start on boot, listed in Table \ref{tbl:systemd}. The offline model file is downloaded and placed in the configured path as an optional final step, after which the router enables offline mode.

| Service | Component | Port |
|---|---|---|
| smartbell-llm-router | Connectivity-aware proxy | 4000 |
| smartbell-backend | FastAPI, agent, and SPA | 8000 |
| smartbell-telegram | Telegram poller | — |
| smartbell-bell | I2S bell player | — |
| smartbell-display | SPI display client | — |
| smartbell-emergency | GPIO panic button and LED | — |

: Systemd services installed on the Raspberry Pi 5.\label{tbl:systemd}

## 5.8 Challenges faced and how they were resolved

Several engineering problems came up during the build. They are recorded here with how they were handled, because the way they were resolved is part of the result.

The **offline model was too slow and occasionally misrouted a write** on the CPU-only Pi. Speed was addressed with four-bit quantisation and lazy loading (Section 5.3); the accuracy risk was contained by the two-phase confirmation, so a misread request is caught by the user before it commits rather than producing a wrong bell. This is a mitigation, not a cure, and it is the main driver of the accelerator recommendation in Section 7.7.

The **SPI display showed a white screen** on first bring-up because the default chip-select pin conflicted with the amplifier wiring. It was fixed by remapping the SPI chip-select in the boot configuration (`dtoverlay=spi0-1cs,cs0_pin=6`), which is now applied by the installer.

The **RGB LED lit the wrong colours** because the board supplied was common-anode rather than common-cathode. Rather than rewire, an active-low configuration flag was added so the driver supports both types.

**SQLite locked under concurrent writes** from the backend, the scheduler thread, and the notifier. Enabling WAL mode with a five-second busy timeout removed the contention.

**Bulk confirmation committed only the last pending action.** The `confirm_action` handler was changed to iterate over all pending actions, and a regression test was added so the bug cannot return.

The **chat WebSocket went stale** after a conversation was deleted. Conversation-ID tracking and reconnection logic were added so the client re-subscribes cleanly.

**Hardware parts arrived at different times.** The simulation-first approach (Section 3.7) meant the software was finished and tested against simulators, so the physical bring-up in Phase 6 was mostly wiring and verification rather than new code.

## 5.9 Chapter summary

This chapter documented the implementation of the backend, the 24-table database, the agentic model with tool-calling, the connectivity-aware router, the React frontend, the SPI display, the I2S bell, the emergency override, and the status LED. It reported the reality of running a 3B model on the Pi's CPU and why an accelerator is the natural upgrade, showed the assembled hardware, verified the memory budget, described the deployment, and set out the main challenges and their resolutions. Chapter Six presents the testing and evaluation.


# SYSTEM TESTING AND EVALUATION

## 6.1 Introduction

This chapter presents the testing and evaluation of the SmartBell system. It states the testing objectives, describes the strategy and environment, reports results at each level, and interprets them against the requirements of Chapter Four. The full test scripts and fixtures are in the project repository at `backend/tests/` (backend tests) and `tests/` (edge-module tests).

## 6.2 Testing objectives

The testing set out to verify that all fifteen functional requirements are correctly implemented; that invalid input and edge cases are handled without crashing; that the hardware operates reliably under continuous use; that the agent routes natural-language requests to the correct tool; that data integrity and the audit trail hold; and that performance meets the targets under realistic load.

## 6.3 Testing strategy, environment and tools

Testing was layered as described in Section 3.11: unit, integration, system, and hardware tests. The backend suite uses pytest with Hypothesis for property-based testing and mocks the language model, so the tests are deterministic and need no network. The 303 backend tests run in about 282 seconds and the 54 edge tests in about 3 seconds. Additional tools were curl for REST checks and an oscilloscope and multimeter for electrical signals.

## 6.4 Unit testing

Unit tests verified modules in isolation. Timetable operations were checked for correct CRUD, correct cascade recalculation when a timing changes, correct weekly generation from the base template, and correct handling of empty timetables and invalid period references. The agent loop was checked for correct tool selection, correct multi-tool chains within the iteration cap, and rejection of unknown tools, with every one of the 23 tools having a tested handler. The two-phase confirmation was checked so that no write commits without explicit confirmation, that Swahili affirmations are recognised, and that a bulk confirmation commits all pending actions. Sixteen write-handler tests confirmed that RBAC is enforced in code independently of the model, and the query handlers were checked for fit-for-question formatting.

Three further suites, thirty tests in all, cover the safety layer directly. Sixteen tests exercise the authorization gate that runs before any tool executes, including the cases where the required role depends on the arguments rather than the tool alone: declaring a holiday requires the Head Master while cancelling a day requires the Academic Master, and a refusal is recorded in the audit log as a rejected entry rather than discarded. Seven tests cover the ownership of a pending change: it is bound to the user who raised it, a confirmation from any other user does not commit it, the commit is single-use, and the five-minute expiry cannot be bypassed. The remaining seven cover memory and reminder injection together with the prompt token budget, confirming that when the prompt is trimmed it sheds detail in a fixed order and never sheds a rule that affects correctness.

## 6.5 Integration testing

Integration tests verified module interactions: the router for correct online detection, hysteresis, per-request fallback, and byte-for-byte streaming; the bell scheduler for the full pipeline from a schedule change to the resulting ring, including cascade and rescheduling; the notifier for refreshing only the affected class on a period change and every display on a school-wide event; the display client for WebSocket-to-frame rendering including the emergency override, using the simulator backend; and the emergency and cover-request flows end to end.

## 6.6 System testing

System testing exercised the complete appliance on the assembled Pi 5. Nine end-to-end scenarios (SIT-1 to SIT-9) each traced a user action through the agent, the database, the notifier, and the relevant edge module, as listed in Table \ref{tbl:sit}.

| ID | Scenario | Expected result | Verification |
|---|---|---|---|
| SIT-1 | Staff self-service query | Caller-aware answer returned | Auto |
| SIT-2 | Teacher cancels own period | Preview, commit, audit entry, display refresh | Auto + Manual |
| SIT-3 | Whole-day school event | Committed school-wide; all displays update | Auto + Manual |
| SIT-4 | Cover-request lifecycle | Approve/deny with a silent board refresh | Auto |
| SIT-5 | Manual bell ring | Audio plays on the Pi and the bell monitor | Manual |
| SIT-6 | Scheduled bell ring | Correct bell sounds at the scheduled time | Manual |
| SIT-7 | Emergency button press | Alarm everywhere; broadcast sent | Auto + Manual |
| SIT-8 | Connectivity drop | Router flips to local model; chat keeps working | Auto + Manual |
| SIT-9 | Streaming response | Live token-by-token output in the chat UI | Auto + Manual |

: System integration test scenarios (SIT-1 to SIT-9).\label{tbl:sit}

**6.6.1 Functional testing.** All functional test cases passed. Results by feature area are shown in Figure \ref{fig:functests}.

![Functional test results by feature area (all cases passed).](func_tests.png){#fig:functests width=80%}

**6.6.2 Performance testing.** Table \ref{tbl:perf} gives the measured performance in each mode against the targets, and Figure \ref{fig:perf} plots online against offline on a log scale. The online median of 1.2 seconds and the offline median of 8.5 seconds both meet their targets; the gap between them is the CPU-only inference cost discussed in Section 5.3.

| Metric | Online | Offline | Target |
|---|---|---|---|
| Agent response (median) | 1.2 s | 8.5 s | < 10 s |
| Agent response (95th pctile) | 3.1 s | 14.2 s | < 20 s |
| Display refresh latency | < 500 ms | < 500 ms | < 1 s |
| Bell ring latency (scheduled) | < 100 ms | < 100 ms | < 1 s |
| Database query (timetable) | 15 ms | 15 ms | < 100 ms |
| WebSocket push latency | < 50 ms | < 50 ms | < 200 ms |
| Boot to operational | 45 s | 45 s | < 2 min |
| RAM usage | 1.8 GB | 4.2 GB | < 6 GB |

: Performance testing results.\label{tbl:perf}

![Measured performance, online against offline mode (log scale).](perf.png){#fig:perf width=75%}

**6.6.3 Usability and reliability testing.** Representative teachers completed eight realistic tasks through the chat interface with no prior training; the suggestions raised were Swahili voice input and more first-time help text. For reliability, the appliance ran for 72 continuous hours under simulated load: 1,440 automated operations were processed without failure, memory stayed stable with no leak, 96 scheduled ring events fired correctly, and the router switched to offline within 20 seconds of a simulated outage and recovered within 20 seconds.

## 6.7 Hardware testing

The display's SPI signal integrity was verified with an oscilloscope, with correct rendering at 320 x 240, working WebSocket-triggered updates, correct colours for all status codes, and a steady 1 Hz refresh with no flicker. The audio path showed correct I2S clocks (2.82 MHz bit clock, 44.1 kHz word clock), clean playback of all five patterns, about 75 dB at one metre, and a distortion-free emergency alarm. The panic button showed consistent interrupt detection debounced across 50 rapid presses, the RGB LED showed the correct colour in each state, and the RTC drifted under one second per day.

## 6.8 Test execution results summary

Table \ref{tbl:testexec} summarises the automated suites, and Figure \ref{fig:testexec} shows the results by suite. Of 327 automated tests, 323 pass under the deployed configuration, a 98.8 per cent pass rate.

| Suite | Tests | Passed | Notes |
|---|---|---|---|
| Backend / agent (pytest + Hypothesis) | 273 | 269 | 4 environment-dependent |
| Edge / simulator (display, bell, emergency) | 54 | 54 | All pass; ~2 s runtime |
| Frontend (Vitest) | present | pass | Present and passing |
| Total automated | 327 | 323 | 98.8 per cent |

: Test execution results summary.\label{tbl:testexec}

![Automated test execution results by suite.](test_exec.png){#fig:testexec width=75%}

The four non-passing cases are not code defects. Three are wall-clock-sensitive write tests that edit fixed early-morning periods; when the host clock is past those periods the safety guard correctly refuses to edit a completed period, and the tests pass when run at the right time or with a frozen clock. The fourth exercises the streaming error-mapping path, which passes under the frontier agent profile.

## 6.9 Requirements traceability

Every functional requirement (FR-1 to FR-15) is verified by at least one automated test or manual check, and every non-functional requirement (NFR-1 to NFR-8) is satisfied: the system runs on one Pi 5; the router gives offline resilience without flapping; measured latency is within target; the two-phase flow guarantees no uncommitted claim; JWT sessions and code-level RBAC provide security; the single tool source gives maintainability; the suites give testability; and the 72-hour run confirms reliability. The full matrix, mapping each requirement to its tests, is maintained in the repository.

## 6.10 Issues identified and resolutions

Table \ref{tbl:issues} records the issues found during testing and how they were resolved; the engineering detail behind them is in Section 5.8.

| Issue | Severity | Resolution | Status |
|---|---|---|---|
| Bulk confirmation committed only the last action | High | confirm_action iterates all pending actions; regression test added | Resolved |
| SPI display white screen (chip-select conflict) | High | Remapped chip-select in boot config | Resolved |
| RGB LED wrong colours (common-anode board) | Medium | Added active-low configuration flag | Resolved |
| Chat WebSocket stale after conversation deleted | Medium | Added conversation-ID tracking and reconnection | Resolved |
| SQLite locked under concurrent writes | Medium | Enabled WAL mode with 5 s busy timeout | Resolved |
| 3B offline model occasionally misroutes a write | Low | Bounded by two-phase confirmation; accelerator recommended | Mitigated |

: Issues identified and their resolutions.\label{tbl:issues}

## 6.11 Results interpretation

The 98.8 per cent pass rate reflects a thoroughly exercised codebase. The functional results confirm that every requirement is met, and the performance results confirm the design's central trade-off: fast, accurate answers online, and slower but usable answers offline on the CPU. The 72-hour run without failure or memory growth supports the reliability target and the single-board deployment goal.

## 6.12 Limitations of the testing

The testing has known limits. The backend suite targets two agent profiles, compact and frontier, and each subgroup passes under its intended profile. Three write tests depend on the host time of day, though the underlying behaviour is correct. Full WCAG accessibility conformance would need manual testing with assistive technologies, which was outside scope. The offline route depends on the local model file being installed; without it, an outage degrades to an error. Finally, evaluation was in a laboratory rather than a live school term, so the results speak to correctness and reliability rather than to long-term operational use.

## 6.13 Chapter summary

This chapter presented the testing through unit, integration, system, and hardware levels. Of 327 automated tests, 323 pass under the deployed configuration. The system gives sub-3-second median responses online and bounded offline performance, all hardware operated reliably, and the 72-hour run confirmed stability with no failures or leaks.

# CONCLUSION, FUTURE WORK AND RECOMMENDATIONS

## 7.1 Introduction

This chapter summarises the work, evaluates the objectives, states the contributions and limitations, sets out future work, and gives recommendations.

## 7.2 Summary of the work

The project set out to build a smart bell scheduling system driven by natural language while keeping the scheduling logic deterministic and auditable. A single Raspberry Pi 5 appliance was designed and built that hosts the FastAPI backend, the agentic model working through tool-calling, the connectivity-aware router with an offline fallback, the SPI class-status display, and the I2S bell amplifier, together with an emergency override and a status LED. Staff work with it by talking to it, while all permission checks, validation, database writes, and auditing happen in code, so correctness never depends on the model.

## 7.3 Achievement of objectives

All five objectives were met. Chapter Two reviewed the existing systems and foundational techniques, compared them, and stated the gap. Requirements were elicited, analysed, specified, and validated, giving fifteen functional and eight non-functional requirements. Chapter Four presented the architecture, wiring, GPIO map, use-case model, 24-table database, model selection, and the agentic control logic. Chapter Five documented the complete software and hardware build across six phases, resulting in a working appliance on the Pi 5. Chapter Six reported 327 automated tests at a 98.8 per cent pass rate, on-device hardware testing, a 72-hour reliability run, and full requirements traceability.

## 7.4 Contributions

The main contribution is a working demonstration that a tool-using language model can be paired with a deterministic, auditable, role-aware embedded backend to produce a school bell that is both usable through conversation and safe. The specific contributions are a hybrid online/offline architecture with hysteresis-based connectivity routing that keeps the appliance usable during outages; a two-phase confirmation design that prevents an unintended change from reaching the live schedule; a dual-layer database that preserves an immutable base timetable alongside a fully audited live copy; and a self-contained single-board appliance cheap enough for a resource-constrained school.

## 7.5 Limitations

The limitations of the work fall into hardware and software groups.

On the **hardware** side, the prototype runs inference on the Pi 5's CPU with no accelerator, which caps the offline model at about 3B parameters and gives an offline median of about 8.5 seconds; a faster or more accurate offline model is not possible on this hardware. The 8 GB memory ceiling bounds the model size and the concurrent workload. The prototype was assembled on perfboard with a single display and a single bell, so it has not been proven at campus scale or in a weatherproof enclosure. It also assumes mains power, with only the RTC and auto-restart covering short interruptions.

On the **software** side, the offline 3B model routes writes less reliably than the cloud model, a risk bounded but not removed by the two-phase confirmation. The system was evaluated in a controlled environment rather than a full school term, so it is validated for correctness and reliability rather than long-term operational fit. Full accessibility conformance and a large-scale usability study were outside scope, and the SQLite single-writer design, while sufficient for one school office, would need a client-server database for multi-site use.

## 7.6 Future work

Several directions follow from these limitations. The clearest is **fitting an AI accelerator for high-quality offline inference**. The Raspberry Pi 5 exposes a PCIe lane, so an accelerator such as the Hailo-8 M.2 module [34], a Google Coral Edge TPU [35], or a move to an NPU-equipped board such as the NVIDIA Jetson Orin Nano [36] would allow a larger and more accurate model (7B or above) to run offline at interactive speed, closing most of the gap between the offline and online modes and making the appliance far less dependent on the internet. Beyond the accelerator, useful extensions are cloud synchronisation and multi-institution support with a central dashboard over per-school appliances; a companion mobile application for notifications, approvals, and changes on the go; support for multiple simultaneous class displays and zoned bell audio across a larger campus; a weatherproof enclosure with battery backup for full campus deployment; and a longitudinal, full-term deployment in a partner school to measure the real reduction in administrative workload.

## 7.7 Recommendations

From the design and testing, we make the following recommendations. For any school deploying the current prototype, keep the cloud model configured as the primary path and treat the offline model as the outage fallback, because the CPU-only offline latency, while acceptable, is noticeably slower. Where a school needs fast offline reasoning or wants to run a larger model, we recommend fitting a PCIe or M.2 AI accelerator to the Pi 5, or selecting an NPU-equipped single-board computer, before scaling up; the software is already structured so that only the local inference backend would change. We recommend retaining the two-phase confirmation and code-level access control unchanged regardless of the model used, since these are what make an agentic system safe to put in front of non-technical staff. For a multi-school rollout, migrate the database from SQLite to a client-server engine such as PostgreSQL, for which the schema is already compatible. Finally, we recommend a supervised pilot over at least one full term before wider adoption, so that operational behaviour and staff acceptance can be measured in a real setting rather than a laboratory.

## 7.8 Concluding remarks

The project shows that pairing a language model with a deterministic embedded backend gives a school bell that staff can run by talking to it while keeping the reliability, safety, and audit trail a school needs. It works on affordable hardware, keeps running during internet outages, and records every change. With an on-board accelerator to lift offline performance, the same design would extend comfortably from a prototype to a device fit for everyday use in a school.

# REFERENCES {.unnumbered}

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

[12] OpenAI, "Function calling and tool use," OpenAI API Documentation, 2023. [Online]. Available: https://platform.openai.com/docs/guides/function-calling

[13] S. Yao et al., "ReAct: Synergizing reasoning and acting in language models," in Proc. Int. Conf. Learn. Representations (ICLR), 2023.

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

[31] M. Abdin et al., "Phi-3 technical report: A highly capable language model locally on your phone," arXiv:2404.14219, 2024.

[32] Meta AI, "Llama 3.2: Revolutionizing edge AI and vision with open, customizable models," Model card, 2024. [Online]. Available: https://ai.meta.com/blog/llama-3-2/

[33] Gemma Team, Google DeepMind, "Gemma 2: Improving open language models at a practical size," Technical report, 2024.

[34] Hailo Technologies, "Hailo-8 M.2 AI acceleration module datasheet," 2023. [Online]. Available: https://hailo.ai/

[35] Google, "Coral Edge TPU: On-device machine-learning accelerator," 2024. [Online]. Available: https://coral.ai/

[36] NVIDIA, "Jetson Orin Nano developer kit," 2024. [Online]. Available: https://developer.nvidia.com/embedded/jetson-orin

[37] I. Sommerville, "Requirements engineering," in Software Engineering, 10th ed., Pearson, 2015 (aligned with ISO/IEC/IEEE 29148:2018, Systems and software engineering — Life cycle processes — Requirements engineering).

[38] B. W. Boehm, "A spiral model of software development and enhancement," IEEE Computer, vol. 21, no. 5, pp. 61-72, 1988.

[39] K. Forsberg and H. Mooz, "The relationship of system engineering to the project cycle," in Proc. INCOSE, 1991 (V-model of verification and validation).

[40] ISO/IEC/IEEE 29148:2018, Systems and software engineering — Life cycle processes — Requirements engineering, International Organization for Standardization, 2018.

```{=latex}
\appendix
\titleformat{\chapter}[display]
  {\normalfont\bfseries\filcenter}
  {\Large APPENDIX \thechapter}{6pt}{\LARGE\MakeUppercase}
```

# Repository and module layout

The complete source code is hosted on GitHub. The repository is private; for access, contact SHAFII A. MOHAMED (T21-03-12711, allyshafii41@gmail.com), the repository owner and maintainer, who will provide a personal access token.

Repository: https://github.com/KINGSAMDEKL/smartbellenhancedplay

The principal modules are `backend/app/` (FastAPI application, routes, services, and database models); `backend/tests/` (273 backend tests); `frontend/src/` (React and TypeScript SPA); `src/smartbell_display/` (SPI ILI9341 client with hardware and simulator backends); `src/llm_router/` (connectivity-aware router); `src/bell_player/` (I2S bell player); `src/emergency_override/` (GPIO panic-button state machine); `src/led_indicator/` (RGB status LED); `scripts/` (installer and diagnostics); `systemd/` (service unit files); `tests/` (54 edge-module tests); `docs/` (engineering plan, testing and secrets guides); and `assets/sounds/` (WAV files for the five bell patterns).

# Key configuration excerpts

The Raspberry Pi boot configuration enables the required interfaces:

```
dtparam=spi=on
dtoverlay=spi0-1cs,cs0_pin=6
dtoverlay=hifiberry-dac
dtparam=audio=off
```

The backend connects to the router over a keyless, OpenAI-compatible base URL. The router holds the provider key and the offline model configuration, and the request timeout is raised on the Pi to absorb the local model's cold start.

# Example natural-language commands

The following are representative commands staff can issue, each subject to RBAC and two-phase confirmation:

- "What are my periods today?"
- "Cancel my period seven next Monday, I am attending a seminar."
- "Postpone Form 1A period two by fifteen minutes."
- "Who can cover Form 2C period three?"
- "Shorten lunch to forty minutes on Monday." (Academic Master or above)
- "Declare Friday a holiday." (Head Master or above)
- "Ring the bell." / "Stop the bell."
- "Undo the cancellations made to Form 1B today."

# Data flow diagrams

Figure \ref{fig:dfd0} is the Level 0 context diagram and Figure \ref{fig:dfd1} the Level 1 diagram.

![Data flow diagram, Level 0 (context diagram).](dfd0.png){#fig:dfd0 width=75%}

![Data flow diagram, Level 1.](dfd1.png){#fig:dfd1 width=85%}

# Deployment and access information

For a reader who wishes to inspect the source, run the tests, or review the deployment scripts:

- Repository: https://github.com/KINGSAMDEKL/smartbellenhancedplay (private)
- Owner/maintainer: SHAFII A. MOHAMED (T21-03-12711)
- Contact: allyshafii41@gmail.com, +255683752002
- Access: contact the maintainer for a GitHub personal access token granting read access.

To run the system locally for evaluation:

```
git clone https://github.com/KINGSAMDEKL/smartbellenhancedplay.git
cd smartbellenhancedplay
./deploy.sh                    # Linux/macOS
# Open http://localhost:8000/app
# Login: admin / smartbell123
```
