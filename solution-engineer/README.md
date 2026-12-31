# AccuKnox Solution Engineer Trainee — Assignment
**Candidate:** Vishwateja Gangishetty · Hyderabad, India · gangishettyvishwateja@gmail.com · +91 9912657674
**LinkedIn:** https://www.linkedin.com/in/vishwateja2345 · **GitHub:** https://github.com/vishwateja2345 · **Portfolio:** https://vishwateja.online

## Problem 1 — Presentations (2 topics, 4 slides each)
Deck: `../AccuKnox_Solution_Engineer_Presentation.pptx` (+ PDF export)
1. **Falco vs KubeArmor** — runtime threat detection vs runtime enforcement (eBPF/LSM), AccuKnox relevance.
2. **Kyverno vs OPA (Gatekeeper)** — admission policy: YAML-native vs Rego, mutation/generation, AccuKnox relevance.
Recommendation: defence-in-depth — Kyverno/OPA at admission (prevent), KubeArmor to enforce least-privilege at runtime (block), Falco to detect & alert (observe). AccuKnox unifies these layers with posture + workload protection.

## Problem 2 — Local Kubernetes DVWA demo (3 attack surfaces)
Manifests in `k8s/` deploy DVWA (`vulnerables/web-dvwa`) into an isolated namespace with NetworkPolicy, resource limits, probes and Pod Security labels. Policies in `policies/` show Kyverno admission rules, a KubeArmor policy and Falco rules for the same workload.
Because this build VM has no Docker/kubectl, the identical attack surfaces were **run locally and safely** with `scripts/local_dvwa_demo.py` (binds 127.0.0.1 only, in-memory SQLite, no shell execution, no external targets):
1. SQL Injection (login/search) — vulnerable string-built query vs parameterised query.
2. Reflected XSS — unescaped reflection vs HTML-escaped output + CSP header.
3. Command Injection (ping) — simulated unsafe concatenation vs strict IP allow-list validation (never executed).
Run: `python3 scripts/run_demo.py` → writes `docs/demo-output.txt` and screenshots. Tests: `python3 -m unittest discover -s tests -v`.

## Safety / ethics
All attacks were performed only against a local, intentionally vulnerable demo on 127.0.0.1 that I built for this assignment. No external system was scanned or attacked. DVWA manifests are for an isolated local cluster (kind/minikube) only — never expose DVWA to the internet.

## Structure
`k8s/` DVWA manifests · `policies/` Kyverno/KubeArmor/Falco · `scripts/` local demo + runner · `tests/` unit tests · `docs/` report + demo output · `screenshots/` evidence images
