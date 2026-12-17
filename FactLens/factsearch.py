"""One fact-search task. It never plans a report or writes chapters."""
import json,time,os
import news,ark,atoms,semantic,decomposition,provenance
import channels,jobs,library,relate,steps

def execute(search_id):
    rows=jobs.query('SELECT * FROM searches WHERE search_id=?',(search_id,))
    if not rows:return 'missing'
    row=rows[0]
    if row['state']!='running':return 'stopped'
    scope=json.loads(row['scope'] or '{}')
    checkpoint=json.loads(row['checkpoint'] or '{}')
    started=checkpoint.get('started') or time.perf_counter()
    try:
        if 'bundle' not in checkpoint:
            if scope.get('materials'):
                records=scope['materials']
                meta=dict(requests=0,quotas={})
            else:
                def progress(stage):
                    _touch(search_id,stage,checkpoint)
                def call(*args,**kwargs):
                    _alive(search_id)
                    if not ark.configured() or os.getenv('FACTLENS_OFFLINE')=='1':raise ark.Failure('未启用在线模型')
                    if _spent(search_id)>=row['budget_limit']:raise ark.Failure('模型请求已达上限')
                    spend(search_id)
                    token=jobs._charge(search_id,'fact_search')
                    try:return ark.model(*args,**kwargs)
                    finally:jobs._uncharge(token)
                checkpoint['started']=started
                if 'plan' not in checkpoint:
                    progress('规划多语言查询')
                    try:checkpoint['plan']=news.plan(scope,call)
                    except jobs.Cancelled:raise
                    except Exception:
                        checkpoint['plan']=dict(steps.plan(scope),window=news.window(scope))
                        checkpoint['warning']='未能生成多语言查询，使用原词检索'
                planned=checkpoint['plan']
                if 'records' not in checkpoint:
                    progress('全球检索')
                    records,meta=news.discover(planned,scope,search_id,call)
                    progress('读取公开正文')
                    records,meta['filtered']=news.acquire(records,planned)
                    checkpoint.update(records=records,channel=meta)
                    progress('原文已归档')
                records,meta=checkpoint['records'],checkpoint['channel']
                meta['extraction']=atoms.extract(records,planned,call,progress)
                progress('拆分复合主张')
                # Preserve the last request for semantic merging.
                split=decomposition.run(records,call if _spent(search_id)+1<row['budget_limit'] else None)
                if checkpoint.get('warning'):meta['extraction']['errors'].append(checkpoint['warning'])
            bundle=relate.analyze(records,scope)
            if 'extraction' in meta:
                bundle['failures'].extend(meta.get('errors',[])+meta['extraction']['errors'])
                bundle['failures']=list(dict.fromkeys(bundle['failures']))
                bundle['stats']['independent']=None
                bundle['stats']['rejected']=meta['extraction']['rejected']
                progress('跨来源语义归并')
                semantic.merge(bundle,call if _spent(search_id)<row['budget_limit'] else None)
                bundle['stats'].update(split)
                progress('核查出处与同源线索')
                provenance.trace(bundle)
                bundle['queries']=checkpoint['plan']['queries']
                if not bundle['facts']:bundle['gaps'].append('没有通过原文校验的主张，请检查渠道、时间范围或模型预算。')
            checkpoint=dict(plan=checkpoint.get('plan') or steps.plan(scope),bundle=bundle,channel=meta,started=started,cached=[])
            _touch(search_id,'提取',checkpoint)
        bundle=checkpoint['bundle']
        extraction=checkpoint.get('channel',{}).get('extraction')
        hits=extraction['hits'] if extraction else 0
        misses=extraction['misses'] if extraction else 0
        first=checkpoint.get('first_snapshot')
        for version in ([] if extraction else bundle.get('versions') or []):
            _alive(search_id)
            if version['version_id'] in checkpoint.get('cached',[]):continue
            if library.cache_extract(version,bundle.get('claims') or []):hits+=1
            else:misses+=1
            checkpoint.setdefault('cached',[]).append(version['version_id'])
            if not first and version.get('body_state')=='正文':
                elapsed=int((time.perf_counter()-float(checkpoint.get('started') or started))*1000)
                first=library.save_bundle(search_id,bundle,True,elapsed,hits,misses,_spent(search_id))
                checkpoint['first_snapshot']=first
                jobs.query('UPDATE searches SET result=? WHERE search_id=? AND state=?',(json.dumps(dict(snapshot_id=first)),search_id,'running'))
                _touch(search_id,'首批可核验',checkpoint)
            else:
                _touch(search_id,'提取',checkpoint)
        elapsed=int((time.perf_counter()-float(checkpoint.get('started') or started))*1000)
        snapshot_id=library.save_bundle(search_id,bundle,False,elapsed,hits,misses,_spent(search_id))
        checkpoint['snapshot_id']=snapshot_id
        jobs.query("""UPDATE searches SET state='done',stage='搜索完成',checkpoint=?,result=?
                      WHERE search_id=? AND state='running'""",
                   (json.dumps(checkpoint,ensure_ascii=False),json.dumps(dict(snapshot_id=snapshot_id),ensure_ascii=False),search_id))
        return 'ok'
    except jobs.Cancelled:
        return 'cancelled'
    except Exception:
        jobs.query("UPDATE searches SET state='error',stage='搜索中断，未自动重试' WHERE search_id=? AND state='running'",(search_id,))
        return 'error'

def _alive(search_id):
    rows=jobs.query('SELECT state FROM searches WHERE search_id=?',(search_id,))
    if not rows or rows[0]['state']!='running':raise jobs.Cancelled()

def _touch(search_id,stage,checkpoint):
    _alive(search_id)
    if not jobs.query("UPDATE searches SET stage=?,checkpoint=? WHERE search_id=? AND state='running' RETURNING search_id",
                      (stage,json.dumps(checkpoint,ensure_ascii=False),search_id)):
        raise jobs.Cancelled()

def _spent(search_id):
    rows=jobs.query('SELECT budget_used FROM searches WHERE search_id=?',(search_id,))
    return rows[0]['budget_used'] if rows else 0

def spend(search_id):
    """Count one model request. Local extraction does not call this."""
    def tx(db):
        row=db.execute('SELECT budget_limit,budget_used FROM searches WHERE search_id=?',(search_id,)).fetchone()
        if row is None:raise jobs.Cancelled()
        if row['budget_used']>=row['budget_limit']:raise RuntimeError('已达搜索预算')
        db.execute('UPDATE searches SET budget_used=budget_used+1 WHERE search_id=?',(search_id,))
    jobs.transaction(tx)
