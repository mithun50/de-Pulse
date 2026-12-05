# Sample data for demos

Everything here is invented. No real patient, phone number, Aadhaar, PAN or address is used.

## `judges_demo/` (and `judges_demo.zip`): for judges

13 files from two hospitals (Lucknow City Hospital, Barabanki District Hospital), 7 invented
patients, written to test the hard cases:

| Case | Where |
|---|---|
| English, Hindi (Devanagari) and Hinglish in one note | `notes/nursing_note_ward5.txt`, `discharge/ds_LKO-771322_dengue.txt` |
| Patient name and ID inside the file name | `discharge/Discharge_Summary_Kamlesh_Yadav_BBK-20931.txt`, `prescriptions/rx_LKO-771455.txt` |
| One patient in two hospitals under two IDs (BBK-20931, LKO-771702) | registration TSV, discharge summary, referral letter, insurance claim |
| CSV, TSV, nested JSON, a FHIR R4 bundle, text notes | `registration/`, `lab/`, `fhir/`, `discharge/` |
| Relatives named in passing ("beta Suresh", "wife Shabana") | nursing note, dengue discharge |
| Aadhaar, ABHA, PMJAY and insurance IDs, PAN | `registration/`, `fhir/`, `billing/` |
| A rare disease (Wilson disease) | OPD visits, lab results |
| Files that must be held back: a scanned PDF and a broken JSON | `misc/` |

Check a release against every planted detail:

```powershell
$env:DEPULSE_SECRET = "any-secret-key"
.venv\Scripts\python main.py --input samples/judges_demo --output out_judges
.venv\Scripts\python tools/check_planted.py --output out_judges --key samples/judges_demo_key.json
```

Expected: `Personal details still visible: 0 of 71`, `Medical values kept: 12 of 12`, and 2 files
held back. In a set this small most diagnoses belong to a single patient, so the rare-value rule
replaces them with their ICD chapter; that is the privacy rule working, not a loss of data.

## `../data/`: three dummy CSV files for a live prototype demo

See [DATA_FOLDER.md](DATA_FOLDER.md). Answer key: `data_key.json`.

## `upload_demo/` (and `upload_demo.zip`)

Five small files around one invented patient (Meena Kumari Yadav, UHID LKO-552871) in a CSV, a
discharge note, a Hindi nursing note and lab JSON, plus a PDF placeholder. Used by the demo video
and the browser tests.
