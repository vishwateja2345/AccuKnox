import sys,os,unittest
sys.path.insert(0,os.path.join(os.path.dirname(__file__),"..","scripts"))
from local_dvwa_demo import search_vuln,search_safe,xss_vuln,xss_safe,ping_vuln,ping_safe
class T(unittest.TestCase):
    def test_sqli_vuln_leaks_all(self): self.assertEqual(len(search_vuln("' OR '1'='1")),3)
    def test_sqli_safe_blocks(self): self.assertEqual(search_safe("' OR '1'='1"),[])
    def test_sqli_safe_normal(self): self.assertEqual(len(search_safe("admin")),1)
    def test_xss_vuln_reflects(self): self.assertIn("<script>",xss_vuln("<script>alert(1)</script>"))
    def test_xss_safe_escapes(self): self.assertNotIn("<script>",xss_safe("<script>alert(1)</script>"))
    def test_ping_vuln_shows_injection(self): self.assertIn("cat /etc/passwd",ping_vuln("127.0.0.1; cat /etc/passwd"))
    def test_ping_safe_rejects(self): self.assertIn("REJECTED",ping_safe("127.0.0.1; cat /etc/passwd"))
    def test_ping_safe_allows_ip(self): self.assertIn("allow-list",ping_safe("127.0.0.1"))
    def test_ping_safe_rejects_bad_ip(self): self.assertIn("REJECTED",ping_safe("999.1.1.1"))
if __name__=="__main__": unittest.main()
