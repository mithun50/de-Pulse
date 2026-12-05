# Privacy and security model

## What de-Pulse protects against

Two threats:

1. **Re-identification from the release.** Someone receives the shared release and tries to
   find real people in it, using public lists and facts they know.
2. **A breached machine.** One day the disk of the machine that ran de-Pulse is stolen. The
   attacker gets the disk, not the memory of a running process.

## The attacker we measure against

The practice kit describes the attacker (`practice/docs/ATTACKS.md`); `tools/redteam.py`
re-implements it. The attacker holds:

| Source | What it gives |
|---|---|
| The release | everything in `sanitized/` and the pseudonyms in `records.jsonl` |
| A voter-roll style registry | the whole population, four to five times the patients: name, relative, gender, age, house, mohalla, village, tehsil, district, PIN |
| A leaked contact list | for many people: phone, e-mail, last four Aadhaar digits |
| Known facts | for some patients: one true visit date, the hospital, sometimes the condition, length of stay; decoys mixed in |
| Public knowledge | transliteration tables, place gazetteers, rare-disease vocabulary |

The attacks, in short:

| Attack | Idea | de-Pulse defence |
|---|---|---|
| A1 direct exposure | any name or direct identifier left anywhere, including file names | detection, name propagation, leak gate, file renaming |
| A2/A3 record linkage | filter registry candidates by phone, age, gender, district, village, PIN | identifiers removed, age bands, village and PIN removed, district raised to state when rare |
| A4 profile aggregation | join records through pseudonyms, attack the pooled clues | one plan per patient: the same band, shift and location in every record |
| A5 targeted attack | match a known visit date, condition or stay length; recover a global date shift | per-patient keyed shifts, rare values generalized, condition-aware age bands |
| A6 pseudonym inversion | test pseudonyms against hashes and encodings of real IDs | HMAC with a secret key, letters only |
| A7 cross-release linking | run again with another secret, look for stable pseudonyms or dates | everything keyed from the secret; a new secret changes all of it |

```mermaid
%% name: attacker-model
flowchart LR
    REL[("Release<br/>sanitized/, records.jsonl")] --> ATK{"Attacker"}
    REG[("Registry and<br/>leaked contacts")] --> ATK
    KF[("Known facts<br/>visit date, hospital,<br/>condition")] --> ATK
    ATK --> A1["A1 direct exposure"]
    ATK --> A23["A2/A3 record linkage"]
    ATK --> A4["A4 profile aggregation"]
    ATK --> A5["A5 targeted attack"]
    ATK --> A6["A6 pseudonym inversion"]
    ATK --> A7["A7 cross-release linking"]
```

## Keys

The operator supplies one secret in `DEPULSE_SECRET`. `depulse/guard.py` reads it once and
removes it from the environment (it also accepts `RAKSHA_SECRET`, the practice kit's name, and
removes both). `depulse/crypto.py` derives separate keys with HKDF-SHA256, each with its own
label, so no two uses share a key. Keys exist only in memory and are never written.

```mermaid
%% name: key-schedule
flowchart LR
    S["DEPULSE_SECRET<br/>read once, removed from env"] --> H["HKDF-SHA256<br/>salt depulse-hkdf-salt-v1"]
    V["DEPULSE_VAULT_KEY<br/>optional"] -.->|"if set, used instead"| HV["HKDF-SHA256"]
    S --> HV
    H -->|"pseudonym-v1"| KP["K_psn"]
    H -->|"date-shift-v1"| KS["K_shift"]
    H -->|"filename-code-v1"| KN["K_name"]
    HV -->|"quarantine-vault-v1"| KV["K_vault"]
    KP --> P["Pseudonyms<br/>PSN- + 8 letters of<br/>HMAC(K_psn, cluster key)"]
    KS --> D["Date shift per patient<br/>plus or minus 30 to 365 days"]
    KN --> N["Opaque codes<br/>file names, REC- tokens"]
    KV --> Q["Wraps each quarantined<br/>file's own AES key"]
```

Consequences:

* **Same secret, same input, same output.** Running the same records again with the same
  secret gives the same pseudonyms and bytes (CI determinism step, `tests/test_web.py`).
* **Across different batches** a patient keeps the pseudonym only while their canonical key is
  the same: the smallest of their identifiers in that batch. A batch that adds an identifier
  sorting first (for example an Aadhaar number next to the UHID) gives a new pseudonym. See
  [WORKFLOWS.md](WORKFLOWS.md), section D.
* **New secret, new everything.** Pseudonyms, date shifts and file-name codes all change, so two
  releases made with different secrets cannot be linked.
* **Lost secret.** It cannot be recovered; later batches will not join earlier ones.

## Quarantine vault

Files that are refused are not thrown away silently. With `quarantine.vault: encrypted`
(`config/policy.yaml`), `Vault.put` in `depulse/crypto.py`:

1. makes a fresh random 256-bit key for the file and encrypts it with AES-256-GCM, using the
   input SHA-256 as associated data;
2. wraps that key with `K_vault` (AES-256-GCM);
3. names the blob with an HMAC, never the original file name;
4. lists blob, input SHA-256, reason and wrapped key in `quarantine/manifest.json`.

If the `cryptography` package is missing, nothing is stored (fail closed). The quarantine is
not part of the release and the console's download leaves it out.

## Other protections

| Protection | Where |
|---|---|
| Network blocked: `socket.connect`, `connect_ex`, `create_connection`, `getaddrinfo` raise | `depulse/guard.py` |
| Uncaught errors print only the exception class name, never its message | `depulse/guard.py` |
| No plaintext temp files: everything stays in memory until the final write | `depulse/cli.py` |
| Input is read only; an output folder inside the input is refused | `depulse/cli.py` |
| stdout is one line of counts; `report.json` names files only by SHA-256 | `depulse/cli.py` |
| File names that held personal data are renamed | `depulse/rewrite.py` |
| Console: `127.0.0.1` only, strict Content Security Policy, upload path checks, secret only in the child process environment | `depulse_web/` |

## Measured results

From README.md and re-checked in this repository (`tools/ci_gate.py` and the console's
practice runs):

| Measure | Practice data (200 files) |
|---|---|
| Personal data still visible | 0 of 3,230 pieces |
| Planted canaries found | 0 of 4 |
| Medical values kept exactly | 97.7% |
| Linking precision / recall | 1.00 / 1.00, 0 wrong merges |
| Overall attack risk (`tools/redteam.py`) | about 0.052 (5.2%); console runs with other secrets showed 5.2% to 5.4% |

The privacy and utility trade-off of each policy choice is in README.md, section "Privacy and
utility trade-off".

## Limitations

From README.md, "Known limitations":

* PDF, images and XML are quarantined, not cleaned (no OCR).
* The attack numbers come from our own re-implementation of the published attacks on the
  practice registry. A real attacker and a real registry will differ.
* Rare values are judged within one release: on a very small release common diagnoses can
  look rare and get generalized.
* Condition-aware age bands can be wide when few patients share a diagnosis. Length of stay is
  kept exact for research, so a known stay of a rare length can still single out an admission.
* All chaos test sets come from our own generator; data made by someone else will likely find
  more gaps.
* Names written entirely in lowercase with no context cue can be missed unless the person also
  appears in structured data.
* A text file that starts with `<` is quarantined as markup even when it is a plain note.
* `Ward 7` in an address is ambiguous; hospital wards with a department are kept, a bare
  `Ward N` next to address parts is removed.
* JSON Lines: a `.jsonl` file whose content starts with `{` is parsed as one JSON document, so a
  file with several lines is quarantined as `malformed_json` (verified against
  `depulse/ingest.py`; README.md says such files are treated as plain text, which is not what
  the code does).

From the browser test of the console (`docs/e2e/E2E_TEST_REPORT.md`, section 4), seen on the
demo set; none of them exposes personal data:

* **E1.** A three-part name can become the pseudonym twice in a row.
* **E2.** In Devanagari, a middle name part such as `कुमारी` can be kept between two pseudonyms.
* **E3.** In Devanagari, a husband's name can receive the patient's pseudonym instead of
  `[RELATIVE]`.
