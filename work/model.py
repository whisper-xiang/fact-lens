import app,urllib.error,json
try:
 r=app.request(app.env('ARK_CHAT_BASE_URL')+'/responses',dict(model=app.env('ARK_MODEL_ID'),input='请将工农剪刀差译成英文学术检索短语，只输出短语。',thinking=dict(type='disabled'),store=False),app.env('ARK_API_KEY'))
 print(str(r['output'])[:1250]);print(str(r['output'])[-900:])
except urllib.error.HTTPError as e:print(e.code,e.read().decode().replace(app.env('ARK_API_KEY'),'***')[:450])
