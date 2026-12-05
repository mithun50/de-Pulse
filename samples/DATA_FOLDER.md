# `data/`: dummy CSV files for a live prototype demo

All invented (Bengaluru hospital, 8 patients). Kept as plain CSV only, so the whole folder can be
uploaded or run as it is. The answer key is `samples/data_key.json` (kept outside `data/`, so it is
not cleaned along with the data).

| File | What it holds |
|---|---|
| `opd_register_bengaluru.csv` | 14 OPD visits: name, UHID, DOB, mobile, Aadhaar, ABHA, address, PIN, notes naming relatives, vitals, HbA1c, prescriptions |
| `lab_results.csv` | 10 lab results with free-text remarks ("Report to wife Lakshmamma", "Came from Thimmanahalli village") |
| `admissions.csv` | 5 admissions with emergency contacts and PMJAY / insurance IDs |

The same patient appears in all three files and gets one code across them.

```powershell
$env:DEPULSE_SECRET = "any-secret-key"
.venv\Scripts\python main.py --input data --output out_data
.venv\Scripts\python tools/check_planted.py --output out_data --key samples/data_key.json
```

Expected: `Personal details still visible: 0 of 89`, `Medical values kept: 15 of 15`, 8 patients.
Each procedure in `admissions.csv` belongs to one patient only, so the rare-value rule shows it as
"Procedure (generalized)".
In the console: **New run**, then drop the three CSV files.
