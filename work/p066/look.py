from capture import *
import re
def prior(u):
 for directory in ('p064/cache','p065'):
  path=root.parent/directory/hashlib.sha256(u.encode()).hexdigest()
  if path.exists():return pickle.loads(path.read_bytes())
def live(u):
 p=cache/hashlib.sha256(u.encode()).hexdigest()
 if p.exists():return pickle.loads(p.read_bytes())
data=json.load(open('benchmarks/engines/audit.json'))['P0-6.5']
if __name__=='__main__':
 for k,a in data.items():
  for d in a['pages']:
   u=d['url']
   if not any(x in u for x in ('copernicus.eu/surface','www.fda','investor.lilly','espn.com','miit.gov','govdelivery','aljazeera')):continue
   x=live(u) or prior(u)
   print(u[:60],str(x)[:85] if not x or not isinstance(x[0],bytes) else len(x[0]))
   if not x or not isinstance(x[0],bytes):continue
   s=x[0].decode('utf8','ignore')
   print(re.findall('(?i).{0,35}(?:datePublished|2026-12-\d\d|December \d+, 2026|\d+ December 2026|articleBody|dateCreated|<time ).{0,45}',s)[:5])
