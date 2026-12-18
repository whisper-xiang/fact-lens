from run import *
import participants
allhits={}
for file in root.glob('extra*.json'):allhits.update(json.loads(file.read_text()))
def query(b,p):
 a=participants.discover(b,p)
 _,rows=participants.retrieve(a,None,3,allhits.get)
 return participants.refine(a,rows,p)
if __name__=='__main__':
 result=[a['query'] for k,b,p in inputs() for a in query(b,p)]
 print(json.dumps(result,ensure_ascii=False))
