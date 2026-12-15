import app,ark
s=open('work/www.sogou.com').read()
import inspect
exec(inspect.getsource(ark.sogou).replace('def sogou(q):','def sogou(q):').split('    with u.')[0]+'    s=open("work/www.sogou.com").read()\n    out=[]'+inspect.getsource(ark.sogou).split('    out=[]')[1],ark.__dict__)
print(len(ark.sogou('test')))
