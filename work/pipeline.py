exec(open('work/deep_collect.py').read())
if not x['questions'][0]['alternatives']:raise Exception('no plan')
exec(open('work/deep_write.py').read())
