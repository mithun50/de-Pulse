# Development guide

## Setup

Python 3.10 to 3.13 (CI runs all four).

**Windows (PowerShell):**

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -q
```

**Linux or macOS:**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

## Requirements files

| File | For | Contents |
|---|---|---|
| `requirements.txt` | the pipeline (what a hospital install needs) | `cryptography`, `PyYAML` |
| `requirements-ui.txt` | the web console | `requirements.txt` plus `fastapi`, `uvicorn`, `python-multipart` |
| `requirements-dev.txt` | tests and tools | `requirements-ui.txt` plus `pytest`, `faker`, `psutil`, `indic-transliteration`, `httpx` |

The pipeline runs with `requirements.txt` alone; CI checks this in a separate job.

## Repository layout

```
main.py                 pipeline entry point
config/policy.yaml      privacy policy
depulse/                the pipeline
depulse_web/            the local web console (static page in depulse_web/static/)
practice/               synthetic practice data, answer key, attacker files, checkers (MIT)
samples/                synthetic upload demo set and its ZIP
tests/                  unit, end-to-end and web tests
tools/                  dev-only measurement and generation tools
docs/                   documentation (start at docs/README.md)
runs/                   console runs (git-ignored)
```

## Tests

```bash
python -m pytest -q
```

Observed on 5 Dec 2026 (Windows, Python 3.13): **363 passed, 3 skipped**. The skips are two
adversarial surfaces the generator does not tweak and one test that needs POSIX FIFOs.

Main test files: `test_detect.py`, `test_dates.py`, `test_translit.py`, `test_link.py`,
`test_privacy.py`, `test_generalization.py`, `test_robustness.py`, `test_adversarial.py`,
`test_end_to_end.py`, `test_scorecard.py`, `test_web.py`.

## Tools

All tools are for development only. They run on synthetic data; never point them at real
records.

| Tool | What it does | Main arguments |
|---|---|---|
| `tools/ci_gate.py` | runs the pipeline, then `practice/validate_output.py` and `practice/check_dev.py`; fails on any leak, canary, wrong merge, low kept or recall, or FHIR problem | `--input`, `--truth`, `--kit`, `--max-leaks`, `--min-kept`, `--min-recall`, `--min-precision` |
| `tools/chaos_gen.py` | rewrites the practice data with new names, labels, headers, ID, date and phone formats; writes a matching answer key | `--kit`, `--out`, `--seed`, `--variants`, `--verbose` |
| `tools/adversarial_gen.py` | makes a hostile set (tweaked PII, encoded payloads, hostile files) and verifies a release against it | `--kit`, `--out`, `--seed`; `--verify`, `--truth`, `--input` |
| `tools/redteam.py` | the re-identification attacks A1 to A7 against a release | `--output`, `--other`, `--kit`, `--json`, `--raw` |
| `tools/scorecard.py` | estimate of the practice kit's full score | `--output`, `--input`, `--truth`, `--other`, `--repeat`, `--json` and more |
| `tools/sweep.py` | runs every policy variant and compares privacy and utility | `--kit`, `--only` |
| `tools/devcheck.py` | shows leaked entities and lost values against the answer key | `--output`, `--kit`, `--truth`, `--n` |
| `tools/gen_detail.py` | lists every generalization field with input, output and score (prints raw values) | `--output`, `--input`, `--truth`, `--kind` and more |
| `tools/fhir_validate.py` | structural FHIR R4 checks of sanitized bundles | `<folder or file> ...` |
| `tools/build_lexicons.py` | rebuilds the name gazetteers in `depulse/lexicon_data/` from Faker and our own list | none |

Typical commands:

```bash
python tools/ci_gate.py --input practice/dev/input --truth practice/dev/truth/truth.json
python tools/chaos_gen.py --kit practice --out chaos --seed 41
python tools/ci_gate.py --input chaos/41/input --truth chaos/41/truth/truth.json
python tools/adversarial_gen.py --kit practice --out adv --seed 3
DEPULSE_SECRET=dev python main.py --input adv/3/input --output out_adv
python tools/adversarial_gen.py --verify out_adv --truth adv/3/truth/truth.json --input adv/3/input
python tools/redteam.py --output <release> --json result.json
python tools/sweep.py
```

`chaos/`, `adv/`, `out*/` and `runs/` are git-ignored.

## Running the console in development

```bash
python -m depulse_web --open           # http://127.0.0.1:8765/
```

The page has no build step: edit `depulse_web/static/*` and reload (responses are sent with
`Cache-Control: no-store`). Python changes need a server restart.

## Conventions

* **ASCII in code and docs.** Never the en dash or em dash characters: use "to", a comma, a
  colon or a hyphen. Source data in `practice/` keeps its own characters.
* **No personal data in any output channel.** stdout gets counts; errors print exception class
  names only (`depulse/guard.py`); `report.json` names files by SHA-256. Do not add a log line
  that prints a value from a record.
* **No network.** The pipeline blocks sockets; do not add a dependency that phones home.
* **Line endings.** `.gitattributes` sets `practice/** -text`: the practice files are byte-exact
  test input (UTF-16, cp1252 and CRLF on purpose). Converting them made the gate leak 35 pieces
  on Windows.
* **Fail closed.** When in doubt, quarantine; never copy an unprocessed file to `sanitized/`.
* **Determinism.** Same input and secret must give the same bytes; CI compares two runs.

## Adding or changing a detection rule safely

```mermaid
%% name: rule-change
flowchart TD
    A["Write a failing unit test with a<br/>synthetic sentence (tests/test_detect.py)"] --> B["Change the detector<br/>(depulse/detect/)"]
    B --> C["pytest -q"]
    C --> D["ci_gate on the practice data:<br/>0 leaks, kept and recall floors"]
    D --> E["ci_gate on chaos seeds 7, 11 and 21 to 40"]
    E --> F["A fresh, unused chaos seed"]
    F --> G["Adversarial set seed 3 --verify"]
    G --> H{"All clean and<br/>medical values kept?"}
    H -->|"no"| B
    H -->|"yes"| I["Commit"]
```

Rules of thumb:

* Prefer context (labels, relation markers, honorifics, field semantics) over word lists. The
  gazetteers only raise confidence; adding practice patients' names would only hide a gap.
* Check that the change does not redact inside protected clinical spans (doctors, doses,
  vitals, ICD codes): watch the medical values kept number.
* Seeds already used while developing stop measuring generalization. Always check one new seed.
