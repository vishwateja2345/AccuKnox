# Wisecow — Demo Script

A 5-minute walkthrough a reviewer can follow. The primary demo video
is `wisecow-working-demo-male-voiceover.mp4` (91s, with professional
male-voice narration) showing the same steps with real, live-captured
terminal output - server start, wisdom/health curls, 20/20 tests, and
all four scripts running. A silent version,
`wisecow-working-demo.mp4` (90s), is also available.

## 1. Run it locally (30 seconds)

```bash
docker compose up --build
curl http://localhost:4499/wisdom
curl http://localhost:4499/healthz
```

Expected: an ASCII cow with a wisdom quote, then
`{"status": "ok", "service": "wisecow"}`.
Open <http://localhost:4499> in a browser and refresh — new wisdom each time.

> No Docker handy? The app is stdlib-only:
> `python3 app/wisecow.py` then curl the same URLs.

## 2. Run the test suite

```bash
python3 -m unittest discover -s tests -v
```

Expected: **20 tests, OK** — cowsay rendering, HTTP endpoints, security
headers, log parsing, backup create/verify, health-checker up/down,
threshold alerting.

## 3. Deploy to Kubernetes

```bash
kubectl apply -k k8s/
kubectl -n wisecow rollout status deployment/wisecow
kubectl -n wisecow get pods,svc,ingress,hpa
kubectl -n wisecow port-forward svc/wisecow 4499:80
curl http://localhost:4499/wisdom
```

Point out: 2 replicas, probes passing, restricted Pod Security namespace.

## 4. TLS

```bash
kubectl apply -f k8s/clusterissuer.yaml   # once per cluster
kubectl -n wisecow get certificate wisecow-tls
curl -I https://wisecow.example.com/healthz   # your domain here
curl -I http://wisecow.example.com/healthz    # 308 -> https
```

Explain: cert-manager + Let's Encrypt auto-issues/renews; self-signed
issuer included for local clusters (change one annotation).

## 5. CI/CD

Push any commit to `main` and open the **Actions** tab:

1. `Lint & unit tests` — ruff, 20 tests, YAML validation.
2. `Build, scan & push image` — Docker build, Trivy scan (Security tab),
   push to `ghcr.io/<owner>/wisecow` with `latest` + `sha-<commit>` tags.
3. `Deploy to Kubernetes` — with a `KUBE_CONFIG` secret set, applies the
   kustomize manifests pinned to the new SHA tag and verifies rollout;
   without it, skips cleanly with a notice.

## 6. Problem 2 scripts (all four)

```bash
python3 scripts/system_health.py
python3 scripts/backup.py --source ~/data --dest ~/backups --keep 7
python3 scripts/log_analyzer.py /var/log/nginx/access.log
python3 scripts/health_checker.py http://localhost:4499/healthz --expect-text ok
```

Each prints a clear report and uses exit codes (`0` ok, `2` alert/down,
`1` error) so they work from cron/CI. Try
`python3 scripts/system_health.py --memory 10` to see an alert fire, and
stop the server then re-run the health checker to see `[DOWN]` + retries.

## Talking points if asked "why did you do it this way?"

- Zero dependencies → tiny, auditable image; nothing to patch.
- Non-root + read-only rootfs + dropped caps + restricted namespace →
  defence in depth, not just "it runs".
- SHA-pinned deploys + rollout verification → every deploy is traceable
  and reversible.
- TLS at the ingress with cert-manager → certificates renew themselves;
  pods stay simple and never handle private keys.
