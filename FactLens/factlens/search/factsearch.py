"""One fact-search task. It never plans a report or writes chapters."""
import json,time,os
import factlens.search.news as news
import factlens.model.ark as ark
import factlens.search.atoms as atoms
import factlens.search.context as context
import factlens.search.semantic as semantic
import factlens.search.decomposition as decomposition
import factlens.search.provenance as provenance
import factlens.search.followup as followup
import factlens.search.reading as reading
import factlens.search.channels as channels
import factlens.queue.jobs as jobs
import factlens.library.library as library
import factlens.search.relate as relate
import factlens.search.steps as steps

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
            def progress(stage):
                _touch(search_id,stage,checkpoint)
            unavailable=None
            def call(*args,**kwargs):
                nonlocal unavailable
                _alive(search_id)
                if unavailable:raise ark.Failure(unavailable)
                if not ark.configured() or os.getenv('FACTLENS_OFFLINE')=='1':raise ark.Failure('未启用在线模型')
                if _spent(search_id)>=row['budget_limit']:raise ark.Failure('模型请求已达上限')
                spend(search_id)
                token=jobs._charge(search_id,'fact_search')
                try:return ark.model(*args,**kwargs)
                except ark.Failure as exc:
                    if 'AccountOverdueError' in str(exc):unavailable='AccountOverdueError，模型不可用'
                    raise
                finally:jobs._uncharge(token)
            parent=scope.get('reread_snapshot') or scope.get('origin_snapshot')
            if scope.get('origin_snapshot'):
                base=library.load_snapshot(parent)
                plan=source_plan(base)
                checkpoint['plan']=plan
                progress('追踪原始信源')
                bundle=followup.run(base,plan,scope,search_id,call,progress,lambda:row['budget_limit']-_spent(search_id))
                meta=dict(extraction=bundle['followup'].get('extraction',dict(hits=0,misses=0)))
            elif scope.get('reread_snapshot'):
                base=library.load_snapshot(scope['reread_snapshot'])
                docs=[dict(d) for d in base['versions'] if d.get('body_state')=='正文']
                plan=dict(topic=row['q'],queries=base['queries'],known=[f['proposition'] for f in base['facts']])
                meta=dict(extraction=atoms.extract(docs,plan,call,progress))
                progress('核对全文新增候选')
                bundle=reading.reconcile(base,docs,scope,call)
                reading.focus(base,bundle,call)
                bundle['failures'].extend(meta['extraction']['errors'])
                checkpoint['plan']=plan
            elif scope.get('materials'):
                records=scope['materials']
                meta=dict(requests=0,quotas={})
            else:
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
            if not parent:bundle=relate.analyze(records,scope)
            if 'extraction' in meta and not parent:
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
                if scope.get('followup',True) and row['budget_limit']:
                    def remaining():
                        return row['budget_limit']-_spent(search_id)
                    if remaining()>=3 and followup.inspect(bundle,scope):
                        first=library.save_bundle(search_id,bundle,True,int((time.perf_counter()-float(started))*1000),
                                                  meta['extraction']['hits'],meta['extraction']['misses'],_spent(search_id))
                        jobs.query("UPDATE searches SET result=? WHERE search_id=? AND state='running'",
                                   (json.dumps(dict(snapshot_id=first)),search_id))
                    bundle=followup.run(bundle,planned,scope,search_id,call,progress,remaining)
                    supplement=bundle['followup'].get('extraction',{})
                    for k in ('hits','misses'):meta['extraction'][k]+=supplement.get(k,0)
                import factlens.search.sourcehunt as sourcehunt
                bundle=sourcehunt.reviewed(bundle,bundle,planned)
            progress('核对语义与前文依据')
            context.refine(bundle)
            checkpoint=dict(plan=checkpoint.get('plan') or steps.plan(scope),bundle=bundle,channel=meta,started=started,cached=[])
            _touch(search_id,'提取',checkpoint)
        bundle=checkpoint['bundle']
        from factlens.search import local_atoms
        checks=local_atoms.structure(bundle)
        bundle['stats'].update(structured=sum(not r['issues'] for r in checks),structure_total=len(checks))
        extraction=checkpoint.get('channel',{}).get('extraction')
        hits=extraction['hits'] if extraction else 0
        misses=extraction['misses'] if extraction else 0
        first=checkpoint.get('first_snapshot')
        for version in ([] if extraction else bundle.get('versions') or []):
            _alive(search_id)
            if version['version_id'] in checkpoint.get('cached',[]):continue
            if any(c.get('extraction')=='local' for c in version.get('atoms',[])):continue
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


def source_plan(base):
    # A reread may have only the query list. Follow its parent to the fixed time window.
    seen=set()
    while base and base['search_id'] not in seen:
        seen.add(base['search_id'])
        rows=jobs.query('SELECT checkpoint,parent_snapshot,scope FROM searches WHERE search_id=?',(base['search_id'],))
        if not rows:break
        row=rows[0]
        plan=json.loads(row['checkpoint'] or '{}').get('plan',{})
        if 'window' in plan and plan.get('languages'):return plan
        if not row['parent_snapshot']:
            scope=json.loads(row['scope'])
            return dict(steps.plan(scope),queries=base['queries'],window=news.window(scope))
        base=library.load_snapshot(row['parent_snapshot'])
    raise ValueError('无法恢复原搜索范围')
