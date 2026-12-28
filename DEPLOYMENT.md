# Deployment

The coordinator and bot use a dedicated unprivileged `homecluster` account.
Runtime state stays in `/var/lib/homecluster`, separate from release directories.
Root-owned systemd units apply memory/CPU caps; nginx exposes the separate HTTPS host `compute.sleeping-ai.com`
and the Python API listens only on loopback. Existing website services are not
part of the deployment or restart list.

Private environment files:

- `/etc/homecluster/api.env`: `ADMIN_API_KEY`, `STATE_DB`.
- `/etc/homecluster/bot.env`: `BOT_TOKEN`, `STATE_DB`, `PUBLIC_URL`.

Keep these root-owned and mode 0600. The system service manager reads them before
dropping privileges. Never add them to git. Generate the owner key with
`python3 -c 'import secrets; print(secrets.token_urlsafe(32))'` in a private terminal.

`homecluster-deploy.timer` polls only the public main branch every minute. It
builds a separate release, installs dependencies, runs tests and JavaScript syntax
checks, then atomically switches the current symlink and restarts only HomeCluster.
Failed health checks restore the previous release. State/databases are never
removed by release cleanup. A root-owned supervisor runs as the service user, watches the release symlink and reloads its own API/bot child processes. The updater has no sudo permission.

The main branch is a production trust boundary: anyone able to push to it can
change production behaviour. Restrict write access and protect that branch.
Pull requests do not deploy. CI uses pinned action revisions with read-only
repository permissions; deployment runs its own checks independently of CI.

Contributors load the current approved frontend when opening/reloading the page.
An already-open browser is not silently replaced or restarted. Increment the
consent notice version whenever adding operations or changing contribution scope;
old sessions then require renewed consent.

```bash
systemctl status homecluster homecluster-deploy.timer
journalctl -u homecluster --since '10 minutes ago'
```

Service units and the root-owned launcher are infrastructure and require a separate administrator installation when changed. Main-branch updates automatically activate application code and static assets, without a sudoers rule or website-service restarts.
