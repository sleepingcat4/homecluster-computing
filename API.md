# Owner API

Set the private owner key in your local environment. Never put it in a browser,
a query string, the repository or a contributor's device.

```bash
export HOMECLUSTER_URL=https://www.sleeping-ai.com/cluster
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
