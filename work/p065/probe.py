from urllib.request import Request,urlopen
from concurrent.futures import ThreadPoolExecutor
import re
def probe(u):
 try:
  with urlopen(Request('https://'+u+'river+flood+official+statement',headers={'User-Agent':'FactLens/1.0'}),timeout=9) as r:
   b=r.read(1200000)
   print(u,len(b),re.findall(b'<title[^>]*>(.*?)</title>',b)[:1].__str__()[:95],re.findall(b'href="(https?://[^"]+)',b)[:2].__str__()[:115])
 except Exception as e:print(u,str(e)[:50])
with ThreadPoolExecutor(4) as pool:list(pool.map(probe,['www.google.com/search?q=','html.duckduckgo.com/html/?q=','search.yahoo.com/search?p=','www.mojeek.com/search?q=','www.bing.com/search?format=rss&q=','search.brave.com/search?q=','www.baidu.com/s?wd=','www.sogou.com/web?query=','news.google.com/rss/search?q=']))
