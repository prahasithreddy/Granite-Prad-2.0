# Deploying Granite to `granite.rhinoforge.com`

A beginner-friendly, step-by-step guide. No prior deployment experience needed.

**What you'll do:** rent a small Hetzner server, point `granite.rhinoforge.com`
at it from GoDaddy, copy the app over, and run one script. Your existing
`rhinoforge.com` website is **not touched** — we only add one new DNS record
for the `granite` subdomain.

**Time:** about 45 minutes. **Cost:** ~€3.79/month (Hetzner CX22).

```
 Browser ──https://granite.rhinoforge.com──▶ Hetzner server
                                              ├─ Caddy   (HTTPS, ports 80/443)
                                              ├─ granite (API + web app)
                                              ├─ worker  (background searches)
                                              └─ backup  (nightly DB snapshot)
```

Words you'll see:
- **Server / VPS** – a computer in a data center that's always on.
- **SSH** – how you type commands on that server from your Mac.
- **DNS A record** – tells the internet "this name → this server's IP address".
- **Docker** – packages the app so one command runs everything.

> Commands marked **[Mac]** run in your Mac's Terminal (open Spotlight → "Terminal").
> Commands marked **[Server]** run after you've logged into the server over SSH.

---

## Checklist before you start

- [ ] A Hetzner account (https://www.hetzner.com/cloud) with a payment method
- [ ] Access to your GoDaddy account (where `rhinoforge.com` lives)
- [ ] This project folder on your Mac: `/Users/prahireddy/Downloads/Granite-Prad`
- [ ] An email you actually read (for certificate notices)
- [ ] A strong admin password (12+ characters) — decide it now

---

## Step 1 — Create an SSH key on your Mac

An SSH key is a safer login than a password. **[Mac]**

```sh
ls ~/.ssh/id_ed25519.pub
```

If it prints a path, you already have one — skip to the `cat` command. If it says
"No such file", create one (press Enter at every prompt):

```sh
ssh-keygen -t ed25519 -C "granite-hetzner"
"ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFjuBKiEWEwVsfsQ7mE5h4iIPpYurH3kKfvVUvk0gIFr"
```

Show the public key and copy the whole line (starts with `ssh-ed25519`):

```sh
cat ~/.ssh/id_ed25519.pub
```

---

## Step 2 — Create the Hetzner server

1. Log in to the Hetzner Cloud Console → **New Project** (name it `granite`) → **Add Server**.
2. **Location:** pick the one closest to your users (e.g. Ashburn for the US, Nuremberg/Falkenstein for EU).
3. **Image:** **Ubuntu 24.04**.
4. **Type:** Shared vCPU → **x86 (Intel/AMD)** → **CX22** (2 vCPU, 4 GB RAM).
   Don't go smaller: building the app image needs the memory.
5. **Networking:** keep **Public IPv4** enabled (required — GoDaddy record in Step 3 uses it).
6. **SSH keys:** click **Add SSH key**, paste the line from Step 1, name it, save, and tick it.
7. **Name:** `granite` → **Create & Buy now**.
8. After ~30 seconds the server shows an **IPv4 address** (like `203.0.113.10`). Copy it. This guide calls it `YOUR_SERVER_IP-159.69.200.16`.

---

## Step 3 — Point `granite.rhinoforge.com` to the server (GoDaddy)

1. Log in to GoDaddy → **My Products** → next to `rhinoforge.com` click **DNS** (or **Manage DNS**).
2. Click **Add New Record** and enter:

| Field | Value |
| ----- | ----- |
| Type  | **A** |
| Name  | **granite** (just this word — not the full domain) |
| Value | `YOUR_SERVER_IP` |
| TTL   | 600 seconds (or the lowest allowed) |

3. **Save.** Don't change any existing records (your main site keeps working).

> If GoDaddy says a record for `granite` already exists, edit it instead of adding another.
> If you use GoDaddy's "forwarding" for the domain, it doesn't affect subdomain A records.

Check it worked (can take 1–30 minutes). **[Mac]**

```sh
dig +short granite.rhinoforge.com
```

It must print `YOUR_SERVER_IP`. If blank, wait a few minutes and retry. You can also
check at https://dnschecker.org. **Don't continue until this matches** — the HTTPS
certificate can't be issued otherwise.

---

## Step 4 — Log in to the server

**[Mac]**

```sh
ssh root@YOUR_SERVER_IP
```

Type `yes` when asked about the fingerprint. You're in when the prompt ends with `#`.

Update the system and set up the firewall. **[Server]**

```sh
apt-get update && apt-get -y upgrade
apt-get -y install rsync ufw

ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 443/udp
ufw --force enable
```

> **Do not open port 8000.** The backend is only reachable through Caddy.

Leave this window open. Open a **second Terminal window** for the next step.

---

## Step 5 — Copy the app to the server

In the **second Terminal window**. **[Mac]**

```sh
rsync -avz --progress \
  --exclude '.git' --exclude '.env' --exclude 'backend/.venv' \
  --exclude 'frontend/node_modules' --exclude 'frontend/dist' \
  --exclude 'backend/data' --exclude '.run' --exclude 'scratch' \
  /Users/prahireddy/Downloads/Granite-Prad/ \
  root@YOUR_SERVER_IP:/opt/granite/
```

Note the trailing `/` after `Granite-Prad` — keep it. (If rsync complains about a
missing directory, run `ssh root@YOUR_SERVER_IP "mkdir -p /opt/granite"` first.)

---

## Step 6 — Configure the settings file

Back in the **first window** (the server). **[Server]**

```sh
cd /opt/granite
cp .env.production.example .env
chmod 600 .env
nano .env
```

Edit these lines (use arrow keys; everything else can stay):

```dotenv
DOMAIN=granite.rhinoforge.com
ACME_EMAIL=you@rhinoforge.com            # an email you read
GRANITE_ADMIN_EMAIL=you@rhinoforge.com   # your login
GRANITE_ADMIN_PASSWORD=your-strong-password-12-plus-chars
```

Save: **Ctrl+O**, Enter. Exit: **Ctrl+X**.

- The admin password is used **once** to create your first account. After you log in
  successfully you can blank that line.
- AI keys (`GROQ_API_KEY`, etc.) are **optional**; leave blank to run with no AI.

---

## Step 7 — Deploy

**[Server]**

```sh
cd /opt/granite
chmod +x deploy.sh
./deploy.sh
```

The script installs Docker, builds the app (**first build takes 3–8 minutes**), starts
everything, then waits for the health check and the HTTPS certificate. It finishes with
a "Granite is deployed" message.

---

## Step 8 — Verify

**[Server]**

```sh
cd /opt/granite
docker compose ps
curl -fsS https://granite.rhinoforge.com/api/health
```

Expected: `granite`, `worker`, `backup`, `caddy` show **Up**; `migrate` shows
**Exited (0)** (that's normal — it's a one-time job). Health returns `{"status":"ok",...}`.

Now open **https://granite.rhinoforge.com** in your browser and sign in with the admin
email and password from Step 6.

- [ ] Padlock shows in the browser
- [ ] Login works and the app loads
- [ ] **Settings → System** shows a worker heartbeat
- [ ] A test product search runs to completion

**First-login housekeeping:** edit `.env`, clear `GRANITE_ADMIN_PASSWORD=`, then
`docker compose up -d`.

### Add teammates

```sh
cd /opt/granite
docker compose exec granite granite create-user --email teammate@example.com --role analyst
```

Roles: `admin`, `analyst`, `sales`, `viewer`. The password is typed at a prompt.
Disable someone: `docker compose exec granite granite disable-user --email teammate@example.com`.

---

## Updating the app later

After changing code on your Mac. **[Mac]**

```sh
rsync -avz \
  --exclude '.git' --exclude '.env' --exclude 'backend/.venv' \
  --exclude 'frontend/node_modules' --exclude 'frontend/dist' \
  --exclude 'backend/data' --exclude '.run' --exclude 'scratch' \
  /Users/prahireddy/Downloads/Granite-Prad/ \
  root@159.69.200.16:/opt/granite/
```

Then **[Server]**:

```sh
cd /opt/granite
docker compose build && docker compose up -d
```

Database migrations run automatically; your data is kept in a Docker volume and
survives updates.

> **Never run `docker compose down -v`.** The `-v` deletes the database *and* backups.
> Use plain `docker compose down` to stop.

---

## Backups

A snapshot is saved every night inside the server. **[Server]**

```sh
cd /opt/granite
docker compose exec backup ls -la /app/backups                       # list snapshots
docker compose exec backup cat /app/backups/granite-YYYY-MM-DD.sqlite3 > /root/granite-backup.sqlite3
```

Copy one to your Mac occasionally. **[Mac]**

```sh
scp root@YOUR_SERVER_IP:/root/granite-backup.sqlite3 ~/Downloads/
```

> Snapshots live on the same disk as the database, so they don't protect against
> losing the server. Also enable **Backups** in the Hetzner console (server → Backups,
> +20% of the server price) for an easy whole-server safety net.

### Restore a snapshot

```sh
cd /opt/granite
docker compose stop granite worker backup

docker compose run --rm --entrypoint sh backup -c \
  'cp /app/backend/data/granite.sqlite3 /app/backend/data/granite.sqlite3.pre-restore'

docker compose run --rm --entrypoint sh backup -c \
  'cp /app/backups/granite-YYYY-MM-DD.sqlite3 /app/backend/data/granite.sqlite3 && \
   rm -f /app/backend/data/granite.sqlite3-wal /app/backend/data/granite.sqlite3-shm && \
   sqlite3 /app/backend/data/granite.sqlite3 "PRAGMA integrity_check;"'

docker compose up -d
```

The integrity check must print `ok` before you restart.

---

## Everyday commands (on the server, inside `/opt/granite`)

| Task | Command |
| ---- | ------- |
| Status | `docker compose ps` |
| App logs | `docker compose logs --tail=100 granite` |
| Worker logs | `docker compose logs --tail=100 worker` |
| Restart | `docker compose restart` |
| Stop / start | `docker compose stop` / `docker compose up -d` |

---

## Troubleshooting

| Symptom | Likely cause | Fix |
| ------- | ------------ | --- |
| `dig` prints nothing | GoDaddy record missing/typo or not propagated | Name must be `granite`, value the server IP; wait and retry |
| Browser certificate error | DNS not pointing at the server yet, or ports 80/443 blocked | Re-check `dig`; `ufw status`; Hetzner Firewall (if you created one) must allow 80/443; then `docker compose logs caddy` |
| `502 Bad Gateway` | `granite` container not running | `docker compose logs granite migrate` |
| Build killed / out of memory | Server too small | Use CX22 (4 GB) or add swap |
| `Database not initialized` | `migrate` failed | `docker compose logs migrate` |
| Login succeeds then bounces to login | Cookies are `Secure` but you're on HTTP | Use the `https://` URL |
| "Request origin is not allowed" / "Host not allowed" | `DOMAIN` in `.env` doesn't match the URL | Fix `DOMAIN`, then `docker compose up -d` |
| Searches stay "queued" | `worker` not running | `docker compose ps worker`; `docker compose logs worker` |
| Search says "HTTP 202 / access challenge" | Free search provider rate-limits the server IP | Reported as unavailable coverage, not "no buyers"; retry later |
| `ssh` says "Permission denied" | Key not added to the server | Re-check Step 2 item 6, or use Hetzner's console → Rescue/Reset root password |

After editing `.env`, always run `docker compose up -d` to apply it.

---

## Security notes

The defaults are already hardened: backend only on loopback, automatic HTTPS, secure
`HttpOnly` cookies, CSRF protection, host/origin checks, sign-in rate limiting, and
role-based access. Recommended extras:

- Run `apt-get update && apt-get -y upgrade` monthly.
- Keep `.env` private (`chmod 600`) and never commit it.
- Optional: restrict by IP in `Caddyfile` if your team has a fixed network:
  `@blocked not remote_ip 203.0.113.0/24` then `respond @blocked "Forbidden" 403`.

---

## Cost

| Item | Cost |
| ---- | ---- |
| Hetzner CX22 | ~€3.79/mo |
| Hetzner server backups (optional) | ~€0.76/mo |
| GoDaddy DNS record | $0 (you already own the domain) |
| AI keys | optional / $0 if left blank |

---

## Running locally instead (no server)

```sh
cd backend && python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/granite init && .venv/bin/granite create-user --email you@example.com
cd ../frontend && npm ci && npm run build
cd ../backend
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000   # terminal 1
.venv/bin/python -m app.worker                                  # terminal 2
```

`start.command` (macOS) / `start.bat` (Windows) do this automatically. A local machine
must stay on and awake, so it isn't a production substitute for the server above.
