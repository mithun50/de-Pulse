# Security review

Date: 5 Dec 2026. Scope: the web console (`depulse_web/`) and how it runs the pipeline
(`depulse/`). The pipeline's own privacy design is in [PRIVACY_MODEL.md](PRIVACY_MODEL.md).

The console runs on a hospital computer and shows **original patient files**, so the main
question is: who else could reach it, and what is left on disk.

## Threats considered

```mermaid
flowchart LR
    W["A website the operator visits"] -->|"hidden form, script"| C["Console on 127.0.0.1:8765"]
    R["DNS rebinding site<br/>(evil name pointing at 127.0.0.1)"] -->|"reads the API"| C
    U["Another user account<br/>on the same computer"] -->|"opens 127.0.0.1"| C
    D["Someone with the disk<br/>(stolen laptop, shared PC)"] -->|"reads files"| F["runs/ui/ on disk"]
    C --> F
```

## Fixed in this review

| # | Problem | Risk | Fix | Test |
|---|---|---|---|---|
| F1 | Anyone who could reach `127.0.0.1:8765` could use the console: other websites (via the browser) and other user accounts on the machine | High: original patient files readable | One-time **access link** printed at start (`/?token=...`, random, new each start). It sets an `HttpOnly`, `SameSite=Strict` cookie; every `/api` call needs it. The token is removed from the address bar after use | `test_access_token_flow` |
| F2 | **DNS rebinding**: a site whose name points at 127.0.0.1 could read the API from the operator's browser | High | Host allowlist: only `127.0.0.1` and `localhost` are accepted | `test_dns_rebinding_host_refused` |
| F3 | **Cross-site writes (CSRF)**: a hidden form on another site could start runs or upload files | Medium | `POST` and `DELETE` refused when `Origin` is not local or `Sec-Fetch-Site` is `cross-site` | `test_cross_site_writes_refused` |
| F4 | Missing browser hardening headers | Low | Added `X-Frame-Options`, `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy`, `Permissions-Policy` next to the existing strict CSP, `nosniff`, `no-referrer`, `no-store` | `test_security_headers` |
| F5 | Uploads were read fully into memory before the 500 MB check | Low (memory exhaustion) | The total is checked while reading, in 1 MB chunks | covered by upload tests |
| F6 | Uploaded **originals stayed on disk** until the whole run was deleted | Medium | **Delete originals** button: removes the uploaded copy, keeps the clean results viewable | `test_delete_originals_keeps_results` |
| F7 | After deleting originals, **original file names** (often holding patient names, e.g. `Discharge_Summary_<name>.txt`) and the ZIP name stayed in the run's index and label | Medium | File names are replaced by the cleaned names (the pipeline already removes personal details from names) or `held-back/file-N.ext`; the label becomes neutral | `test_delete_originals_drops_original_file_names` |
| F8 | Server banner and access log | Low | `server` header and access log turned off; nothing about requests is logged | manual |

Already in place before this review: listening on `127.0.0.1` only; a strict Content Security
Policy (scripts, styles and requests from the console itself only); all file content shown as
text, never HTML; upload path checks (`..`, absolute paths, drive letters, control characters,
links inside ZIPs); the pipeline as a separate process with its network blocked; the secret
key passed only to that process and never written; held-back files encrypted (AES-256-GCM).

## Recommendations (not done yet)

| # | Issue | Why it matters | Recommendation | Effort |
|---|---|---|---|---|
| R1 | The web framework (Starlette) keeps upload parts larger than 1 MB in a temporary file in the system temp folder while the request is processed (`SpooledTemporaryFile(max_size=1 MB)`), in plain form | Patient data briefly on disk outside `runs/` | Turn on full-disk encryption (BitLocker) on the console machine; or stream uploads straight into the run folder | Low (BitLocker) / medium (code) |
| R2 | Originals stay in `runs/ui/<id>/input/` until someone presses *Delete originals* | Plain patient data at rest | Disk encryption; optionally delete originals automatically after the run, or after N days | Low |
| R3 | The secret key reaches the pipeline through an environment variable; the pipeline removes it at start, but for a moment other processes of the same user could read it | Key exposure on a shared account | Pass the key through a pipe (stdin) instead of the environment | Medium (pipeline change) |
| R4 | The encrypted quarantine uses a key derived from the same secret unless `DEPULSE_VAULT_KEY` is set | Whoever has the secret can open held-back files | In production set a separate `DEPULSE_VAULT_KEY`, kept by a different person | Low |
| R5 | The access link is valid until the console stops | A link left in a terminal could be reused | Expire the session after inactivity; restart the console after use | Low |
| R6 | No audit trail of who ran what | Hospitals may need to show who released which data | Append-only log of runs (time, counts, file hashes, never content) | Medium |
| R7 | Dependencies use version ranges | Supply-chain risk | Pin exact versions with hashes (`pip-compile --generate-hashes`), run `pip-audit` in CI | Low |
| R8 | Patient codes are stable across batches only when the patient's IDs are the same (see [WORKFLOWS.md](WORKFLOWS.md), section D) | A research team joining batches may miss some links | Key the code on a stable hospital identifier chosen by policy | Medium (pipeline) |
| R9 | Engine findings E1 to E3 (repeated code for three-part names, Hindi middle name kept, Hindi relative given the patient's code) | Readability; E2 keeps a common name part | Fix in `depulse/detect/names.py` and re-run the gate on all chaos seeds | Medium |

## How to use the console safely

1. Run it on the computer that already holds the records, with disk encryption on.
2. Start it with `python -m depulse_web --open` and use only the link it prints.
3. Generate the secret key with **Make one** and store it in the hospital's password manager.
4. After checking a run, press **Delete originals**, then share only the downloaded ZIP.
5. Stop the console (`Ctrl+C`) when finished; the link stops working.
