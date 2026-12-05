# Showing de-Pulse to judges (5 minutes)

All data is invented. Setup (once, before judges arrive):

```powershell
.venv\Scripts\python -m depulse_web --runs-dir runs/judges          # keep this terminal open; copy the link it prints
.venv\Scripts\python tools/judges_setup.py --link "<the link>"      # loads the two runs below
```

Open the printed link in the browser. Two runs are ready under **Runs** (key `hackbites-2026-demo`):

| Run | What it shows |
|---|---|
| Practice data set (200 files, 4 hospitals) | the scored result: 0 of 3,230 personal details left, 97.7% of medical values kept, 100% correct patient matching, attack risk about 5% |
| `judges_demo.zip` (13 files, 2 hospitals, 7 patients) | the hard cases, below |

## Walkthrough of the judges' set

1. **Overview**: 11 of 13 files cleaned; the scanned PDF and the broken JSON are held back, each with a plain reason.
2. **Files > `discharge/Discharge_Summary_Kamlesh_Yadav_BBK-20931.txt`**: name, UHID, address, phone, relative and attendant phone removed; even the file name is renamed. COPD treatment, SpO2 and inhalers unchanged.
3. **Files > `notes/nursing_note_ward5.txt`**: a Hindi (Devanagari) note with a Hinglish line: name, husband, village, phone and the son "beta Suresh" removed.
4. **Files > `fhir/bundle_LKO-771204.json`**: a FHIR R4 bundle; identifiers, ABHA, phone, address and birth date go, the HbA1c observation stays.
5. **Patients**: Kamlesh appears in two hospitals under two IDs (BBK-20931 and LKO-771702) and gets **one** code across the registration, discharge, referral and insurance claim. Ramvati's Hindi note links to her English registration.
6. **Privacy check** (on the practice run): did anything leak, and the attack chart.

## Let judges check it themselves

```powershell
$env:DEPULSE_SECRET = "any-key-they-choose"
.venv\Scripts\python main.py --input samples/judges_demo --output out_judges
.venv\Scripts\python tools/check_planted.py --output out_judges --key samples/judges_demo_key.json
```

Expected: `Personal details still visible: 0 of 71` and `Medical values kept: 12 of 12`.
They can also upload their own CSV, JSON or text notes on **New run**.

**If judges ask for a live prototype:** on **New run**, drop the three CSV files from `data/`
(an invented Bengaluru OPD register, lab results and admissions; 8 patients). Expected: 3 of 3 files
cleaned, 8 patients, each patient with one code across all three files. Details:
[samples/DATA_FOLDER.md](../samples/DATA_FOLDER.md).

## Honest notes, if asked

* In a 13-file set most diagnoses belong to one patient, so the rare-value rule replaces them with
  their ICD chapter (privacy first). On the 200-file set 97.7% of medical values are kept exactly.
* Known open items: a Hindi middle name such as "कुमारी" can survive between two codes, and patient
  codes stay the same across batches only when the patient's IDs are the same. See
  [SECURITY_REVIEW.md](SECURITY_REVIEW.md).
