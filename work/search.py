import urllib.request as u,urllib.parse as p,concurrent.futures as c
def f(x):
 try:
  r=u.urlopen(u.Request(x+p.quote('工农剪刀差 测算'),headers={'User-Agent':'FactLens/1.0'}),timeout=10)
  b=r.read();print(x,len(b),b[:80]);open('work/'+p.urlsplit(x).hostname,'wb').write(b)
 except Exception as e:print(x,e)
with c.ThreadPoolExecutor(5) as pool:list(pool.map(f,['https://www.bing.com/search?q=','https://www.baidu.com/s?wd=','https://html.duckduckgo.com/html/?q=','https://api.crossref.org/works?rows=5&query=','https://www.sogou.com/web?query=']))
