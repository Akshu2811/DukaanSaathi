# DukaanSaathi: Project Report

[Download the project report (PDF, 10 pages)](DukaanSaathi_Project_Report.pdf)

A report on DukaanSaathi, the voice-first assistant for kirana shops, written for judges and new
contributors. It covers the problem and target users, the Speak → Transcribe → Interpret →
Validate → Preview → Confirm → Save → Retrieve workflow, features, architecture, technology
stack, database design, the Sarvam integration (105B, Saaras v4, Bulbul v4 Flash), the
financial-safety rules, multilingual demonstration evidence, test results, privacy and security
limitations, setup and the roadmap.

Every claim is labelled as implemented, automated-tested, manually demonstrated, not yet
validated or planned. Facts were checked against commit `55eb24a`; the source code, the root
[README](../../README.md) and [docs/](../) are authoritative where they differ. All demonstration
data in the report is synthetic.

**Sarvam data retention:** zero-data-retention (ZDR) configuration for the Sarvam workspace
is awaiting confirmation from the provider. No retention setting is claimed here.

**Voice validation:** live spot checks and a browser demonstration in English, Hindi and Telugu
passed with synthetic data. Noisy shops, accent coverage, the full synthetic evaluation and
native-speaker review are still pending (see [docs/voice-evaluation.md](../voice-evaluation.md)).

## Rebuilding the PDF

The source is [source/report.html](source/report.html). On Windows with Chrome or Edge installed:

```powershell
powershell -ExecutionPolicy Bypass -File docs\project-report\source\build_report.ps1
```

The report uses the Windows "Nirmala UI" font (Latin, Devanagari, Telugu and ₹), with Arial for
the → arrow; the browser embeds both as font subsets in the PDF.
