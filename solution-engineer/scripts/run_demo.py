"""Run the 3 attack surfaces against the LOCAL demo only and print evidence."""
import threading, urllib.request, urllib.parse, sys, os
sys.path.insert(0, os.path.dirname(__file__))
from local_dvwa_demo import H
from http.server import HTTPServer
srv=HTTPServer(("127.0.0.1",18081),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
def get(p,q):
    url=f"http://127.0.0.1:18081{p}?q="+urllib.parse.quote(q)
    with urllib.request.urlopen(url,timeout=5) as r: return r.read().decode()
out=[]
def show(title,payload,vuln,safe):
    out.append(f"\n=== {title} ===\nPayload: {payload}\n[VULNERABLE] {get(vuln,payload)}\n[FIXED]      {get(safe,payload)}")
show("1. SQL INJECTION (search)", "' OR '1'='1", "/vuln/sqli","/safe/sqli")
show("2. REFLECTED XSS", "<script>alert('xss')</script>", "/vuln/xss","/safe/xss")
show("3. COMMAND INJECTION (ping, simulated - never executed)", "127.0.0.1; cat /etc/passwd", "/vuln/ping","/safe/ping")
show("3b. COMMAND INJECTION - legitimate input still works", "127.0.0.1", "/vuln/ping","/safe/ping")
text="AccuKnox Solution Engineer - DVWA local demo evidence (127.0.0.1 only)\n"+"\n".join(out)+"""
\n=== Mitigations demonstrated ===
SQLi: parameterised queries (no string-built SQL) + least-privilege DB user.
XSS: contextual HTML escaping + Content-Security-Policy: default-src 'self'.
Command injection: strict IPv4 allow-list, no shell, argument-array execution if ever needed.
Kubernetes layer: isolated namespace, NetworkPolicy (no internet egress), resource limits,
Kyverno admission (limits/no-privileged), KubeArmor runtime enforcement, Falco detection alerts.
"""
print(text)
os.makedirs(os.path.join(os.path.dirname(__file__),"..","docs"),exist_ok=True)
open(os.path.join(os.path.dirname(__file__),"..","docs","demo-output.txt"),"w").write(text)
srv.shutdown()
