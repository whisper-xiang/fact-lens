"""The FastAPI server uses the same routes, and a live worker lease survives an API restart."""
import sys,tempfile,unittest
from pathlib import Path
site=Path(__file__).resolve().parent.parent/'.venv'/'lib'/f'python{sys.version_info.major}.{sys.version_info.minor}'/'site-packages'
if site.exists() and str(site) not in sys.path:sys.path.insert(0,str(site))
from fastapi.testclient import TestClient

import factlens.http.gateway as gateway
import factlens.queue.jobs as jobs


class GatewayTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=jobs.DB
        jobs.DB=Path(self.tmp.name)/'t.sqlite3'
        jobs.init()
        self.client=TestClient(gateway.api)
    def tearDown(self):
        jobs.DB=self.old
        self.tmp.cleanup()
    def test_same_routes_and_host_check(self):
        page=self.client.get('/')
        self.assertEqual(page.status_code,200)
        self.assertIn('FactLens',page.text)
        moved=self.client.get('/app',follow_redirects=False)
        self.assertEqual(moved.status_code,302)
        self.assertEqual(moved.headers['location'],'/app/')
        self.assertEqual(self.client.get('/jobs',headers={'Host':'evil.example'}).status_code,403)
        listed=self.client.get('/jobs',headers={'Host':'127.0.0.1:80'})
        self.assertEqual(listed.status_code,200)
        self.assertEqual(listed.json(),[])
    def test_live_lease_survives_api_restart(self):
        uid=jobs.start('题','lease',None)['id']
        jobs.query('UPDATE dispatch SET owner=?,lease_until=? WHERE id=?',('held',jobs.later(60),uid))
        jobs.init()
        self.assertEqual(jobs.get(uid)['state'],'running')
        jobs.query('UPDATE dispatch SET owner=NULL,lease_until=NULL WHERE id=?',(uid,))
        jobs.init()
        self.assertEqual(jobs.get(uid)['state'],'interrupted')


if __name__=='__main__':
    unittest.main()
