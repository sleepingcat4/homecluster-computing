# HomeCluster

**A little compute. Shared deliberately. · Sleeping AI**

An opt-in Telegram and browser cluster for small dataset-processing jobs.
Phones, tablets and laptops can contribute while the worker page stays visible.
Contributors choose their session and workload, and can leave at any time.
The Compute website shows connected and ready devices separately. Leave safely
finishes the current small task; immediate stop requeues unfinished work.

[Open a worker](https://compute.sleeping-ai.com/)

- A formal notice and explicit consent before enrolment and processing.
- Small, versioned operations: text normalisation, SHA-256 record fingerprints
  and JSON validation, plus separately opted-in bounded file transfers. Tasks contain data, never executable programs.
- One browser worker, short job timeouts, best-effort duty limits and pause on
  hidden pages. Mobile background availability is not guaranteed.
- Expiring assignments, withdrawal, duplicate delivery handling and result checks.
- A private owner API for submitting work from a Mac or another authorised client.

By default, two distinct worker sessions must agree, and the server independently
checks up to eight records in each submission. This is error detection, not a
proof of honest or independent computation: anonymous sessions can be duplicated.
Disagreements are held for review. Security-critical or exact scientific outputs
need independent validation. One-replica jobs are only spot-checked.

JSONL files are processed as resumable, ordered batches. Private Telegram `/jobs`, `/devices` and `/usage` show only a contributor’s own linked sessions. Optional native metrics report worker-process CPU/RSS; browser/iPhone metrics remain limited.

This release provides a bounded task and data-transfer queue; it does
not support arbitrary Python, native applications, model training or GPU jobs.
Closed browsers cannot be activated remotely. Use only data that volunteers are
allowed to receive. Donor identities are not included in exported results.

See [API usage](API.md), [contribution notice](CONSENT.md) and
[deployment](DEPLOYMENT.md).

Pushes to **main** are checked by GitHub Actions. The server polls main every
minute, runs its own tests and activates successful revisions automatically,
updating both the website/API and Telegram bot. Failed checks keep the old release.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
```

Inter is self-hosted under the [SIL Open Font License](static/fonts/OFL.txt).

Expanded work uses the v2 notice. Existing v1 sessions keep their original operations only; transfers and optional telemetry require current consent and explicit opt-in.
