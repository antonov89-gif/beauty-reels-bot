import json,unittest
from preflight import report
class PreflightTests(unittest.TestCase):
 def test_secret_presence_without_disclosure(self):
  r=report({'CODESPACES':'true','GEMINI_API_KEY':'private-value','GITHUB_REPOSITORY':'owner/repo'})
  self.assertTrue(r['secret_present']);self.assertTrue(r['codespaces_marker']);self.assertNotIn('private-value',json.dumps(r))
 def test_missing(self):
  r=report({});self.assertFalse(r['secret_present']);self.assertFalse(r['codespaces_marker']);self.assertIsNone(r['source_repository'])
if __name__=='__main__':unittest.main()
