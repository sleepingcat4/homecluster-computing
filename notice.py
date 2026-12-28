VERSION='2026-12-28.v2'
LEGACY_VERSION='2026-12-28.v1'
NOTICE='''VOLUNTARY COMPUTE CONTRIBUTION NOTICE

Operator: Sleeping AI · Compute (HomeCluster).

Participation is optional. Start a session only on a device you own or are authorised to contribute. You authorise a limited share of its processor, memory, electricity, battery and connection for the work below. Contributions are unpaid.

Approved work: text normalisation, record hashing, JSON/JSONL validation and small chunks of owner-provided dataset files. Jobs contain data, never programs or shell commands. Large JSONL files are split into bounded jobs; devices are not given unrestricted server access.

Optional file transfers are OFF by default. If enabled, your device downloads assigned chunks from this coordinator and uploads them back to the same coordinator for integrity-checked staging. No arbitrary third-party destinations, website accounts or local files are accessed. Choose a session payload budget; payload counters exclude HTTP/TLS overhead and are not an exact network-traffic meter.

Optional resource reports are OFF by default. With permission, the native agent reports its own process CPU and resident RAM. Browsers can report task wall time and, where available, a JavaScript-heap estimate. These are not measurements of whole-device CPU/RAM; iPhone browsers may provide no memory metric. Reports are self-reported, not hardware-attested. Private Telegram /jobs, /devices and /usage show only your linked sessions and assigned job descriptions, counts and resource reports; no raw dataset records are sent to Telegram.

Browser work runs only in an explicitly started, visible-page session. Phones may suspend it; closed browsers cannot be activated remotely. Choose duration and approximate duty. Browser limits are best-effort, not operating-system quotas. Work can increase energy use, heat and data charges. No contacts, microphone, camera, location or other applications are accessed.

Leave safely finishes the current small task and stops new assignments. Pause or close the page to stop immediately; unfinished work is requeued. Abrupt disconnects recover through lease expiry. Already accepted results remain available to the operator and may be used or published. /withdraw revokes Telegram-linked sessions; anonymous sessions use their page controls. Linking an existing session to Telegram requires a one-use code and confirmation in the bot.

We store a random worker identifier, consent version/time, chosen limits, byte counters, job submissions and optional resource reports. Linked sessions also store the Telegram chat ID. We do not request phone numbers, usernames or personal messages. Connection details may appear in ordinary security logs. Session/job records are kept for up to 30 days; owner-staged files are subject to a bounded quota and explicit deletion. Exported dataset results may be retained separately and exclude donor identities.

The operator must provide only public or otherwise authorised-for-volunteers data. Contributors can inspect their assigned data. There is no promise of compensation, continuous availability or error-free output. Further operation types require renewed consent. Accept this notice before starting; additional transfers and telemetry require their own opt-ins.'''
