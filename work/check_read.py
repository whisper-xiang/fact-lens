import fulltext,json,concurrent.futures as f
docs=[d for d in json.load(open('work/deep_sources.json'))['docs'] if fulltext.links(d)]
docs.append(dict(url='https://ageconsearch.umn.edu/record/51636/files/paper%20746.pdf',title='Trade Liberalization and Agricultural Terms of Trade in China: Price Scissors Revisited',text='',kind='标题'))
with f.ThreadPoolExecutor(4) as pool:
 list(pool.map(fulltext.expand,docs))
for d in docs:print(d['title'][:21],d['access'],d['kind'],len(d['text']),d.get('pageCount'))
