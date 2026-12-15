import app,urllib.error,json
try:
 r=app.request(app.env('ARK_CHAT_BASE_URL')+'/responses',dict(model=app.env('ARK_MODEL_ID'),input='联网查财政部1979年粮食统购价格提高比例，给一条带引用的答案。',tools=[dict(type='web_search',sources=['search_engine'],limit=4,max_keyword=2)],thinking=dict(type='disabled'),store=False),app.env('ARK_API_KEY'))
 print(str(r['output'])[:1250]);print(str(r['output'])[-900:])
except urllib.error.HTTPError as e:print(e.code,e.read().decode().replace(app.env('ARK_API_KEY'),'***')[:450])
