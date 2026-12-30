# 🐄 Wisecow — Containerised & Deployed on Kubernetes with TLS

> AccuKnox DevOps Trainee assignment submission by **Vishwateja Gangishetty**
> (2026 BTech CSE graduate · Software Engineering Intern @ Eli Lilly · Hyderabad)
> [LinkedIn](https://www.linkedin.com/in/vishwateja2345) ·
> [GitHub](https://github.com/vishwateja2345) ·
> [Portfolio](https://vishwateja.online)

Wisecow is a "cow wisdom web server": every request returns a piece of
DevOps wisdom inside an ASCII-art cow speech bubble (fortune + cowsay style),
served over HTTP on **port 4499**. This repository contains an original,
dependency-free implementation plus everything needed to run it like a real
production service: a hardened container image, Kubernetes manifests with
TLS, a GitHub Actions CI/CD pipeline that builds, scans, publishes and
auto-deploys the image, and four automation scripts (Problem 2).

```text
 _________________________________________
/ Observability is just asking the system \
\ how it feels, politely.                 /
 -----------------------------------------

        \   ^__^
         \  (oo)\_______
            (__)\       )\/\
                ||----w |
                ||     ||
```

---

## Assignment mapping

### Problem 1 — Containerise & deploy Wisecow on Kubernetes

| Requirement | Where it lives |
|---|---|
| Application source code | [`app/wisecow.py`](app/wisecow.py) — Python stdlib only, threaded HTTP server on 4499, `/healthz` + `/readyz` probes, graceful SIGTERM shutdown |
| Dockerfile creating the container image | [`Dockerfile`](Dockerfile) — pinned `python:3.12-slim`, non-root user (UID 10001), HEALTHCHECK, exec-form entrypoint |
| Kubernetes manifests, exposed as a Service | [`k8s/`](k8s/) — Namespace, Deployment (2 replicas, probes, resource limits, restricted securityContext), Service, Ingress, ConfigMap, HPA, NetworkPolicy, Kustomization |
| GitHub Actions CI/CD: build + push image on commit | [`.github/workflows/ci-cd.yml`](.github/workflows/ci-cd.yml) — lint → tests → build → Trivy scan → push to GHCR (`latest` + commit-SHA tags) |
| **Challenge:** auto-deploy to Kubernetes after successful build | `deploy` job in the same workflow — `kubectl apply -k k8s/` with the image pinned to the commit SHA + rollout verification |
| **Challenge:** TLS secure communication | [`k8s/ingress.yaml`](k8s/ingress.yaml) + [`k8s/clusterissuer.yaml`](k8s/clusterissuer.yaml) — cert-manager + Let's Encrypt, HTTPS redirect, HSTS (self-signed fallback for local clusters) |
| Public GitHub repository | This repo |

### Problem 2 — Automation scripts (any two required — all four included)

| Script | What it does |
|---|---|
| [`scripts/system_health.py`](scripts/system_health.py) | CPU / memory / disk / load / top processes with threshold alerts (console + log file), JSON mode, watch mode |
| [`scripts/backup.py`](scripts/backup.py) | Timestamped `.tar.gz` backup, SHA-256 verification + checksum sidecar, optional rsync/scp to a remote host, retention pruning, success/failure report |
| [`scripts/log_analyzer.py`](scripts/log_analyzer.py) | Combined-format access-log analysis: 404 count, most-requested pages, top IPs, status breakdown, top user agents (`.gz` supported) |
| [`scripts/health_checker.py`](scripts/health_checker.py) | HTTP up/down checker with retries + exponential backoff, expected status/body assertions, multi-URL and watch modes |

All scripts are Python-stdlib-only, have `--help`, sensible defaults, and
meaningful exit codes (`0` ok, `2` alert/down, `1` error) so they drop
straight into cron or CI.

---

## Architecture

```mermaid
flowchart LR
    user([User / Browser]) -- "HTTPS :443 (TLS)" --> ingress
    subgraph cluster["Kubernetes cluster"]
        ingress["Ingress (nginx)<br/>TLS termination<br/>cert-manager + Let's Encrypt"]
        svc["Service<br/>ClusterIP :80"]
        subgraph ns["Namespace: wisecow (Pod Security: restricted)"]
            pod1["Wisecow pod<br/>:4499 non-root<br/>read-only rootfs"]
            pod2["Wisecow pod<br/>:4499 non-root<br/>read-only rootfs"]
            hpa["HPA 2-6 replicas<br/>CPU 70%"]
        end
        ingress --> svc --> pod1 & pod2
        hpa -. scales .-> pod1 & pod2
    end
    subgraph cicd["GitHub Actions CI/CD"]
        push["git push to main"] --> test["lint + unit tests<br/>+ YAML validation"]
        test --> build["docker build<br/>+ Trivy scan"]
        build --> ghcr[("GHCR<br/>ghcr.io/owner/wisecow")]
        ghcr --> deploy["kubectl apply -k<br/>rollout status"]
    end
    deploy -.-> cluster
```

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) ·
Demo walkthrough: [docs/DEMO.md](docs/DEMO.md)

---

## Quickstart

### Option A — Docker Compose (fastest local demo)

```bash
docker compose up --build
curl http://localhost:4499/wisdom     # plain-text cowsay
curl http://localhost:4499/healthz    # {"status": "ok", ...}
# or open http://localhost:4499 in a browser
```

### Option B — Plain Docker

```bash
docker build -t wisecow:local .
docker run --rm -p 4499:4499 wisecow:local
```

### Option C — Kubernetes (kind / minikube / any cluster)

```bash
# 1. Build and load the image (kind example; skip if pulling from GHCR)
docker build -t ghcr.io/vishwateja2345/wisecow:latest .
kind load docker-image ghcr.io/vishwateja2345/wisecow:latest

# 2. Deploy everything (namespace, config, deployment, service,
#    ingress, HPA, network policy) with one command
kubectl apply -k k8s/

# 3. Watch it come up
kubectl -n wisecow rollout status deployment/wisecow
kubectl -n wisecow get pods,svc,ingress

# 4. Try it without DNS/ingress via port-forward
kubectl -n wisecow port-forward svc/wisecow 4499:80
curl http://localhost:4499/wisdom
```

### Run the tests (no pip installs needed)

```bash
python3 -m unittest discover -s tests -v   # 20 tests
```

---

## TLS setup (challenge)

TLS is terminated at the Ingress; pods only ever see plain HTTP inside the
cluster, and the NetworkPolicy ensures only the ingress controller can
reach them.

**Production (real domain):**

1. Install [cert-manager](https://cert-manager.io/docs/installation/) and
   the [ingress-nginx](https://kubernetes.github.io/ingress-nginx/deploy/)
   controller.
2. Point your DNS name at the ingress controller's external IP.
3. Apply the issuers once per cluster:
   `kubectl apply -f k8s/clusterissuer.yaml`
4. Set your domain in `k8s/ingress.yaml` (`wisecow.example.com` →
   your domain) and deploy: `kubectl apply -k k8s/`.
5. cert-manager automatically obtains and renews a Let's Encrypt
   certificate into the `wisecow-tls` Secret. HTTP requests are
   308-redirected to HTTPS and an HSTS header is served.

**Local demo (no public DNS):** change the Ingress annotation to
`cert-manager.io/cluster-issuer: wisecow-selfsigned` and cert-manager will
issue a self-signed certificate instead — same TLS wiring, browser warning
expected.

Verify:

```bash
kubectl -n wisecow get certificate wisecow-tls
curl -I https://wisecow.example.com/healthz
```

---

## CI/CD setup

The workflow ([`.github/workflows/ci-cd.yml`](.github/workflows/ci-cd.yml))
runs on every push and pull request:

1. **Test** — ruff lint, 20 unit tests, YAML validation of all manifests.
2. **Build & push** — Docker image built, scanned with Trivy (results in the
   GitHub Security tab), pushed to
   `ghcr.io/<owner>/wisecow` tagged `latest` and `sha-<commit>`.
   Pull requests build but never push. No extra registry secret is needed —
   the built-in `GITHUB_TOKEN` is used.
3. **Deploy (challenge)** — on pushes to `main`, if a `KUBE_CONFIG` secret
   exists, the workflow pins the image tag to the exact commit SHA,
   runs `kubectl apply -k k8s/`, and waits for
   `kubectl rollout status` to succeed. Without the secret the job
   no-ops with a notice, so forks stay green.

**To enable auto-deploy**, add one repository secret
(Settings → Secrets and variables → Actions):

| Secret | Value |
|---|---|
| `KUBE_CONFIG` | Base64-encoded kubeconfig for a least-privilege deploy service account: `base64 -w0 ~/.kube/config` |

> Tip: scope that service account to the `wisecow` namespace only
> (Role + RoleBinding), never cluster-admin.

---

## Problem 2 scripts — usage & sample output

### 1. System health monitoring

```bash
python3 scripts/system_health.py --cpu 80 --memory 85 --disk 90
python3 scripts/system_health.py --json --log-file /var/log/health.log
python3 scripts/system_health.py --watch 10
```

```text
System health - myhost
  CPU:    16.0%
  Memory: 93.6% (7488/7998 MB)
  Disk:   3.0% (0.2/8.1 GB on /)
  Load:   [0.92, 1.2, 1.59]
  Top processes (pid, cpu%, mem%, command):
        706   21.4%   10.4%  hatch
  ALERTS:
    !! Memory 93.6% >= threshold 90.0%
(exit code 2 - threshold breached)
```

### 2. Automated backup

```bash
python3 scripts/backup.py --source ~/data --dest ~/backups --keep 7
python3 scripts/backup.py --source /srv/app --dest /mnt/backups \
    --remote user@backup.example.com:/srv/backups
```

```text
BACKUP SUCCESS
  source:   /home/user/data
  archive:  /home/user/backups/data-20261231-020000.tar.gz
  size:     0.42 MB
  sha256:   27cc896925e79d242ed4d34c2fc88883eedfa6d464951fbb7e51f9ef054fa65f
  verified: yes (tar integrity + checksum sidecar written)
```

### 3. Log file analyzer

```bash
python3 scripts/log_analyzer.py /var/log/nginx/access.log --top 10
python3 scripts/log_analyzer.py access.log.gz --json
```

```text
Log analysis summary
  total requests:    6
  malformed lines:   0
  unique client IPs: 3
  bytes served:      3,278
  404 Not Found:     2
  status codes:      200=4, 404=2
  most requested pages:
         2  /
         1  /wisdom
  top client IPs:
         3  192.168.1.10
```

### 4. Application health checker

```bash
python3 scripts/health_checker.py http://localhost:4499/healthz --expect-text ok
python3 scripts/health_checker.py https://wisecow.example.com/healthz --watch 30
```

```text
[UP  ] http://127.0.0.1:4499/healthz  status=200  latency=22ms  attempts=1  ok
```

---

## Design & security decisions

- **Zero dependencies.** The app and all four scripts use only the Python
  standard library — small image, no supply-chain risk, nothing to
  `pip install` to run the tests.
- **Non-root everywhere.** Image user UID 10001, `runAsNonRoot`,
  `readOnlyRootFilesystem`, all Linux capabilities dropped,
  `allowPrivilegeEscalation: false`, seccomp `RuntimeDefault`, and the
  namespace enforces the Pod Security **restricted** profile.
- **Probes done properly.** Separate `/healthz` (liveness) and `/readyz`
  (readiness) endpoints; `maxUnavailable: 0` rolling updates; graceful
  SIGTERM handling so rollouts never cut in-flight requests.
- **Immutable deploys.** CI tags images by commit SHA and the deploy job
  pins that exact tag — `latest` is only a convenience for humans.
- **NetworkPolicy.** Pods accept traffic only from the ingress-controller
  namespace and can only egress to DNS.
- **Resource requests/limits + HPA** (2–6 replicas at 70% CPU) so the
  service scales and can't starve neighbours.
- **Scanned images.** Trivy runs on every build; findings land in the
  GitHub Security tab.

## Screenshots / demo

A working-product demo video (`wisecow-working-demo.mp4`, 90s, 1280x720)
accompanies this submission: [Watch the working demo](https://drive.google.com/file/d/1NVXdwDTYpToJQ5RlmAlZ6uhiApGNHxND/view?usp=drivesdk). Every output in it is real, captured live:
the Wisecow server running on port 4499, `/wisdom`, `/healthz` and
`/readyz` responses, the 20-test suite passing, and all four Problem 2
scripts executing (including a real threshold alert and a verified
backup). The Kubernetes/TLS/CI-CD segment shows the actual manifest
files and deploy steps, honestly labelled - no fake kubectl output.
See [docs/DEMO.md](docs/DEMO.md) to reproduce every step.

## Repository layout

```text
.
├── app/wisecow.py               # Wisecow web server (stdlib only)
├── Dockerfile                   # hardened container image
├── docker-compose.yml           # one-command local demo
├── k8s/                         # Kubernetes manifests (kustomize)
│   ├── namespace.yaml  configmap.yaml  deployment.yaml
│   ├── service.yaml    ingress.yaml    clusterissuer.yaml
│   ├── hpa.yaml        networkpolicy.yaml  kustomization.yaml
├── .github/workflows/ci-cd.yml  # lint → test → build → scan → push → deploy
├── scripts/                     # Problem 2 (all four)
│   ├── system_health.py  backup.py
│   ├── log_analyzer.py   health_checker.py
├── tests/                       # 20 unit tests (stdlib unittest)
└── docs/                        # architecture + demo walkthrough
```

---

**Author:** Vishwateja Gangishetty — Hyderabad, India ·
[LinkedIn](https://www.linkedin.com/in/vishwateja2345) ·
[GitHub](https://github.com/vishwateja2345) ·
[Portfolio](https://vishwateja.online)
