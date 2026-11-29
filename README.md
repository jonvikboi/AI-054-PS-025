# AI-054 / PS-025 — AML Transaction Monitoring Engine

An educational, command-file driven Anti-Money Laundering (AML) transaction monitoring, case management, and regulatory compliance reporting engine built with Python 3.10+ and SQLite.

> **Disclaimer:** Business rules (BR-01 through BR-12) implement assignment-specific specifications for PS-025 and are not a substitute for actual banking regulations.

## Team & Module Ownership

| Member | Roll Number | Branch | Assigned Scope |
| --- | --- | --- | --- |
| **Joshua Zachary Jose** | 2462093 | `feature/joshua-data-management` | Data management, SQLite schema & repository, validation, working-day calendar, BR-01 CTR, BR-10 case management & SLA, BR-11 STR filing & customer tagging, CLI command runner, compliance reports, backend tests & docs |
| **Karthik Rajeev** | 2462096 | `feature/karthik-aml-engine` | AML detection rules (BR-02 to BR-07), risk weighting (BR-08), alert suppression (BR-09), scoring precedence & evidence identification (BR-12), rule & scoring tests |

## Technology Stack

- **Language:** Python 3.10+ (standard library preferred)
- **Persistence:** SQLite (`sqlite3`) with foreign-key enforcement and parameterized queries
- **Monetary Precision:** Exact integer minor units (paise, 1 INR = 100 paise) in SQLite and `decimal.Decimal` / integer arithmetic in Python (no floating-point arithmetic for money)
- **Testing:** `pytest`
- **Documentation:** Markdown & Mermaid diagrams

## Repository Structure

```text
AI-054-PS-025/
├── README.md
├── requirements.txt
├── .gitignore
├── database/
│   └── schema.sql                 # Authoritative SQLite DDL schema
├── data/
│   ├── customers/                 # Provisional / official customer & account input files
│   ├── transactions/              # Daily transaction batch files
│   ├── calendar/                  # Working-day / holiday / working-Saturday calendar files
│   └── commands/                  # Analyst case-action & command files
├── output/                        # Generated alerts, case registers, CTR & STR reports (gitignored)
├── docs/
│   ├── database_design.md         # Schema design, ER diagram, indexes & integrity rules
│   ├── backend_architecture.md    # Backend layers, data flow & teammate integration boundaries
│   ├── input_output_formats.md    # Provisional input/output contracts (updated in Week 2)
│   ├── case_management_design.md  # BR-01 CTR, BR-10 case/SLA state machine & BR-11 STR design
│   ├── module_ownership.md        # Ownership matrix & shared-contract responsibilities
│   ├── test_plan.md               # Backend verification & mandatory edge-case test plan
│   └── decision_log.md            # Tracked architectural decisions & open ambiguities
├── src/
│   ├── common/                    # Shared dataclasses, enums, constants & engine/repo interfaces
│   ├── data_management/           # Customer/account registration, ingestion, validation, SQLite repo
│   ├── case_management/           # Case lifecycle, SLA tracker & working-day calendar
│   ├── reporting/                 # Monthly CTR, STR, alert log & case register generators
│   ├── rules/                     # (Karthik) AML detection rules (BR-02 to BR-07)
│   ├── scoring/                   # (Karthik) Risk weighting, suppression & precedence (BR-08, BR-09, BR-12)
│   └── utils/                     # Shared helper utilities
└── tests/
    ├── test_data/                 # Data ingestion, persistence & validation tests
    ├── test_cases/                # Case state machine, SLA & STR tests
    ├── test_reports/              # CTR, STR & deterministic formatting tests
    ├── test_rules/                # (Karthik) AML rule & scoring tests
    └── test_integration/          # End-to-end integrated pipeline tests
```

## Setup

```bash
# Create and activate a virtual environment (optional, recommended)
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1

# Install test runner
pip install -r requirements.txt
```

## Current Status

- **Week 1 (Completed):** Requirements analysis, repository organization, verified SQLite schema (`database/schema.sql`), ER diagram (`docs/database_design.md`), shared contracts (`src/common/{constants,models,interfaces}.py`), module ownership (`docs/module_ownership.md`), backend architecture (`docs/backend_architecture.md`), provisional I/O formats (`docs/input_output_formats.md`), BR-01/BR-10/BR-11 state-machine & SLA design (`docs/case_management_design.md`), backend test plan (`docs/test_plan.md`), and decision log (`docs/decision_log.md`).
- **Week 2–4:** Pending Week 2 start and official sample dataset arrival.
