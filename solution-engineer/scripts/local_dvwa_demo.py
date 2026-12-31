"""Local-only DVWA-like demo. Binds 127.0.0.1, in-memory DB, NO shell execution.
Three surfaces, each with /vuln (unsafe) and /safe (fixed) behaviour for comparison."""
import sqlite3, html, re
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

def db():
    c=sqlite3.connect(":memory:"); c.execute("CREATE TABLE users(id INT,name TEXT,role TEXT)")
    c.executemany("INSERT INTO users VALUES(?,?,?)",[(1,"admin","admin"),(2,"vishwateja","user"),(3,"guest","user")]); return c

def search_vuln(q):
    c=db(); rows=c.execute(f"SELECT id,name,role FROM users WHERE name='{q}'").fetchall(); return rows
def search_safe(q):
    c=db(); return c.execute("SELECT id,name,role FROM users WHERE name=?", (q,)).fetchall()
def xss_vuln(q): return f"<html><body>Results for: {q}</body></html>"
def xss_safe(q): return f"<html><body>Results for: {html.escape(q)}</body></html>"
IP=re.compile(r"^(\d{1,3}\.){3}\d{1,3}$")
def ping_vuln(host):
    # SIMULATED only: shows the command that WOULD be built. Never executed.
    return f"[simulated, not executed] ping -c 1 {host}"
def ping_safe(host):
    if not IP.match(host) or any(int(p)>255 for p in host.split(".")):
        return "REJECTED: only a valid IPv4 address is allowed"
    return f"[simulated, not executed] ping -c 1 {host}  (allow-list validated)"

class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        u=urlparse(self.path); q=parse_qs(u.query).get("q",[""])[0]
        routes={"/vuln/sqli":lambda:str(search_vuln(q)),"/safe/sqli":lambda:str(search_safe(q)),
                "/vuln/xss":lambda:xss_vuln(q),"/safe/xss":lambda:xss_safe(q),
                "/vuln/ping":lambda:ping_vuln(q),"/safe/ping":lambda:ping_safe(q),
                "/healthz":lambda:"ok"}
        body=routes.get(u.path,lambda:"DVWA-like local demo: /vuln|sqli,xss,ping and /safe/...")()
        self.send_response(200); self.send_header("Content-Type","text/html")
        if u.path.startswith("/safe"): self.send_header("Content-Security-Policy","default-src 'self'")
        self.end_headers(); self.wfile.write(body.encode())
if __name__=="__main__":
    print("Local DVWA-like demo on http://127.0.0.1:18080 (Ctrl+C to stop)")
    HTTPServer(("127.0.0.1",18080),H).serve_forever()
