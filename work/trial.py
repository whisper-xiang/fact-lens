import ark,app,json
d,n,w=ark.collect('工农剪刀差',True,app.search)
print(len(d),n,w,flush=True)
json.dump([d,n,w],open("work/search.json","w"))
c,r=ark.write('工农剪刀差',d,True,n)
print(n,[t for t,p in c],len(r),c[0][1][0],flush=True)
json.dump([d,n,w,c,r],open('work/trial.json','w'))
