import international as i
for q in ['China price scissors agriculture industry','agricultural surplus transfer industrialization China']:
 for db in ['OpenAlex','Crossref']:
    try:
        ds=i.fetch(q,db)
        print(db,len(ds),[d['title'] for d in ds[:3]])
    except Exception as e:print(e)
