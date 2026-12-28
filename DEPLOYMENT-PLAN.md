# Compute deployment plan

Target: `compute.sleeping-ai.com`, resolving to the website host `178.104.72.25`.

- Dedicated unprivileged `homecluster` account; no sudoers rule or SSH key changes.
- Root-only bot/API environment files under `/etc/homecluster`.
- Private consent/job database under `/var/lib/homecluster`, never GitHub or HF.
- One systemd application service capped at 640 MB RAM and 30% of one CPU.
- A separate nginx virtual host and HTTPS certificate for the requested subdomain.
  Existing website configurations and application processes remain untouched.
- A one-minute unprivileged main-branch updater with tests, atomic releases and
  rollback. Its service-user supervisor reloads only HomeCluster child processes.
- Contributor CPU runs only in an explicitly started session. The host coordinates
  small allowlisted jobs and validates samples; it runs no donated-device jobs.
- Verify consent, private owner API, live counts, graceful leave, withdrawal,
  mobile layout and GitHub-driven application updates before reporting deployment.

The original plan was blocked by automatic review under the earlier lab-host
restriction. This revision removes the privileged restart rule and targets the
newly requested, already configured Compute subdomain. Installation remains
subject to automatic approval review; the earlier blocked command was not run.
