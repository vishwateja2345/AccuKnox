# Wisecow — Architecture & Design Notes

## Request flow

1. A user hits `https://wisecow.example.com/`. DNS resolves to the
   ingress-nginx controller's external IP.
2. The Ingress terminates TLS using the certificate cert-manager issued
   into the `wisecow-tls` Secret (Let's Encrypt in production,
   self-signed locally). Plain HTTP is 308-redirected to HTTPS and an
   HSTS header is added.
3. The controller forwards to the `wisecow` Service (ClusterIP, port 80),
   which load-balances across healthy pods on port 4499.
4. Each pod runs `app/wisecow.py` — a threaded, stdlib-only HTTP server —
   as UID 10001 with a read-only root filesystem. It renders a random
   wisdom quote in an ASCII cowsay bubble.
5. Kubernetes continuously probes `/healthz` (liveness: restart me if I
   wedge) and `/readyz` (readiness: only send traffic when I can serve).
   The HPA scales the Deployment between 2 and 6 replicas at 70% CPU.

```mermaid
sequenceDiagram
    participant U as User
    participant I as Ingress (TLS)
    participant S as Service
    participant P as Wisecow pod :4499
    U->>I: GET https://wisecow.example.com/
    I->>I: TLS handshake (cert-manager cert)
    I->>S: HTTP (in-cluster only)
    S->>P: forward to a ready pod
    P-->>U: 200 HTML cowsay wisdom
```

## Delivery flow (CI/CD)

```mermaid
flowchart LR
    A[git push / PR] --> B[ruff lint]
    B --> C[20 unit tests]
    C --> D[YAML validation]
    D --> E[docker build]
    E --> F[Trivy scan]
    F --> G[push GHCR<br/>latest + sha-tag]
    G --> H{main + KUBE_CONFIG?}
    H -- yes --> I[kubectl apply -k<br/>pin SHA tag]
    I --> J[rollout status]
    H -- no --> K[skip with notice]
```

Key choices:

- **Immutable image tags.** Every build is tagged `sha-<full commit>`.
  The deploy job pins that exact tag via kustomize, so what runs in the
  cluster is always traceable to a commit and rollback is
  `kubectl -n wisecow rollout undo deployment/wisecow`.
- **PRs never publish.** Pull requests build the image (proving the
  Dockerfile works) but do not push or deploy.
- **Least-privilege tokens.** The workflow defaults to `contents: read`;
  only the publish job gets `packages: write`, and deployment uses a
  namespace-scoped kubeconfig secret.

## Security posture

| Layer | Control |
|---|---|
| Image | Pinned slim base, non-root user, no shell tools needed at runtime, `.dockerignore` keeps tests/docs/secrets out |
| Pod | `runAsNonRoot`, UID 10001, read-only rootfs, drop ALL caps, no privilege escalation, seccomp RuntimeDefault |
| Namespace | Pod Security Standards **restricted** (enforce/audit/warn) |
| Network | NetworkPolicy: ingress only from ingress-controller namespace; egress only DNS |
| Transport | TLS at ingress via cert-manager, HTTPS redirect, HSTS, `nosniff`/`DENY` framing headers from the app |
| Supply chain | Zero Python dependencies, Trivy scan on every build, SHA-pinned deploys |
| Availability | 2+ replicas, `maxUnavailable: 0` rollouts, probes, HPA, resource limits, graceful SIGTERM |

## Why stdlib-only Python?

The original Wisecow is a small shell/netcat-style server. Reimplementing
it with only the Python standard library keeps the exact behaviour
(fortune-style wisdom in a cowsay bubble on port 4499) while making it
robust: threaded request handling, HTTP/1.1 keep-alive, structured logs,
health/readiness endpoints and clean shutdown — with no third-party
packages to vet, pin or patch. The same philosophy applies to the four
Problem 2 scripts.

## Scaling & failure behaviour

- A pod crash → liveness probe restarts it; readiness removes it from the
  Service until healthy. With 2 replicas and `maxUnavailable: 0`, users
  see no downtime during rollouts or single-pod failures.
- Traffic spike → HPA adds replicas up to 6; resource limits stop a noisy
  pod from starving the node.
- Bad deploy → `rollout status` fails in CI, alerting immediately;
  `rollout undo` restores the previous ReplicaSet.
- Certificate expiry → cert-manager renews automatically ~30 days before
  expiry; Let's Encrypt emails the configured address on problems.
