# HomeCluster deployment awaiting approval

Target: website host 178.104.72.25, HTTPS `https://www.sleeping-ai.com/cluster/`.

The automatic approval review rejected the original deployment because an earlier
instruction excluded new production work on the lab host. Nothing from that
installation was executed. This revised plan removes the passwordless sudo rule.

Concrete changes:

1. Create dedicated system user `homecluster`, with no login shell.
2. Store private bot/API environment files in root-only `/etc/homecluster`.
3. Keep private consent/job state under `/var/lib/homecluster`; never publish it
   to GitHub or HF. Release cleanup never removes this database.
4. Install one unprivileged systemd service for API, bot and launcher, capped at
   640 MB RAM and 30% of one CPU. Dataset jobs run on opted-in contributor devices;
   the web host only coordinates and performs small validation checks.
5. Add an nginx `/cluster/` reverse-proxy location on the existing Sleeping AI
   HTTPS site. Validate nginx before reload. Preserve its existing configuration
   in a root-only backup. No DNS or certificate changes.
6. Install an unprivileged one-minute deployment timer. It fetches the public main
   branch, builds a separate release, runs tests, and switches the release symlink.
   The service-user supervisor reloads only its own children. No sudoers change.
7. Verify HTTPS, bot identity, consent/enrolment, a two-session synthetic test job,
   withdrawal and a real GitHub-triggered revision update.

Existing website services, datasets, scraper state, SSH keys and Telegram bots
are outside this installation. The existing nginx process receives a configuration
reload; existing website application processes are not restarted.

Until approval, only code publication, documentation, CI and isolated local tests
are performed. Server deployment and a live bot are still pending.
