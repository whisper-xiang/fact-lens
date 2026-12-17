"""One fact-search task. It never plans a report or writes chapters."""
import json,time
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
                planned=steps.plan(scope)
                _touch(search_id,'检索',dict(checkpoint,plan=planned,started=started))
                records,meta=channels.gather(planned,scope,search_id)
            bundle=relate.analyze(records,scope)
            checkpoint=dict(plan=checkpoint.get('plan') or steps.plan(scope),bundle=bundle,channel=meta,started=started,cached=[])
            _touch(search_id,'提取',checkpoint)
        bundle=checkpoint['bundle']
        hits=0;misses=0
        first=checkpoint.get('first_snapshot')
        for version in bundle.get('versions') or []:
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
