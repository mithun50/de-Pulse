# de-Pulse web console: end-to-end test report

| | |
|---|---|
| Date | 5 Dec 2026 |
| Build | de-Pulse 0.1.0, web console (`depulse_web/`) |
| Machine | Windows 11, Python 3.13.13, FastAPI 0.165.1, uvicorn 0.55.0 |
| Browser | Chrome, driven through the Claude in Chrome extension (real clicks, typing and file uploads) |
| Data | `practice/` (200 synthetic files with answer key) and `samples/upload_demo/` (5 synthetic files written for this test) |
| Result | **All 30 browser cases pass** after 7 UI fixes made during the session; **363 automated tests pass** (3 platform skips); 3 engine findings left open (below) |

All data is synthetic. Screenshots are in [`screenshots/`](screenshots/).

> Note: after this test the console's wording was simplified (for example "Released" became
> "Cleaned", "Quarantined" became "Held back", "pseudonym" became "patient code"). Behaviour did
> not change; the simplified UI was walked again in the browser and a fresh sample run gave the
> same numbers. Current screenshots are in [`../screenshots/`](../screenshots/).

## 1. Automated tests

```bash
.venv\Scripts\python -m pytest -q        # 363 passed, 3 skipped
.venv\Scripts\python tools/ci_gate.py --input practice/dev/input --truth practice/dev/truth/truth.json   # GATE OK
```

`tests/test_web.py` (14 tests) covers the API end to end: practice run with answer key and
attack, folder upload, ZIP with an unsafe entry, unsafe paths, input validation, the secret
never reaching disk, the diff, cross-file linking on the demo set, and pseudonyms across runs
(same secret equal, new secret all different). The skips are two adversarial surfaces the
generator does not tweak and one POSIX-only FIFO test.

## 2. Browser cases

| # | Area | Case | Expected | Result |
|---|---|---|---|---|
| 1 | New run | Page loads, practice set preselected | 200 files, 612.1 KB shown | Pass |
| 2 | New run | No secret | Run disabled, hint "Enter or generate a secret..." | Pass |
| 3 | New run | Secret of 3 characters | Run stays disabled | Pass |
| 4 | Upload | 5 files through *Choose files* | Listed with sizes, total 1.8 KB, source switches to *Your files* | Pass ([01](screenshots/01-new-run-upload.jpg)) |
| 5 | Run | Upload run with typed secret | Opens run page, completes | Pass |
| 6 | Progress | Practice run | Stepper walks all 9 stages, elapsed time updates | Pass |
| 7 | Overview | Upload run | 4 of 5 released, PDF quarantined as `unsupported_binary`, 3 patients, 7 records 100% linked | Pass ([02](screenshots/02-upload-run-overview.jpg)) |
| 8 | Overview | Practice run numbers match the API | 192/200, 816 records, 774 linked, 50 pseudonyms, 3,559 identifiers | Pass ([10](screenshots/10-practice-overview.jpg)) |
| 9 | Linking | One invented patient across CSV, discharge note, Hindi note, lab JSON | One pseudonym, 4 records | Pass (`PSN-PZNACCQN`) |
| 10 | File view | Hindi nursing note | Devanagari renders, changes highlighted on both sides | Pass ([03](screenshots/03-file-view-hindi-note.jpg)) |
| 11 | File view | Discharge summary | Names, IDs, address, phone, DOB replaced; dates shifted; doctor and treatment kept | Pass |
| 12 | Content | Released CSV | No name, phone, village or PIN; BP, FBS and diagnoses kept exactly | Pass |
| 13 | ZIP | Upload `samples/upload_demo.zip` | Extracted with folders `lab/`, `opd/` | Pass |
| 14 | Secret | ZIP run with the **same** secret as case 5 | Same 3 pseudonyms as case 5 | Pass |
| 15 | Secret | ZIP run with a **different** secret | 3 new pseudonyms, same grouping (4, 2, 1) | Pass |
| 16 | Errors | A file named `.zip` that is not a ZIP | Message shown, stays on page, button resets, no run created | Pass ([04](screenshots/04-error-broken-zip.jpg)) |
| 17 | Files | Search "discharge" | 28 of 200 | Pass |
| 18 | Files | Folder filter `lab`, then *Released* | 40 of 200 | Pass |
| 19 | Files | *View files* link from Quarantined card | Opens list filtered to 8 quarantined `misc/` files | Pass |
| 20 | Files | Row click, then *Next file* | Opens file view, next moves to the next file | Pass |
| 21 | Download | One released file | 200, sent as attachment | Pass |
| 22 | Download | All 8 quarantined files | 404 for each | Pass |
| 23 | Download | Release ZIP | 200, valid ZIP, 191 KB | Pass |
| 24 | Patients | Search with lower case part of a pseudonym | Finds it (50 to 1) | Pass |
| 25 | Privacy | Answer key panel | 0 of 3,230 leaked, 0 of 4 canaries, 97.7% kept, 1.00 / 1.00 | Pass ([11](screenshots/11-privacy-answer-key.jpg)) |
| 26 | Privacy | Attack chart | Raw against release per attack, labelled, overall 5.36% | Pass ([12](screenshots/12-privacy-attacks.jpg)) |
| 27 | Runs | History, delete with two clicks | Row removed and `runs/ui/<id>` gone from disk | Pass after fix 5 ([05](screenshots/05-runs-history.jpg)) |
| 28 | Pages | Policy, How it works, Report | Render real `config/policy.yaml` and `report.json` | Pass ([06](screenshots/06-policy.jpg), [07](screenshots/07-how-it-works.jpg), [08](screenshots/08-report.jpg)) |
| 29 | Routing | `#/nowhere` and an unknown run id | "Page not found"; error callout | Pass |
| 30 | Theme | Light and dark, all pages; console errors | Both readable; no console errors or CSP violations | Pass ([09](screenshots/09-dark-theme-file-view.jpg)) |

## 3. Bugs found and fixed in this session

| # | Bug | Fix |
|---|---|---|
| 1 | The progress page printed a stray `null` under the stepper | Pass an empty string instead of `null` to `replaceChildren` |
| 2 | Each progress refresh went through the router and flashed "Loading" | Poll in place (`pollRun`); re-route once when the run finishes |
| 3 | A `.card + .card` rule pushed the right column 18 px lower | Spacing only inside `.stack` |
| 4 | Attack chart: zero values drew a 2 px bar; the 0 to 100% axis did not line up with the bars | Zero bars hidden; axis replaced by a note (every bar carries its value) |
| 5 | Delete confirmation expired after 3 s, so a slower second click only re-armed it | Window raised to 6 s |
| 6 | The brand could wrap as "de-" / "Pulse" at the end of a line ([07](screenshots/07-how-it-works.jpg) shows it before the fix) | Brand always rendered as one unbreakable span |
| 7 | Tab bar showed a scrollbar | `overflow-y: hidden`, no scrollbar |

A test of mine was wrong once: it treated file 195 as quarantined; it is a released registration
CSV. Re-checked against the 8 real quarantined files: all 404 (case 22).

## 4. Engine findings (open, nothing leaks)

Seen on the hand-written demo set, not on the practice set. None exposes personal data; they
affect how the release reads.

| # | Finding | Where | Effect |
|---|---|---|---|
| E1 | A three-part name becomes the pseudonym twice: `Patient Name: PSN-PZNACCQN PSN-PZNACCQN` | `opd/discharge_meena.txt` | Cosmetic |
| E2 | In Devanagari, the middle name part `कुमारी` (Kumari) is kept between two pseudonyms | `opd/nursing_note_hi.txt` | A very common name part survives |
| E3 | In Devanagari, the husband `रमेश यादव` gets the **patient's** pseudonym instead of `[RELATIVE]` (the English note handles the same husband correctly) | `opd/nursing_note_hi.txt` | The relative reads as the patient |

Expected behaviour, not a bug: in a 5-file release almost every diagnosis is unique, so the
rare-value rule generalises "Type 2 diabetes mellitus with diabetic ketoacidosis (E11.1)" to its
ICD chapter. This is the documented limitation "rarity is judged within one release"; on the
200-file practice set 97.7% of medical values are kept.

## 5. Not covered

* **Real folder picker and drag and drop.** The extension sets files directly on an input, so the
  browser's folder paths were not produced by a real folder dialog. Sub-folders were verified
  through the ZIP case and through `test_upload_folder_run`, which sends the same `paths` field
  the page sends.
* **Narrow screens.** The window could not be resized (it stayed 1,536 px wide), so the layout
  below 1,100 px was not checked in a browser.
* **Saving downloads to disk.** Download endpoints were fetched and checked (status, type, ZIP
  signature), not saved.
* **Large uploads** near the 500 MB limit and the 2 MB preview limit.

## 6. Re-running the browser pass

1. `.venv\Scripts\python -m depulse_web --open`
2. Run the practice set with a generated secret; check cases 6, 8, 19 to 26.
3. Upload the five files in `samples/upload_demo/` with the secret `hackbites-demo-key-01`;
   check cases 7, 9 to 12.
4. Upload `samples/upload_demo.zip` with the same secret, then with another one; check 13 to 15.
5. Walk Runs, Policy, How it works, Report, both themes; delete one test run.
