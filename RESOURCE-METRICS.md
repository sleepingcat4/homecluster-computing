# Contributor visibility and measurements

Telegram commands work only in a private chat:

- `/devices`: your linked sessions, online/readiness state, job counters and payload budget.
- `/jobs`: the latest assignments to your own linked sessions, with operation, label, size and status. Dataset records are omitted.
- `/usage`: reported task wall time, duty target, upload/download payload counts and optional resource measurements.

A worker opened from the bot is linked at enrolment. An anonymous browser or
native agent can generate a one-use, five-minute link. It must still be active,
unrevoked and covered by the current notice when you confirm. If switching apps
ends a phone's page, start a new worker from `/start` instead. Telegram cannot
inspect another contributor's jobs or device reports.

Browser `performance.now()` measures elapsed time, not CPU utilization. A browser
worker cannot provide a reliable portable device CPU percentage. On supporting
Chromium browsers, optional `performance.memory` reports a JavaScript-heap estimate,
not the process RSS or whole-device RAM. iPhone browsers may have no memory value.
Unavailable values remain unavailable; the configured duty target is not presented
as measured utilization.

The native agent's optional `--share-metrics` uses psutil on its own process:
CPU is on the one-logical-core scale, and memory is resident set size (RSS).
These values are reports, not hardware-attested measurements. No device-wide
process list or personal files are collected. Nothing is used for payment/billing.

Sources: [MDN performance.memory](https://developer.mozilla.org/en-US/docs/Web/API/Performance/memory),
[MDN performance.now](https://developer.mozilla.org/en-US/docs/Web/API/Performance/now),
[psutil](https://psutil.readthedocs.io/).
