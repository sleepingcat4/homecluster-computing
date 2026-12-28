# Owner API

Set the private owner key in your local environment. Never put it in a browser,
a query string, the repository or a contributor's device.

```bash
export HOMECLUSTER_URL=https://compute.sleeping-ai.com
export HOMECLUSTER_API_KEY="$(cat /path/to/your/private/admin-api-key)"
```

Submit a small public-data job:

```bash
curl --fail-with-body "$HOMECLUSTER_URL/api/v1/admin/jobs" \
  -H "Authorization: Bearer $HOMECLUSTER_API_KEY" \
  -H 'Content-Type: application/json' \
  --data '{"operation":"text.normalize.v1","records":["  Example   record  "],"replicas":2,"data_classification":"public"}'
```

Retrieve the returned ID:

```bash
curl --fail-with-body "$HOMECLUSTER_URL/api/v1/admin/jobs/JOB_ID" \
  -H "Authorization: Bearer $HOMECLUSTER_API_KEY"
```

Or use Python:

```python
from client import Client
cluster = Client()
job = cluster.submit("text.sha256.v1", ["first record", "second record"])
result = cluster.wait(job["id"], timeout=3600)
print(result["state"], result["result"])
```

Operations: `text.normalize.v1`, `text.sha256.v1`, `json.validate.v1`.
Split large datasets into jobs of up to 128 strings, 8,192 Unicode characters per
string and 256 KiB combined UTF-8 input. Requests and results have additional
size limits; unusually large normalisation expansions should be split further.
At most 1,000 queued jobs are accepted. There is a 2 GiB coordinator storage
reserve. This service is a queue, not a promise of always-available volunteers.

`replicas: 2` is the default. Distinct device sessions must submit identical
canonical results, with up to eight randomly chosen records independently checked
in every submission. This does not prevent coordinated dishonest clients.
`replicas: 1` allows a single donor and only spot-checks results. Completed results
include their verification mode; disputed jobs do not expose an accepted result.

`data_classification` must be `public` or `authorised_for_volunteers`. Contributors
can inspect assigned inputs. Do not send confidential records, access credentials,
or personal data without a suitable basis and explicit authorisation to share it.

Jobs/results and inactive consent/session records expire after 30 days. Export
outputs you need before expiry. `DELETE /api/v1/admin/jobs/JOB_ID` removes a job
and its stored attempts sooner. HF publication is a separate owner action; no HF
credential is sent to contributors.

## Desktop contribution

The optional foreground agent is also limited to the approved operations:

```bash
python worker_agent.py --minutes 15 --duty 25
```

It prints the notice and requires `AGREE`, then stops after the chosen session or
Ctrl-C. It does not install a daemon, accept shell commands or wake devices.

## JSONL files

Process a local, owner-supplied JSONL file in bounded batches:

```bash
python client.py process-jsonl \
  --file input.jsonl --output validation.jsonl \
  --operation json.validate.v1 --window 4
```

Modes are `json.validate.v1`, `text.normalize.v1` and `text.sha256.v1`, applied to
each raw line without its line terminator. Blank lines are retained and can be
reported as invalid JSON. Each line is limited to 8,192 Unicode characters.
Outputs preserve input order, one result per input line. A private
`OUTPUT.progress.json` checkpoint tracks pending jobs, input byte position and
committed output bytes. `OUTPUT.jobs.jsonl` records completed batch IDs and line ranges for audit and later cleanup. Rerunning the same command resumes it; changed source
files/settings and overwriting the original source are refused. Do not remove
pending server jobs before completing or intentionally abandoning a checkpoint.

## Bounded coordinator file transfers

Only owner-provided files are staged. There is no arbitrary external URL fetch,
proxy, donor filesystem access or donor credential forwarding. File chunks travel
between the opted-in device and this coordinator, using a current expiring lease.
A result is accepted only after its uploaded bytes match the source SHA-256.

```bash
python client.py upload-file --file sample.jsonl
# To resume an interrupted upload, repeat with --id FILE_ID.
python client.py transfer --id FILE_ID --offset 0 --length 65536
python client.py wait --id JOB_ID
python client.py artifact --id JOB_ID --output returned-chunk.bin
```

Files are capped at 64 MiB, chunks at 256 KiB and coordinator input staging at
1 GiB. Contributors separately opt in to file transfer and choose a 5/20/50 MiB
session payload budget. Counters exclude protocol/HTTP/TLS overhead. The default
two-replica transfer needs two opted-in sessions. `--replicas 1` is available for
an owner's test. Deleting a job also deletes its returned artifacts. Delete staged
input files explicitly through `DELETE /api/v1/admin/files/FILE_ID` after dependent
transfers finish. `GET /api/v1/admin/files` lists your staged inputs.

## Native contributor telemetry

```bash
python worker_agent.py --minutes 15 --duty 25 --data-mb 5 \
  --share-metrics --allow-transfers --link-telegram
```

All three additional flags are optional. The notice is printed and `AGREE` is
required. Confirm the one-use link in Telegram for `/jobs` and `/usage`. CPU and
RSS are for the agent process, not the whole device. Browser metrics limitations
are described in [RESOURCE-METRICS.md](RESOURCE-METRICS.md).
