# de-Pulse documentation

de-Pulse cleans hospital records so they can be shared without exposing patients: names,
phones, IDs and addresses come out, medical values stay, and each patient keeps one
secret-keyed pseudonym across files. It runs offline on a basic CPU.

## All documents

| Document | What it covers |
|---|---|
| [../README.md](../README.md) | Overview, measured results, setup, detailed description of each part |
| [ARCHITECTURE.md](ARCHITECTURE.md) | System context, components, module responsibilities, why two passes |
| [PIPELINE.md](PIPELINE.md) | Every pipeline stage in order, quarantine reasons, detection, linking, privacy plan, leak gate |
| [PRIVACY_MODEL.md](PRIVACY_MODEL.md) | Threats, the attacker, key schedule, vault, protections, measured results, limitations |
| [WORKFLOWS.md](WORKFLOWS.md) | Operator, console internals, run states, batches, sharing, command line, developer loop, CI, demo script |
| [DATA_AND_OUTPUTS.md](DATA_AND_OUTPUTS.md) | Supported input, practice and demo data, output files field by field, a real example |
| [DEVELOPMENT.md](DEVELOPMENT.md) | Setup, requirements, tests, tools, conventions, changing detection safely |
| [WEB_CONSOLE.md](WEB_CONSOLE.md) | Using the web console, screen by screen |
| [../tools/video/README.md](../tools/video/README.md) | How the narrated demo video is built (voice, recording, captions) |
| [JUDGES_DEMO.md](JUDGES_DEMO.md) | Five-minute walkthrough for judges, with the invented judges data set and a self-check |
| [SECURITY_REVIEW.md](SECURITY_REVIEW.md) | Console security review: fixes made (access link, host and cross-site checks, deleting originals) and open recommendations |
| [e2e/E2E_TEST_REPORT.md](e2e/E2E_TEST_REPORT.md) | Browser end-to-end test report with screenshots |
| [brief/brief.html](brief/brief.html) | Short project brief |
| [archive/engine-design-plan.md](archive/engine-design-plan.md) | The original engine design plan (historical) |
| [diagrams/](diagrams/) | Source of every Mermaid diagram in these documents |

## Start here

**Hospital operator** (you want to clean records):

1. [WEB_CONSOLE.md](WEB_CONSOLE.md): start the console, run a batch, download the release.
2. [WORKFLOWS.md](WORKFLOWS.md), sections A, D and E: batches, keys and sharing.
3. [PRIVACY_MODEL.md](PRIVACY_MODEL.md), section "Limitations": what to check before sharing.

**Judge or reader** (you want to understand and trust it):

1. [../README.md](../README.md): what it does and the measured results.
2. [ARCHITECTURE.md](ARCHITECTURE.md), then [PRIVACY_MODEL.md](PRIVACY_MODEL.md).
3. [WORKFLOWS.md](WORKFLOWS.md), section I: the five-minute demo.
4. [e2e/E2E_TEST_REPORT.md](e2e/E2E_TEST_REPORT.md): how it was tested.

**Developer** (you want to change it):

1. [DEVELOPMENT.md](DEVELOPMENT.md): setup, tests, tools, conventions.
2. [PIPELINE.md](PIPELINE.md): where each decision is made.
3. [DATA_AND_OUTPUTS.md](DATA_AND_OUTPUTS.md): the output contract you must keep.
4. [WORKFLOWS.md](WORKFLOWS.md), sections G and H: developer loop and CI.

## Diagrams

Every diagram is written in Mermaid inside the documents and also kept as a separate file in
[diagrams/](diagrams/) (same text). GitHub renders them directly. Each was rendered with
`@mermaid-js/mermaid-cli` to check it.
