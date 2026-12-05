# de-Pulse web console: user guide

The console is a page in your browser for cleaning hospital records and checking the result.
It runs on this computer only (`127.0.0.1`) and never uses the internet.

![Overview of a finished run](screenshots/overview.jpg)

## Words used in the console

| In the console | Meaning | Technical name |
|---|---|---|
| Patient code | The stand-in for a real patient, for example `PSN-PZNACCQN` | pseudonym |
| Cleaned | Personal details removed; safe to share | sanitized |
| Held back | Could not be cleaned safely; kept locked (encrypted) on this computer | quarantined |
| Personal details | Names, IDs, phone numbers, addresses, birth dates | identifiers, PII |
| Secret key | Decides every patient code and date shift | `DEPULSE_SECRET` |

## Start it

```bash
pip install -r requirements-ui.txt          # once
python -m depulse_web --open                # opens http://127.0.0.1:8765/
python -m depulse_web --port 9000           # if 8765 is taken
```

On Windows: `.venv\Scripts\python -m depulse_web --open`. Stop it with `Ctrl+C`.

The console prints a one-time link such as `http://127.0.0.1:8765/?token=...`. Open that link:
it unlocks the console in this browser until the console stops. Without it every page shows
*Locked*. This keeps other websites and other users of the computer out. Details:
[security review](SECURITY_REVIEW.md).

## The flow

```mermaid
flowchart LR
    A["Pick records"] --> B["Set a secret key"]
    B --> C["Start"]
    C --> D["Watch the steps"]
    D --> E["Overview"]
    E --> F["Files: before and after"]
    E --> G["Patients"]
    E --> H["Privacy check (sample data)"]
    E --> I["Download clean files"]
```

### 1. Pick records

![New run](screenshots/new-run.jpg)

* **Sample data**: 200 made-up hospital files that come with the right answers, so the run is
  also scored on the *Privacy check* tab.
* **Your files**: press **Files**, **Folder** (keeps sub-folders) or **ZIP**, or drop files or a
  folder on the box. Tables (CSV, TSV), JSON, FHIR bundles and text notes are cleaned. PDFs and
  images are held back.

### 2. Set a secret key

Type a key of 8 or more characters, or press **Make one**, then copy it somewhere safe.

* **Same key, same codes, with one condition.** Inside one run, a patient has one code in every
  file. Across runs, the code is made from the key and the patient's IDs in that batch (the
  first ID in sorted order, for example `mrn:LKO-552871`). So a later batch gives the same code
  only if the patient appears with the same IDs. If a new ID type appears (say an Aadhaar
  column) or the patient has no ID at all, the code can change. See
  [workflows, section D](WORKFLOWS.md).
* **New key, new codes.** Another key gives completely different codes.
* **Never saved.** The key goes only to the cleaning process. It is not written to disk, logs or
  reports, so a lost key cannot be recovered.

### 3. Start

The page shows each step as it happens: *Read files, Learn layout, Find personal details, Match
patients, Plan protection, Write clean files, Write report*, and for sample data also *Check
answers* and *Test attacks*. Small sets take seconds.

## Reading the result

| Tab | What you see |
|---|---|
| **Overview** | Files cleaned and held back, number of patients, personal details removed; a chart of what was removed; why each held-back file was held back |
| **Files** | Every file with its status. Search, filter by status or folder. Click a file to see it before and after |
| **Patients** | Every patient code and the files and records it appears in |
| **Privacy check** | Sample data only: did anything leak, and can a test attacker find the real person |
| **Report** | What the download contains; the raw `report.json` for developers |

### Before and after

![File view](screenshots/file-view.jpg)

Red marks what was removed from the original. Green marks what the clean file has in its place.
The original never leaves the hospital; only the *After* side is shared. Below the two panes is
the list of patients in the file.

### Patients

![Patients](screenshots/patients.jpg)

Each patient code with every file it appears in. Records that could not be matched with
confidence get no code on purpose: a missing match is safer than joining two different people.

### Privacy check (sample data only)

![Privacy check](screenshots/privacy-check.jpg)

* **Did anything leak?** Personal details left, hidden test markers found, medical values kept,
  and how well patients were matched. These come from the sample data's answer key
  (`practice/check_dev.py`).
* **Can someone find the real person?** A test attacker with a voter list and a few known facts
  tries five attacks, first on the original files, then on the clean files (`tools/redteam.py`).

![Attacks](screenshots/privacy-attacks.jpg)

The console does no maths of its own. Every number is read from the run's files or from these
two tools; if one cannot be read, the page says *n/a* or *not available*.

## Download

**Download clean files** gives a ZIP with:

| Item | Content |
|---|---|
| `sanitized/` | the clean files, same folders and formats (a file name holding personal details is renamed) |
| `report.json` | counts for the run, no personal details |
| `records.jsonl` | which patient code each record belongs to |

Held-back files are never in the download and have no download button.

## Privacy policy page

![Privacy policy](screenshots/policy.jpg)

Shows the rules in plain words, built from the live values in `config/policy.yaml`: patient
codes, date shifts, birth dates, age ranges, places, PIN codes, rare diagnoses and unsafe files.
Edit that file to change a rule; the next run uses it.

## Runs

![Runs](screenshots/runs.jpg)

Every run on this computer. To delete one, press the bin and then **Delete?** within six seconds.
This removes the uploaded copy and all results.

To keep the results but remove the uploaded originals, open the run and press **Delete
originals** (twice). The file list then uses the cleaned file names, so no original file name
(which may contain a patient's name) stays on disk.

| Where | What |
|---|---|
| `runs/ui/<run id>/job.json` | name, times, status (never the key) |
| `runs/ui/<run id>/input/` | the uploaded copy (the sample data is read in place) |
| `runs/ui/<run id>/output/` | clean files, reports and the locked `quarantine/` |
| `runs/ui/<run id>/eval.json`, `attack.json` | sample data only: check and attack results |

`runs/` is not tracked by git.

## Limits

* Up to 5,000 files and 500 MB per upload (after unzipping). Change `MAX_FILES` and
  `MAX_TOTAL_BYTES` in `depulse_web/jobs.py`.
* Files over 2 MB are not shown on screen (a clean one can still be downloaded). Very long files
  are shown without colour marks.
* Paths with `..`, absolute paths, drive letters or control characters are refused, and so is a
  ZIP that contains one. Links inside a ZIP are skipped.

## Safety

* Works on `127.0.0.1` only. Never put it behind a proxy or open it to a network: it shows the
  original patient files.
* The page loads code and styles from itself only (strict Content Security Policy), and shows
  every file's content as plain text, never as HTML.
* Cleaning runs in a separate process with network access blocked.

## Troubleshooting

| Problem | Fix |
|---|---|
| Port in use | `python -m depulse_web --port 9000` |
| "the practice data set is not in this checkout" | `practice/dev/input` is missing; clone the repository again |
| Sample run shows leaks on Windows | git changed line endings in `practice/`. A fresh clone is protected by `.gitattributes`; in an older clone delete `practice` and run `git checkout -- practice` |
| A run shows *Failed* after a restart | It was running when the server stopped. Start it again |

## For developers: API

| Method and path | Purpose |
|---|---|
| `GET /api/info` | version, sample data availability |
| `GET /api/policy` | `config/policy.yaml`, raw text and values |
| `GET /api/runs` / `POST /api/runs` | list runs / start one (`secret`, `source` = `practice` or `upload`, `files`, `paths`) |
| `GET /api/runs/{id}` / `DELETE /api/runs/{id}` | status, summary and checks / delete |
| `GET /api/runs/{id}/files`, `/files/{i}` | file list / one file before and after |
| `GET /api/runs/{id}/patients` | patient codes and their records |
| `GET /api/runs/{id}/report`, `/download`, `/sanitized/{i}` | `report.json` / clean ZIP / one clean file |

More: [architecture](ARCHITECTURE.md), [workflows](WORKFLOWS.md), and the
[end-to-end test report](e2e/E2E_TEST_REPORT.md) (taken before the wording was simplified, so its
screenshots show older labels).

## Sharing the console with testers (tunnel)

The console listens on 127.0.0.1 only. To let testers elsewhere use it, run a tunnel and name its
host so the host check accepts it. Every request still needs the token link.

```powershell
cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8765          # prints https://<name>.trycloudflare.com
.venv\Scripts\python -m depulse_web --runs-dir runs/judges --public-host <name>.trycloudflare.com
```

Or do both in one step (prints the link; Ctrl+C stops both):

```powershell
powershell -ExecutionPolicy Bypass -File tools\share_console.ps1
```

Send testers the `https://<name>.trycloudflare.com/?token=...` link it prints. Rules:

* Dummy data only (`data/`, `samples/`): anyone holding the link can see uploaded originals.
* The link dies when the console restarts (new token) or the tunnel stops (new name).
* Stop both after the session.
