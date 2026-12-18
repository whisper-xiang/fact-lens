from urllib.request import Request,urlopen
from urllib.parse import quote_plus
from concurrent.futures import ThreadPoolExecutor
import re, json,pathlib
root=pathlib.Path(__file__).parent
q=quote_plus(json.loads((root.parent/'p064/queries.json').read_text())['0'][0]['query'])
def f(pair):
 key,u=pair
 try:
  with urlopen(Request('https://'+u+q,headers={'User-Agent':'FactLens/1.0'}),timeout=10) as r:
   b=r.read(1600000)
   (root/(key+'.html')).write_bytes(b)
   print(key,len(b),re.findall(b'<title[^>]*>(.*?)</title>',b)[:1].__str__()[:65],len(re.findall(b'copernicus.eu',b)),re.findall(b'<h3[^>]*>.*?</h3>',b,re.S)[:1].__str__()[:145])
 except Exception as e:print(key,str(e)[:45])
with ThreadPoolExecutor(4) as p:list(p.map(f,dict(sogou='www.sogou.com/web?query=',yahoo='search.yahoo.co.jp/search?p=',so='www.so.com/s?q=',eco='www.ecosia.org/search?q=',ddg='html.duckduckgo.com/html/?q=',bing='www.bing.com/search?q=',start='www.startpage.com/sp/search?query=',yandex='yandex.com/search/?text=').items()))
