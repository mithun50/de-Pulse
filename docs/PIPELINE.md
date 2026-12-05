# The pipeline, stage by stage

Entry point: `python main.py --input <dir> --output <dir> [--policy <yaml>] [--progress]`,
which calls `main()` in `depulse/cli.py`. The stages below follow that function in order. With
`--progress`, the name in brackets is printed to stderr as `stage: <name>` when the stage starts
(stage names only, never data).

```mermaid
%% name: pipeline-stages
flowchart LR
    S0["Start<br/>guards, secret, policy"] --> S1["1 Ingest<br/>(ingest)"]
    S1 --> S2["2 Learn<br/>(learn)"]
    S2 --> S3["3 Detect<br/>(detect)"]
    S3 --> S4["4 Evidence and link<br/>(link)"]
    S4 --> S5["5 Privacy plan<br/>(privacy)"]
    S5 --> S6["6 Propagate, rewrite,<br/>leak gate, write<br/>(rewrite)"]
    S6 --> S7["7 report.json and<br/>records.jsonl<br/>(report)"]
```

## 0. Start

`depulse/cli.py` first:

1. installs PII-free error hooks and blocks the network (`depulse/guard.py`);
2. reads `DEPULSE_SECRET` once and removes it from the environment; if it is missing the run
   stops with exit code 2;
3. derives the keys (`depulse/crypto.py`) and loads the policy (`depulse/policy.py`);
4. refuses a missing input folder, or an output folder equal to or inside the input (exit
   code 2);
5. creates `sanitized/` and, when `quarantine.vault` is `encrypted`, the vault.

## 1. Ingest

Every path under the input is listed, sorted by relative path, and read once. Links are never
followed. Each file becomes a `Doc` with records and slots (`depulse/ingest.py`):

* a CSV/TSV row is a record `row:N`, each cell a slot; the header is a file-level slot;
* a JSON document is split into records by JSON pointer (`/visits/3`), each leaf and key a slot;
* a text note is one record `doc`;
* the file name is a slot too, so a name in a file name is found and the file is renamed.

Anything that cannot be cleaned safely is quarantined with a reason code. The decision order:

```mermaid
%% name: ingest-quarantine
flowchart TD
    F["Next file"] --> L{"Link?"}
    L -->|"yes"| QL["symlink"]
    L -->|"no"| R{"Regular file?"}
    R -->|"no"| QS["special_file"]
    R -->|"yes"| RD{"Readable?"}
    RD -->|"no"| QU["unreadable"]
    RD -->|"yes"| SZ{"Larger than<br/>ingest.max_file_mb?"}
    SZ -->|"yes"| QT["too_large"]
    SZ -->|"no"| E{"Empty?"}
    E -->|"yes"| QE["empty_file"]
    E -->|"no"| MG{"Binary magic bytes<br/>(PDF, JPEG, PNG, ZIP...)?"}
    MG -->|"yes"| QB["unsupported_binary"]
    MG -->|"no"| DC{"Decodes as UTF-8, UTF-16<br/>or clean cp1252?"}
    DC -->|"no"| QD["undecodable_text"]
    DC -->|"yes"| CT{"More than 1% control<br/>characters?"}
    CT -->|"yes"| QB
    CT -->|"no"| ST{"Starts with a tag '<'?"}
    ST -->|"yes"| QM["unsupported_markup"]
    ST -->|"no"| EX{"Extension"}
    EX -->|".json .fhir .geojson"| JS{"Starts with { or [ ,<br/>depth within limit,<br/>parses?"}
    JS -->|"not JSON"| QJ["malformed_json"]
    JS -->|"too deep"| QDP["too_deep"]
    JS -->|"ok"| OKJ(["JSON document"])
    EX -->|".csv .tsv .tab .psv"| CS{"Looks like JSON?"}
    CS -->|"yes"| QF["format_mismatch"]
    CS -->|"no"| CP{"CSV parses<br/>and has rows?"}
    CP -->|"parse error"| QC["malformed_csv"]
    CP -->|"no rows"| QE
    CP -->|"ok"| OKC(["CSV or TSV table"])
    EX -->|".xml .html .htm .pdf .jpg .jpeg .png"| QX["unsupported_format"]
    EX -->|"anything else"| OT{"Looks like JSON with a<br/>non-text extension?"}
    OT -->|"yes"| QF
    OT -->|"no"| OKT(["Text note"])
```

Notes from the code:

* `.jsonl` and `.ndjson` content that starts with `{` or `[` goes to the JSON parser as one
  document. A file with several JSON lines does not parse and is quarantined as
  `malformed_json`.
* A parser crash on any file gives `handler_error`; so does a crash in detection or rewriting.
* `residual_pii` comes later, from the leak gate (stage 6).
* Quarantined files are encrypted into `quarantine/` (not for links, whose target is only
  hashed).

## 2. Learn

`learn_doc` in `depulse/detect/engine.py` reads all parsed documents once and collects
knowledge that makes free-text detection context aware: identifier shapes from ID columns and
labels (a value like `SNJ/26/064127` becomes a pattern that also matches `SNJ-26-064127`), full
names from name columns, villages, PINs and identifier digit cores. `infer_date_orders` in
`depulse/cli.py` decides day-month or month-day order per file from unambiguous dates, with a
vote across files that share file-name tokens.

## 3. Detect

Each slot is detected on a normalized view (`depulse/textnorm.py`). Detectors run in layers
(`depulse/detect/`):

```mermaid
%% name: detection-layers
flowchart TD
    T["Slot text"] --> N["Normalize<br/>NFKC, invisible characters, homoglyphs,<br/>Indic digits, decoded escapes"]
    N --> P["1 Protect layer<br/>doctors, drugs and doses, vitals, labs,<br/>ICD codes, wards, hospitals"]
    P --> I["2 Identifiers<br/>Aadhaar, ABHA, phones, PAN, e-mail,<br/>insurance, labelled IDs"]
    I --> SH["3 Learned ID shapes"]
    SH --> FS["4 Field semantics<br/>typed headers and keys"]
    FS --> CN["5 Context names<br/>labels, relation markers, honorifics,<br/>postpositions, gazetteer pairs"]
    CN --> AD["6 Addresses<br/>house, mohalla, landmark,<br/>village, tehsil, PIN"]
    AD --> EN["7 Encoded payloads<br/>base64 and hex with PII"]
    EN --> SP(["Spans with type and role<br/>(patient, relative, other)"])
```

Nothing inside a protected span is redacted. Column types are only a prior: every cell still
goes through the free-text detectors. Long text is detected in overlapping windows. Details and
examples: README, section "How each part works".

## 4. Evidence and linking

For every record, `extract_evidence` (`depulse/link.py`) collects identity evidence: strong IDs,
phones, names, mentions, relatives, DOB, ages, gender, village, district, Aadhaar last four
digits. Then `link()` groups records into patients.

```mermaid
%% name: linking-ladder
flowchart TD
    R["Records with person evidence"] --> X{"Holds several patients?<br/>(index of many UHIDs)"}
    X -->|"yes"| SKIP(["Not linked"])
    X -->|"no"| L1["L1: shared strong ID<br/>MRN or UHID, Aadhaar, ABHA,<br/>PAN, insurance, e-mail"]
    L1 --> L2["L2: shared phone"]
    L2 --> L3["L3: same full name plus a clue<br/>DOB, relative, or village<br/>with birth year within one"]
    L3 --> L4["L4: given name plus<br/>the relative's name"]
    L4 --> U{"Every merge:<br/>conflict on pooled evidence?"}
    U -->|"gender, DOB, Aadhaar, ABHA, PAN,<br/>Aadhaar last 4, incompatible names,<br/>birth years apart"| NO(["Merge refused"])
    U -->|"no conflict"| YES(["Clusters merged"])
```

* L1 and L2 index records by value; L3 and L4 run in up to 6 rounds over name-token blocks.
* In L3 and L4 the weaker side must have exactly one candidate, so a fragment that fits two
  people is never linked. Candidates with identifiers are preferred.
* Each merge is checked against cannot-link constraints on the **pooled** evidence of both
  clusters (`conflict()`), so one bad edge cannot chain different people together.
* A phone alone does not make a record a patient record.

Each cluster gets a canonical key (its smallest identifier, or the first record location) and
a pseudonym `PSN-` + 8 letters from HMAC-SHA256 of that key (`Keys.pseudonym` in
`depulse/crypto.py`). Letters exclude I, L, O and U, and no digits are used, so a pseudonym can
never echo a real ID's digits. A collision gets a salted retry.

## 5. Privacy plan

Per cluster, `depulse/cli.py` builds a profile (ages, gender, district) and asks
`depulse/privacy.py` and `depulse/rare.py` for one plan per patient:

```mermaid
%% name: privacy-plan
flowchart TD
    PR["Patient profile<br/>ages, gender, district"] --> SH["Date shift<br/>keyed, plus or minus 30 to 365 days, never 0"]
    PR --> AB{"10-year band shared by<br/>k_patients (gender, band, district)?"}
    AB -->|"yes"| B10["10-year band"]
    AB -->|"no"| B20["20-year band"]
    B10 --> LOC{"Fewer than location.k_patients<br/>share (gender, band, district)?"}
    B20 --> LOC
    LOC -->|"yes"| ST["Publish the state"]
    LOC -->|"no"| DI["Publish the district"]
    PR --> RV{"Diagnosis or procedure shared by<br/>max_profiles_rare or fewer patients?"}
    RV -->|"yes"| CH["ICD-10 chapter or<br/>generic category"]
    RV -->|"no"| EXV["Kept exactly"]
    ST --> KC["Widen bands so k_condition patients<br/>with the same published condition<br/>fit each other's demographics"]
    DI --> KC
```

Values in `config/policy.yaml` today:

| Setting | Value | Effect |
|---|---|---|
| `dates.shift_min_days`, `shift_max_days` | 30, 365 | one keyed shift per patient, sign from the key |
| `dob.mode` | `suppress` | DOB removed (a true DOB undoes age banding) |
| `age.ladder` | [10, 20] | band widths tried in order |
| `age.top_code` | 80 | 80 and above become `80+` |
| `age.k_patients` | 2 | a 10-year band needs 2 patients sharing gender, band, district |
| `age.k_condition` | 3 | targeted-attack defence (`widen_for_conditions`) |
| `location.keep_level`, `fallback_level`, `k_patients` | district, state, 3 | district kept unless fewer than 3 share it |
| `location.pin_prefix_digits` | 3 | PIN fields keep 3 digits (`229***`) |
| `rare_values.enabled`, `max_profiles_rare` | true, 2 | rare clinical values generalized |
| `ingest.max_file_mb`, `max_json_depth` | 200, 200 | ingest limits |
| `quarantine.vault` | `encrypted` | AES-256-GCM vault in `quarantine/` |

## 6. Propagate, rewrite, leak gate, write

1. **Propagate.** The name tokens of each patient (and their relatives) are searched in every
   record of that patient, so a bare "Shahid" in a note is caught.
2. **Rewrite** (`depulse/rewrite.py`). Each span is replaced:

| Detected | Released as |
|---|---|
| patient name | the pseudonym (`PSN-...`), or `[PATIENT]` if unlinked |
| relative name | `[RELATIVE]`; other people `[PERSON]` |
| MRN or UHID in content | the pseudonym, or `REC-` + an opaque code |
| date | shifted by the patient's offset, same format |
| age | the patient's band (`40-59`, `80+`) |
| DOB | removed (suppress mode) |
| village, tehsil in a field | the district; in text a placeholder |
| PIN in a field | first 3 digits plus `***` |
| phone, Aadhaar, e-mail and other IDs | typed placeholders such as `[PHONE]` |

   Files are written back in their own format (CSV quoting, JSON structure, text line endings).
   A file name that held personal data is renamed with an opaque keyed code.
3. **Leak gate** (`depulse/gate.py`). Every value detected in the file goes into an in-memory
   ledger. The serialized output is re-scanned for each of them (name tokens in both scripts,
   digit identifiers across any separators, e-mails, address strings). Hits outside protected
   spans become `[REDACTED]`.

```mermaid
%% name: rewrite-gate
flowchart TD
    W["Rewritten file text"] --> G1{"Gate scan:<br/>any ledger value left?"}
    G1 -->|"no"| J{"JSON or FHIR still valid?"}
    G1 -->|"yes"| RED["Redact hits"]
    RED --> G2{"Second scan:<br/>still dirty?"}
    G2 -->|"yes"| Q["Quarantine:<br/>residual_pii"]
    G2 -->|"no"| J
    J -->|"yes"| OUT["Write to sanitized/<br/>UTF-8"]
    J -->|"no"| H["Quarantine:<br/>handler_error"]
```

## 7. Report

`records.jsonl` gets one line per record (file, location, pseudonym or null), sorted.
`report.json` lists every input file by SHA-256 with its status and reason, plus counts,
entity totals, time and peak memory. stdout gets one line:
`depulse: files N sanitized N quarantined N records N linked N`. Field details:
[DATA_AND_OUTPUTS.md](DATA_AND_OUTPUTS.md).
