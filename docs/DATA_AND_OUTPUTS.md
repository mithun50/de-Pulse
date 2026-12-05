# Data and outputs

## Supported input

From `depulse/ingest.py`. The format is decided by content and extension together; the output
keeps the input's folder and format.

| Input | How it is read |
|---|---|
| `.csv`, `.tsv`, `.tab`, `.psv` | table; comma, tab or pipe (a `.csv` whose first line has more tabs than commas is read as tab separated) |
| `.json`, `.fhir`, `.geojson` | JSON document, including FHIR R4 bundles; depth limit `ingest.max_json_depth` (200) |
| `.jsonl`, `.ndjson` starting with `{` or `[` | one JSON document (several lines do not parse and are quarantined) |
| `.txt`, `.text`, `.log`, `.md`, `.note`, `.notes`, no extension, other extensions | free text note |
| `.xml`, `.html`, `.htm`, `.pdf`, `.jpg`, `.jpeg`, `.png`, any binary | quarantined |

Encodings: UTF-8 with or without BOM, UTF-16 (LE or BE, with or without BOM), cp1252. Text
that looks like broken UTF-8 (mojibake) is quarantined. Output is always written as UTF-8 with
the input's line endings.

Languages: English, Hindi in Devanagari, and Hinglish (Hindi in Latin letters), mixed within a
note.

## Practice data (`practice/`)

A synthetic data set with an answer key, vendored from the public
`Reinforce-SST/Secret-Wards-ToolKit` under its MIT licence (`practice/LICENSE`). No real
patients.

| Path | Content |
|---|---|
| `practice/dev/input/` | 200 files from four hospitals: billing 4, clean 4, discharge 26, fhir 19, lab 40, misc 14, notes 11, opd 30, prescriptions 47, registration 5 |
| `practice/dev/truth/truth.json` | the answer key: every piece of personal data, medical value and patient link |
| `practice/dev/truth/raw_attack.json` | attack results on the raw input |
| `practice/dev/attacker/` | `registry.csv` (voter-roll style population), `known_facts.jsonl`, README |
| `practice/dev/dataset_manifest.json` | data set description |
| `practice/check_dev.py` | scores a release against the answer key |
| `practice/validate_output.py` | checks the output format |
| `practice/scoring.toml`, `practice/docs/` | the kit's scoring rules and its SPEC, SCORING, DATASET and ATTACKS documents |

The files are byte-exact test input; `.gitattributes` stops git from changing their line
endings.

## Demo data (`samples/`)

`samples/upload_demo/` holds five records written for demos and tests (all invented): an OPD
CSV with three patients, an English discharge summary, a Hindi nursing note, a lab JSON and a
PDF placeholder that must be quarantined. One invented patient appears in four of the files.
`samples/upload_demo.zip` is the same set as one archive.

## Output

```mermaid
%% name: output-layout
flowchart LR
    O[("output folder")] --> S["sanitized/<br/>cleaned files, same folders<br/>and formats"]
    O --> R["report.json<br/>every input file by SHA-256,<br/>status, counts"]
    O --> J["records.jsonl<br/>one line per record:<br/>file, loc, patient"]
    O --> Q["quarantine/<br/>encrypted held files<br/>and manifest.json"]
    S --> REL(["The release<br/>to share"])
    R --> REL
    J --> REL
    Q --> LOC(["Stays on<br/>this machine"])
```

### `report.json` (written by `depulse/cli.py`)

| Field | Meaning |
|---|---|
| `schema` | `depulse-report/1` |
| `files[]` | one entry per input file, in input order: `input_sha256`, `output` (`sanitized/...` or null), `status` (`sanitized` or `quarantined`), `reason` (for quarantined files) |
| `counts.files_total`, `files_sanitized`, `files_quarantined` | file counts |
| `counts.records_processed` | records written to `records.jsonl` |
| `counts.identifiers_detected` | personal data spans found, plus leak-gate hits |
| `counts.records_linked` | records with a patient pseudonym |
| `counts.records_generalized` | records where an age, location or rare value was coarsened |
| `counts.records_suppressed`, `records_quarantined` | always 0 in this version |
| `entities` | count of detected spans by type (`NAME`, `PHONE`, `MRN`, `PIN`...) |
| `timing.seconds` | wall time of the run |
| `resources.peak_rss_mb` | peak memory (0.0 when it cannot be measured) |

No file names, no values from records: the report is safe to share.

### `records.jsonl`

One JSON object per line, sorted by file then location:

| Field | Meaning |
|---|---|
| `file` | the released file, `sanitized/...` |
| `loc` | `row:N` for a table row (0 is the first data row), a JSON pointer such as `/results/0`, or `doc` for a whole note |
| `patient` | the pseudonym, or null when the record was not linked |

### `quarantine/`

`<hmac>.bin` blobs (AES-256-GCM, one random key per file) and `manifest.json` listing for each
blob the input SHA-256, the reason, the wrapped key and the algorithm. See
[PRIVACY_MODEL.md](PRIVACY_MODEL.md).

## A real example

Produced with `DEPULSE_SECRET=docs-example-key python main.py --progress --input
samples/upload_demo --output <scratch folder>` on this repository. Pseudonyms depend on the
secret, so yours will differ.

stderr and stdout:

```
stage: ingest
stage: learn
stage: detect
stage: link
stage: privacy
stage: rewrite
stage: report
depulse: files 5 sanitized 4 quarantined 1 records 7 linked 7
```

Output files:

```
quarantine/93d31ca9efaae97a859ffd1eb1ca059a.bin
quarantine/manifest.json
records.jsonl
report.json
sanitized/lab/lab_results.json
sanitized/opd/discharge_meena.txt
sanitized/opd/nursing_note_hi.txt
sanitized/opd/opd_visits.csv
```

`records.jsonl`: the invented patient who appears in four files has one pseudonym in all of
them.

```json
{"file": "sanitized/lab/lab_results.json", "loc": "/results/0", "patient": "PSN-VGVKNWFJ"}
{"file": "sanitized/lab/lab_results.json", "loc": "/results/1", "patient": "PSN-BZYSSASV"}
{"file": "sanitized/opd/discharge_meena.txt", "loc": "doc", "patient": "PSN-VGVKNWFJ"}
{"file": "sanitized/opd/nursing_note_hi.txt", "loc": "doc", "patient": "PSN-VGVKNWFJ"}
{"file": "sanitized/opd/opd_visits.csv", "loc": "row:0", "patient": "PSN-VGVKNWFJ"}
{"file": "sanitized/opd/opd_visits.csv", "loc": "row:1", "patient": "PSN-DBSPQNPV"}
{"file": "sanitized/opd/opd_visits.csv", "loc": "row:2", "patient": "PSN-BZYSSASV"}
```

`report.json` counts and entities:

```json
"counts": {
  "files_total": 5, "files_sanitized": 4, "files_quarantined": 1,
  "records_processed": 7, "identifiers_detected": 35, "records_linked": 7,
  "records_generalized": 7, "records_suppressed": 0, "records_quarantined": 0
},
"entities": {"HOUSE": 1, "MRN": 7, "NAME": 12, "PHONE": 7, "PIN": 4, "VILLAGE": 4}
```

The PDF placeholder is listed with `"output": null, "status": "quarantined", "reason":
"unsupported_binary"`.

`sanitized/opd/opd_visits.csv`, before and after:

```
uhid,patient_name,age,gender,phone,village,district,pin,visit_date,diagnosis,bp,fbs_mg_dl
LKO-552871,Meena Kumari Yadav,47,F,9415023876,Bakshi Ka Talab,Lucknow,226201,03-11-2026,Type 2 diabetes mellitus,138/88,162
```

```
uhid,patient_name,age,gender,phone,village,district,pin,visit_date,diagnosis,bp,fbs_mg_dl
PSN-VGVKNWFJ,PSN-VGVKNWFJ,40-59,F,[PHONE],Uttar Pradesh,Uttar Pradesh,******,22-02-2027,Type 2 diabetes mellitus,138/88,162
```

What happened to each value:

| Column | Treatment |
|---|---|
| `uhid`, `patient_name` | the patient's pseudonym |
| `age` | band `40-59`: a 10-year band needs `age.k_patients` (2) patients with the same gender, band and district; here she is alone, so the 20-year band is used |
| `phone` | `[PHONE]` |
| `village`, `district` | the state, because fewer than `location.k_patients` (3) patients share her gender, band and district |
| `pin` | `******`: when the location is raised, the 3-digit PIN prefix is masked too (`raise_location` in `depulse/privacy.py`) |
| `visit_date` | shifted by this patient's keyed offset, same format |
| `diagnosis`, `bp`, `fbs_mg_dl` | kept exactly |

On a small release like this every patient is rare, so the privacy plan generalizes more than
on the 200-file practice set.
