# Workflows

Every way de-Pulse is used, from the hospital operator to CI. Screen-by-screen help for the
console is in [WEB_CONSOLE.md](WEB_CONSOLE.md).

## A. Operator: clean a batch in the console

```mermaid
%% name: operator-workflow
flowchart TD
    A["Start the console<br/>python -m depulse_web --open"] --> B["New run"]
    B --> C{"Which records?"}
    C -->|"try it"| D["Practice data set"]
    C -->|"real batch"| E["Files, a folder or one ZIP"]
    D --> F["Enter or generate the secret key,<br/>keep a copy"]
    E --> F
    F --> G["Run de-Pulse"]
    G --> H["Watch the stages"]
    H --> I{"Finished?"}
    I -->|"failed"| J["Read the error, fix the input,<br/>run again"]
    I -->|"done"| K["Overview: released, held back,<br/>patients, identifiers"]
    K --> L["Files: open files, compare<br/>original and released"]
    L --> M["Patients: check that records<br/>are joined correctly"]
    M --> N{"Practice run?"}
    N -->|"yes"| O["Privacy check:<br/>answer key and attacks"]
    N -->|"no"| P["Download the release ZIP"]
    O --> P
    P --> Q["Optional: delete the run<br/>to remove the uploaded copy"]
```

## B. What happens behind one console run

```mermaid
%% name: console-run-sequence
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as FastAPI app (app.py)
    participant J as JobStore (jobs.py)
    participant P as main.py child process
    participant E as check_dev.py and redteam.py
    participant D as runs/ui/id on disk
    B->>A: POST /api/runs (secret, source, files, paths)
    A->>J: create_practice, create_upload or create_archive
    J->>D: job.json, input/ (uploads only)
    A->>J: start(job, secret)
    A-->>B: run id (status running)
    J->>P: main.py --progress --input --output, DEPULSE_SECRET in env only
    loop every stage
        P-->>J: stderr "stage: name"
        J->>D: job.json (stage)
    end
    P->>D: output/sanitized, report.json, records.jsonl, quarantine
    P-->>J: exit code and one line of counts
    opt practice data set
        J->>E: check_dev.py --output, then redteam.py --json
        E-->>J: answer key numbers, attack results
        J->>D: eval.json
    end
    J->>D: job.json (done or failed)
    loop every 700 ms until finished
        B->>A: GET /api/runs/id
        A-->>B: status and stage
    end
    B->>A: GET /api/runs/id, /files, /files/i, /patients, /report
    A->>D: read report.json, records.jsonl, sanitized/, input/
    A-->>B: summary, file list, before and after diff, patients
```

## C. Run states

```mermaid
%% name: run-states
stateDiagram-v2
    [*] --> queued: run created (job.json written)
    queued --> running: start()
    running --> done: pipeline exit 0 and, for practice runs, evaluation written
    running --> failed: pipeline exit code not 0, or an error
    queued --> failed: server stopped before the run ended
    running --> failed: server stopped during the run (marked on next start)
    done --> [*]: deleted from Runs
    failed --> [*]: deleted from Runs
```

A run that is still running cannot be deleted (`JobStore.delete` in `depulse_web/jobs.py`).

## D. Several batches with one secret

The secret decides every pseudonym and date shift. What is keyed is the patient's **canonical
key** inside one run: the alphabetically smallest of the patient's identifiers in that batch,
written `kind:value` (for example `aadhaar:...` sorts before `mrn:...`), or the first record
location when the patient has no identifier (`depulse/cli.py`, step 5).

So with the same secret:

| Situation | Result |
|---|---|
| The patient arrives with the same identifiers (for example the same UHID) | same pseudonym and same date shift |
| A later batch also carries an identifier that sorts first (for example an Aadhaar number) | a **different** pseudonym |
| The patient has no identifier at all | the key is a file location, so the pseudonym is not stable across batches |
| A different secret | everything changes |

Verified on this repository: one CSV run twice gave the same pseudonyms; the same CSV with an
added Aadhaar column gave that patient a new pseudonym.

```mermaid
%% name: multi-batch
flowchart TD
    K[("One secret kept by the hospital")] --> R1["Batch 1: patient with UHID only"]
    K --> R2["Batch 2: same patient, same UHID only"]
    K --> R3["Batch 3: same patient, UHID and Aadhaar"]
    R1 --> C1["canonical key mrn:UHID"]
    R2 --> C2["canonical key mrn:UHID"]
    R3 --> C3["canonical key aadhaar:..."]
    C1 --> P1["PSN-A"]
    C2 --> P2["PSN-A: joins batch 1"]
    C3 --> P3["PSN-B: does not join"]
```

To join batches reliably, export every batch with the same identifier columns, or run the
batches together in one run so linking sees all records at once.

## E. Sharing a release

```mermaid
%% name: sharing-release
flowchart LR
    R["Finished run"] --> C{"Reviewed in the console?<br/>files, patients"}
    C -->|"not yet"| V["Review first"]
    V --> C
    C -->|"yes"| Z["Download release ZIP<br/>sanitized/, report.json, records.jsonl"]
    Z --> S["Share with the research or<br/>public-health team"]
    R --> Q[("quarantine/ and input/<br/>stay on this machine")]
    R --> K[("Secret stays with<br/>the hospital")]
```

## F. Command line only

```mermaid
%% name: cli-workflow
flowchart TD
    A["pip install -r requirements.txt"] --> B["Set DEPULSE_SECRET"]
    B --> C["python main.py --input in --output out<br/>optional: --policy, --progress"]
    C --> D{"Exit code"}
    D -->|"2"| E["Secret missing, input missing,<br/>or output inside input"]
    D -->|"0"| F["One line of counts on stdout"]
    F --> G["out/sanitized, report.json,<br/>records.jsonl, quarantine/"]
```

Linux and macOS: `DEPULSE_SECRET=<secret> python main.py --input in --output out`.
Windows PowerShell: `$env:DEPULSE_SECRET="<secret>"; python main.py --input in --output out`.

## G. Developer loop

```mermaid
%% name: developer-loop
flowchart TD
    CH["Change code or policy"] --> T["pytest -q"]
    T --> G["tools/ci_gate.py on practice data"]
    G --> CG["tools/chaos_gen.py new seeds,<br/>then ci_gate on each"]
    CG --> AG["tools/adversarial_gen.py,<br/>run, then --verify"]
    AG --> RT["tools/redteam.py<br/>attack risk"]
    RT --> SC["tools/scorecard.py<br/>full estimate"]
    SC --> SW{"Policy change?"}
    SW -->|"yes"| SP["tools/sweep.py<br/>privacy versus utility"]
    SW -->|"no"| DONE["Commit"]
    SP --> DONE
    T -->|"fails"| CH
    G -->|"leak or regression"| CH
```

Commands are in [DEVELOPMENT.md](DEVELOPMENT.md).

## H. Continuous integration

`.github/workflows/ci.yml` runs on every push to `main` and on pull requests.

```mermaid
%% name: ci-workflow
flowchart TD
    TR["push to main or pull request"] --> T1
    TR --> T2
    subgraph T1["Job: test (Python 3.10, 3.11, 3.12, 3.13)"]
        a1["Checkout, set up Python"] --> a2["Install requirements-dev.txt"]
        a2 --> a3["Unit and end-to-end tests<br/>python -m pytest -q"]
        a3 --> a4["Quality gate on the practice data"]
        a4 --> a5["Quality gate on chaos seeds 7 and 11"]
        a5 --> a6["Quality gate on chaos seeds 21 to 40"]
        a6 --> a7["Adversarial set, seed 3,<br/>must not leak"]
        a7 --> a8["Determinism: same secret same bytes,<br/>new secret new pseudonyms"]
    end
    subgraph T2["Job: runtime-only-install (Python 3.10)"]
        b1["Checkout, set up Python"] --> b2["Fresh venv with requirements.txt only"]
        b2 --> b3["Run main.py on the practice data"]
        b3 --> b4["practice/validate_output.py"]
        b4 --> b5["Print counts, timing, resources"]
    end
```

## I. Demo script (about five minutes)

```mermaid
%% name: demo-script
flowchart TD
    S1["1 Start the console<br/>python -m depulse_web --open"] --> S2["2 New run: practice data set,<br/>Generate a key, Run"]
    S2 --> S3["3 Watch the stages finish"]
    S3 --> S4["4 Overview: 200 files,<br/>identifiers by type, quarantine reasons"]
    S4 --> S5["5 Files: open a discharge summary,<br/>show original against released"]
    S5 --> S6["6 Privacy check: 0 leaked,<br/>attack chart raw against release"]
    S6 --> S7["7 New run: samples/upload_demo.zip<br/>with a typed key"]
    S7 --> S8["8 Patients: one invented patient joined<br/>across CSV, English note, Hindi note, lab JSON"]
    S8 --> S9["9 Run the same ZIP again with the same key:<br/>same pseudonyms"]
```

Talking points for each step:

1. Everything runs on this laptop; the pipeline blocks its own network access.
2. The key is never stored; it decides every pseudonym and date shift.
3. Real pipeline stages, not an animation.
4. Files that cannot be cleaned safely are held back and encrypted, never released.
5. Names, IDs, phones, addresses go; doses, vitals, diagnoses and doctors stay; dates move by
   one secret offset per patient.
6. Scored with the practice answer key and attacked with a voter-roll registry.
7. Mixed formats and scripts: CSV, English and Hindi notes, JSON, a PDF that is held back.
8. One person, four files, one pseudonym.
9. Same key and the same records give the same pseudonyms; a new key gives all new ones.
   (Batches join only while each patient keeps the same identifiers, see section D.)
