# Architecture

de-Pulse has three parts:

1. **The pipeline** (`depulse/`, run with `main.py`): reads a folder of hospital records and
   writes a cleaned copy. Standard library plus `cryptography` and `PyYAML`.
2. **The web console** (`depulse_web/`): a local page to start runs and review results. It runs
   the pipeline as a separate process.
3. **Practice and tooling** (`practice/`, `tools/`, `tests/`): synthetic data with an answer key,
   checkers, attackers and generators used to measure and protect quality.

Nothing talks to the network. The pipeline blocks sockets itself (`depulse/guard.py`) and the
console listens on `127.0.0.1` only (`depulse_web/__main__.py`).

## System context

```mermaid
%% name: system-context
flowchart LR
    OP(["Hospital operator"]) -->|"uses a browser on the same machine"| UI["Web console<br/>depulse_web, 127.0.0.1:8765"]
    OP -->|"or runs the command line"| CLI["python main.py"]
    UI -->|"starts a child process with DEPULSE_SECRET"| PIPE["de-Pulse pipeline<br/>depulse/cli.py"]
    CLI --> PIPE
    IN[("Input folder<br/>original records")] -->|"read only"| PIPE
    PIPE --> OUT[("Output folder<br/>sanitized/, report.json,<br/>records.jsonl, quarantine/")]
    OUT -->|"release ZIP, shared by the hospital"| R(["Researchers and<br/>public health teams"])
    NET["Network"] -.-x|"sockets blocked"| PIPE
```

The original records never leave the machine. Only the release (`sanitized/`, `report.json`,
`records.jsonl`) is meant to be shared. The encrypted `quarantine/` stays local.

## Components

```mermaid
%% name: components
flowchart TB
    subgraph WEB["depulse_web (local console)"]
        APP["app.py<br/>FastAPI routes"] --> JOBS["jobs.py<br/>JobStore, runs/ui"]
        APP --> ANA["analysis.py<br/>pairing, diff, patients"]
        JOBS --> EVAL["evaluate.py<br/>answer key and attack"]
        STATIC["static/<br/>index.html, app.js, app.css"]
    end
    subgraph CORE["depulse (pipeline)"]
        CLI2["cli.py<br/>orchestration"] --> ING["ingest.py"]
        CLI2 --> DET["detect/<br/>engine, patterns, names,<br/>fields, dates"]
        CLI2 --> LNK["link.py"]
        CLI2 --> PRV["privacy.py, rare.py"]
        CLI2 --> RW["rewrite.py"]
        CLI2 --> GT["gate.py"]
        CLI2 --> CR["crypto.py, guard.py"]
        DET --> LEX["lexicon.py, lexicon_data/,<br/>translit.py, textnorm.py"]
        CLI2 --> POL["policy.py<br/>config/policy.yaml"]
    end
    subgraph DEV["practice and tools"]
        PR[("practice/<br/>synthetic data, answer key,<br/>check_dev.py, validate_output.py")]
        TL["tools/<br/>ci_gate, redteam, scorecard,<br/>chaos_gen, adversarial_gen, sweep"]
    end
    JOBS -->|"subprocess: main.py --progress"| CLI2
    EVAL -->|"subprocess"| PR
    EVAL -->|"subprocess"| TL
    TL --> CLI2
    TL --> PR
```

## Pipeline modules

| Module | Responsibility |
|---|---|
| `depulse/cli.py` | Runs every stage in order, writes `report.json` and `records.jsonl`, prints one line of counts. `--progress` prints stage names to stderr. |
| `depulse/guard.py` | Reads `DEPULSE_SECRET` once and removes it from the environment (also accepts and removes `RAKSHA_SECRET`); blocks `socket.connect`, `create_connection`, `getaddrinfo`; error hooks print only the exception class name. |
| `depulse/crypto.py` | HKDF-SHA256 key schedule, keyed pseudonyms (`PSN-` + letters), keyed date shifts, opaque file-name codes, AES-256-GCM quarantine vault. |
| `depulse/policy.py` | Built-in defaults merged key by key with `config/policy.yaml`. |
| `depulse/ingest.py` | Decoding (UTF-8, UTF-16, cp1252), format sniffing by content, parsing into documents, records and slots, quarantine with a reason code. |
| `depulse/textnorm.py` | Normalization before detection: NFKC, invisible characters, homoglyphs, Indic digits, decoding of escaped payloads. |
| `depulse/detect/engine.py` | Learning pre-pass (ID shapes, known names, villages, PINs), then per-slot detection. |
| `depulse/detect/patterns.py` | Protected clinical spans (doctors, doses, vitals, ICD codes), identifiers, phones, ages. |
| `depulse/detect/names.py` | Person names and addresses from context in Latin, Devanagari and Hinglish. |
| `depulse/detect/fields.py` | Semantic type of CSV headers and JSON keys (lexicon plus value profiling). |
| `depulse/detect/dates.py` | Date detection and format-preserving re-rendering. |
| `depulse/translit.py` | Cross-script phonetic keys so one name in two scripts compares equal. |
| `depulse/lexicon.py`, `depulse/lexicon_data/` | Generic vocabularies and name gazetteers (no practice patients). |
| `depulse/link.py` | Evidence per record, precision-first rule ladder, constrained union-find. |
| `depulse/privacy.py` | Per-patient plan: one date shift, adaptive age band, location level. |
| `depulse/rare.py` | Rare diagnoses and procedures generalized to an ICD-10 chapter or a generic category. |
| `depulse/rewrite.py` | Replacements (pseudonyms, typed placeholders, shifted dates, bands) and serialization in the original format; file renaming. |
| `depulse/gate.py` | Residual leak gate: re-scans each serialized file for every detected value. |
| `depulse/model.py` | Data model: `Doc`, `Record`, `Slot`, `Span`, `Evidence`, `Quarantine`, PII types. |

## Web console modules

| Module | Responsibility |
|---|---|
| `depulse_web/__main__.py` | `python -m depulse_web [--port N] [--open]`, binds `127.0.0.1`. |
| `depulse_web/app.py` | FastAPI app, security headers (strict Content Security Policy), API routes, static files. |
| `depulse_web/jobs.py` | Runs in `runs/ui/<id>/`: upload storage with path checks, ZIP extraction, child process, stage tracking. |
| `depulse_web/analysis.py` | Pairs each input with its `report.json` entry, builds the before and after diff, groups records by pseudonym. |
| `depulse_web/evaluate.py` | For practice runs: runs `practice/check_dev.py` and `tools/redteam.py` and parses their output. |
| `depulse_web/static/` | The page: plain HTML, CSS and JavaScript, no external assets. |

Screen-by-screen guide: [WEB_CONSOLE.md](WEB_CONSOLE.md).

## Why two passes

A name is often only recognisable once its owner is known. "Shahid sahab" in a nursing note,
a Devanagari spelling in a prescription and `Shahid_Mohammad` in a file name are caught because
the registration row (full name, UHID, phone) was read first. So de-Pulse reads everything,
links patients, plans the privacy treatment per patient, and only then writes.

```mermaid
%% name: two-pass
flowchart LR
    subgraph P1["Pass 1: understand"]
        A["Ingest"] --> B["Learn"] --> C["Detect"] --> D["Evidence"]
    end
    subgraph G["Global decisions"]
        E["Link patients"] --> F["Privacy plan<br/>per patient"]
    end
    subgraph P2["Pass 2: write"]
        H["Propagate names"] --> I["Rewrite"] --> J{"Leak gate"}
    end
    D --> E
    F --> H
    J -->|"clean"| K[("sanitized/")]
    J -->|"still dirty"| Q[("quarantine/")]
```

The per-patient plan also matters for privacy: every record of one patient gets the same date
shift, age band and location level, so pooling records under one pseudonym tells an attacker
nothing more than one record does (`depulse/privacy.py`).

## Design rules

* **Offline and CPU only.** No model, no network, one process, one thread.
* **Fail closed.** A file that cannot be parsed or cleaned is quarantined, never copied.
* **Keys stay in memory.** All keys are derived from the secret in memory; none is written.
* **Counts only.** stdout, logs and `report.json` never contain personal data.
* **Deterministic.** Same input and secret give the same bytes (checked in CI).
