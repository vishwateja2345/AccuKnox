# Solution Engineer Trainee — Technical Report
## Problem 1 summary
Falco (detection, eBPF syscalls, alerting) vs KubeArmor (enforcement, LSM/eBPF, block/audit process/file/network). Kyverno (Kubernetes-native YAML, validate/mutate/generate, image verification) vs OPA Gatekeeper (Rego, general-purpose, constraint templates). AccuKnox relevance: customers need prevention (admission), enforcement (runtime) and detection (observability) as one posture story, not three disconnected tools — that is the Solution Engineer narrative: map customer risk → layer → measurable outcome.
## Problem 2 summary
DVWA on local Kubernetes (manifests provided) + identical surfaces executed locally: SQLi, reflected XSS, command injection. Each shown vulnerable → fixed, with Kubernetes compensating controls (NetworkPolicy, Kyverno, KubeArmor, Falco). Evidence: `docs/demo-output.txt`, `screenshots/`, unit tests 9/9.
## What I would do in a customer PoC
1) Discover: cluster inventory, compliance driver, blast-radius concerns. 2) Baseline: posture scan + Falco audit mode (no blocking). 3) Enforce gradually: Kyverno audit→enforce, KubeArmor audit→block on one namespace. 4) Prove: re-run the 3 attacks, show blocked/alerted. 5) Handover: runbooks, alert tuning, success metrics.
