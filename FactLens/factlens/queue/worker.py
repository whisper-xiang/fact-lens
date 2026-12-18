"""Separate research worker. Review reruns never search, and unknown charges are not resent."""
from datetime import datetime,timedelta
import json,threading,time,uuid
import factlens.model.ark as ark
import factlens.queue.jobs as jobs
import factlens.research.report as report

_stop=False

def event(run_id,kind,detail):
    def tx(db):
        seq=db.execute('SELECT COALESCE(MAX(seq),0)+1 AS n FROM events WHERE run_id=?',(run_id,)).fetchone()['n']
        db.execute('INSERT INTO events(run_id,seq,kind,detail,created) VALUES (?,?,?,?,?)',
                   (run_id,seq,kind,str(detail)[:200],jobs.now()))
    jobs.transaction(tx)

def acquire_slot(owner):
    def tx(db):
        row=db.execute('SELECT owner,heartbeat FROM worker_slot WHERE id=1').fetchone()
        cutoff=(datetime.now().astimezone()-timedelta(seconds=3)).isoformat(timespec='seconds')
        if row and row['owner']!=owner and row['heartbeat'] and row['heartbeat']>cutoff:return False
        db.execute('''INSERT INTO worker_slot(id,owner,heartbeat) VALUES (1,?,?)
                      ON CONFLICT(id) DO UPDATE SET owner=excluded.owner, heartbeat=excluded.heartbeat''',
                   (owner,jobs.now()))
        return True
    return jobs.transaction(tx)

def renew_slot(owner):
    jobs.query('UPDATE worker_slot SET heartbeat=? WHERE id=1 AND owner=?',(jobs.now(),owner))

def recover(owner='recover'):
    expired=jobs.query("""SELECT step_id,run_id FROM steps
                          WHERE status='running' AND (lease_until IS NULL OR lease_until < ?)""",(jobs.now(),))
    for step in expired:
        attempts=jobs.query('SELECT status,response FROM attempts WHERE step_id=?',(step['step_id'],))
        if any(a['status']=='reserved' and not a['response'] for a in attempts):
            jobs.query("UPDATE steps SET status='unknown',lease_until=NULL WHERE step_id=? AND status='running'",(step['step_id'],))
            linked=jobs.query('SELECT legacy_id FROM runs WHERE run_id=?',(step['run_id'],))
            if linked:
                jobs.query("""UPDATE research SET state='partial',stage='结果未知，未自动重发审稿请求'
                              WHERE id=? AND state='running'""",(linked[0]['legacy_id'],))
                jobs.query("UPDATE runs SET status='partial' WHERE run_id=? AND status!='succeeded'",(step['run_id'],))
            event(step['run_id'],'unknown','结果未知，未自动重发')
        elif not attempts:
            jobs.query("""UPDATE steps SET status='queued',owner=NULL,lease_until=NULL
                          WHERE step_id=? AND status='running'""",(step['step_id'],))
    jobs.query("""UPDATE steps SET status='skipped' WHERE status='queued' AND run_id IN (
                    SELECT r.run_id FROM runs r JOIN research a ON a.id=r.legacy_id
                    WHERE a.state NOT IN ('running'))""")

def claim(step_id,owner):
    def tx(db):
        row=db.execute('''UPDATE steps SET status='running',owner=?,lease_until=?,attempt=attempt+1
                          WHERE step_id=? AND status IN ('queued','running')
                          AND (lease_until IS NULL OR lease_until<=? OR owner=?)
                          RETURNING step_id,run_id,stage,attempt''',
                       (owner,jobs.later(120),step_id,jobs.now(),owner)).fetchone()
        return dict(row) if row else None
    return jobs.transaction(tx)

def ensure_step(run_id,stage):
    rows=jobs.query('SELECT * FROM steps WHERE run_id=? AND chapter_id=? AND stage=? AND revision=1',(run_id,'all',stage))
    if rows:return rows[0]
    step_id=uuid.uuid4().hex
    jobs.query('''INSERT INTO steps(step_id,run_id,chapter_id,stage,revision,status,attempt)
                  VALUES (?,?,?,?,?,?,0)''',(step_id,run_id,'all',stage,1,'queued'))
    return jobs.query('SELECT * FROM steps WHERE step_id=?',(step_id,))[0]

def replay_for(step_id):
    rows=jobs.query('SELECT request_hash,response,status FROM attempts WHERE step_id=?',(step_id,))
    if not rows:return None
    if any(r['status']=='reserved' and not r['response'] for r in rows):return 'unknown'
    found={}
    for row in rows:
        text=row['response'] or ''
        if not text:continue
        try:found[row['request_hash']]=json.loads(text[text.index('{'):text.rindex('}')+1])
        except Exception:return 'format'
    return found or None

def invoke(claimed,work,state,replay):
    reserved=set();responded=set();lock=threading.Lock()
    step_id=claimed['step_id'];run_id=claimed['run_id'];attempt=claimed['attempt']
    def on_reserved(info):
        def tx(db):
            row=db.execute('SELECT budget_limit,budget_used FROM runs WHERE run_id=?',(run_id,)).fetchone()
            if row['budget_used']>=row['budget_limit']:raise ark.Failure('已达复审请求上限')
            db.execute('UPDATE runs SET budget_used=budget_used+1 WHERE run_id=?',(run_id,))
            db.execute('''INSERT INTO attempts(step_id,attempt,request_hash,model,status)
                          VALUES (?,?,?,?,?)''',
                       (step_id,attempt,info['request_hash'],info.get('model') or '','reserved'))
        jobs.transaction(tx)
        with lock:reserved.add(info['request_hash'])
    def on_response(info):
        jobs.query('''UPDATE attempts SET status=?,provider_request_id=?,usage=?,error_type=?,elapsed_ms=?,response=?
                      WHERE step_id=? AND request_hash=?''',
                   (info.get('status') or 'ok',info.get('provider_request_id') or '',
                    json.dumps(info.get('usage') or {},ensure_ascii=False),info.get('error_type') or '',
                    info.get('elapsed_ms') or 0,info.get('response') or '',step_id,info['request_hash']))
        with lock:responded.add(info['request_hash'])
    token=ark.use(ark.Hooks(step=claimed['stage'],replay=replay,on_reserved=on_reserved,on_response=on_response))
    try:work()
    finally:ark.reset(token)
    missing=reserved-responded
    if missing:
        jobs.query("""UPDATE steps SET status='unknown',lease_until=NULL
                      WHERE step_id=? AND attempt=? AND status='running'""",(step_id,attempt))
        return 'unknown'
    checkpoint=json.dumps(state,ensure_ascii=False)
    updated=jobs.query("""UPDATE steps SET status='succeeded',checkpoint=?,lease_until=NULL
                          WHERE step_id=? AND attempt=? AND status='running' RETURNING step_id""",
                       (checkpoint,step_id,attempt))
    if not updated:return 'lost'
    return 'ok'

def halt(run,stage):
    jobs.query("UPDATE runs SET status='partial' WHERE run_id=? AND status NOT IN ('succeeded','cancelled')",(run['run_id'],))
    jobs.query("UPDATE research SET state='partial',stage=? WHERE id=? AND state='running'",(stage,run['legacy_id']))
    event(run['run_id'],'partial',stage)

def execute_run(run_id,owner='worker'):
    recover(owner)
    rows=jobs.query('SELECT * FROM runs WHERE run_id=?',(run_id,))
    if not rows:return 'missing'
    run=rows[0]
    legacy=jobs.query('SELECT id,state FROM research WHERE id=?',(run['legacy_id'],))
    if not legacy or legacy[0]['state']!='running':
        jobs.query("UPDATE steps SET status='skipped' WHERE run_id=? AND status='queued'",(run_id,))
        return 'stopped'
    parent=jobs.query('SELECT result,snapshot FROM research WHERE id=?',(run['parent_run_id'],))
    saved=jobs.load_saved(parent[0]) if parent else None
    if not saved:return 'unavailable'
    saved=json.loads(json.dumps(saved))
    child=jobs.query('SELECT snapshot FROM research WHERE id=?',(run['legacy_id'],))
    if child and child[0]['snapshot']:
        try:extra=json.loads(child[0]['snapshot'])
        except Exception:extra=None
        if isinstance(extra,dict) and isinstance(extra.get('reviewParagraphs'),list):
            saved['reviewParagraphs']=list(extra['reviewParagraphs'])
    def running():
        fresh=jobs.query('SELECT state FROM research WHERE id=?',(run['legacy_id'],))
        return bool(fresh) and fresh[0]['state']=='running'
    if not running():return 'cancelled'
    jobs.query("UPDATE runs SET status='running' WHERE run_id=? AND status NOT IN ('cancelled','succeeded')",(run_id,))
    state=None
    repair=run['basis']=='补缺'
    stages=[f'{kind}:{i}' for i in report.missing_chapters(saved) for kind in ('facts','draft')] if repair else []
    for stage in stages+['reader','verify','appendix']:
        if not running():
            jobs.query("UPDATE steps SET status='skipped' WHERE run_id=? AND status='queued'",(run_id,))
            return 'cancelled'
        step=ensure_step(run_id,stage)
        if step['status']=='succeeded' and step.get('checkpoint'):
            state=json.loads(step['checkpoint'])
            continue
        if step['status'] in ('unknown','failed','skipped'):
            halt(run,'结果未知，未自动重发审稿请求' if step['status']=='unknown' else '复审已停止')
            return step['status']
        replay=replay_for(step['step_id'])
        if replay=='unknown':
            jobs.query("UPDATE steps SET status='unknown',lease_until=NULL WHERE step_id=?",(step['step_id'],))
            halt(run,'结果未知，未自动重发审稿请求')
            return 'unknown'
        if replay=='format':
            jobs.query("UPDATE steps SET status='failed',lease_until=NULL WHERE step_id=?",(step['step_id'],))
            halt(run,'审稿响应无法在本地重新解析')
            return 'failed'
        claimed=claim(step['step_id'],owner)
        if not claimed:return 'busy'
        if state is None:state=report.prepare_repair(saved) if repair else report.prepare_review(saved)
        def work(stage=stage):
            notify=lambda text:jobs.mark(run['legacy_id'],text)
            if ':' in stage:report.repair_stage(state,stage,notify)
            elif stage=='reader':report.read_through(state,notify)
            elif stage=='verify':report.verify(state,notify)
            else:report.appendices(state,notify)
        try:
            status=invoke(claimed,work,state,None if not isinstance(replay,dict) else replay)
        except Exception:
            if not running():return 'cancelled'
            unknown=replay_for(claimed['step_id'])=='unknown'
            jobs.query("UPDATE steps SET status=?,lease_until=NULL WHERE step_id=?",('unknown' if unknown else 'failed',claimed['step_id']))
            halt(run,'请求状态未知，未自动重发' if unknown else '步骤失败，原报告已保留 · '+stage)
            return 'unknown' if unknown else 'failed'
        if not running():return 'cancelled'
        if status=='unknown':
            halt(run,'结果未知，未自动重发审稿请求')
            return 'unknown'
        if status!='ok':
            halt(run,'复审未能写回结果')
            return status
        if stage=='reader' and not (state.get('readerCheck') or {}).get('completed') and not replay:
            sent=jobs.query("SELECT 1 FROM attempts WHERE step_id=? AND response IS NOT NULL AND response!=''",(claimed['step_id'],))
            if not sent:
                jobs.query("UPDATE steps SET status='failed' WHERE step_id=?",(claimed['step_id'],))
                halt(run,'全文读者审稿未发出，未继续核查')
                return 'failed'
        event(run_id,stage,'完成')
    if state.get('reviewBasis')=='成稿':
        note='基于成稿复审，未恢复原草稿'
        if note not in state['notes']:state['notes'].append(note)
    state['time']=jobs.now()
    state['revisionDiff']=report.revision_diff(saved,state)
    state['parentId']=run['parent_run_id']
    state['reviewBasis']=run['basis']
    jobs.save(run['legacy_id'],state)
    jobs.query("UPDATE runs SET status='succeeded' WHERE run_id=?",(run_id,))
    event(run_id,'succeeded','复审完成')
    return 'ok'

def execute_available(owner):
    recover(owner)
    rows=jobs.query("""SELECT s.run_id FROM steps s
                       JOIN runs r ON r.run_id=s.run_id
                       JOIN research a ON a.id=r.legacy_id
                       WHERE s.status='queued' AND a.state='running'
                       ORDER BY CASE s.stage WHEN 'reader' THEN 1 WHEN 'verify' THEN 2 ELSE 3 END
                       LIMIT 1""")
    if not rows:return False
    execute_run(rows[0]['run_id'],owner)
    return True

def claim_dispatch(owner):
    """Take one research that has not started. An expired lease is left for the user to resume."""
    if jobs.paused():return None
    def tx(db):
        row=db.execute('SELECT id,kind,payload FROM dispatch WHERE owner IS NULL ORDER BY rowid LIMIT 1').fetchone()
        if not row:return None
        if row['kind']=='fact_search':
            live=db.execute("SELECT q FROM searches WHERE search_id=? AND state='running'",(row['id'],)).fetchone()
        else:
            live=db.execute("SELECT q FROM research WHERE id=? AND state='running'",(row['id'],)).fetchone()
        if not live:
            db.execute('DELETE FROM dispatch WHERE id=?',(row['id'],))
            return None
        changed=db.execute("""UPDATE dispatch SET owner=?,lease_until=?
                              WHERE id=? AND owner IS NULL RETURNING id""",
                           (owner,jobs.later(120),row['id'])).fetchone()
        if not changed:return None
        item=dict(row)
        item['q']=live['q']
        return item
    return jobs.transaction(tx)

def run_claimed(item,owner):
    stop=threading.Event()
    def renew():
        while not stop.wait(3):
            jobs.query('UPDATE dispatch SET lease_until=? WHERE id=? AND owner=?',(jobs.later(120),item['id'],owner))
    threading.Thread(target=renew,daemon=True).start()
    try:
        import factlens.http.app as gateway
        payload=json.loads(item['payload'] or '{}')
        if item['kind']=='fact_search':
            import factlens.search.factsearch as factsearch
            factsearch.execute(item['id'])
        elif item['kind']=='from_snapshot':
            jobs.execute_from_snapshot(item['id'])
        elif item['kind']=='resume':
            jobs._resume(item['id'],gateway.search)
        else:
            jobs.execute(item['id'],item['q'],gateway.search,payload.get('titles'),payload.get('ids'))
    finally:
        stop.set()
        jobs.query('DELETE FROM dispatch WHERE id=? AND owner=?',(item['id'],owner))

def once(owner='worker'):
    item=claim_dispatch(owner)
    if not item:return False
    run_claimed(item,owner)
    return True

def loop(owner):
    import factlens.research.studies as studies
    # During a quick service restart the previous heartbeat can still be fresh.
    if not acquire_slot(owner):
        time.sleep(3.2)
        if not acquire_slot(owner):return
    while not _stop:
        try:
            if execute_available(owner) or once(owner) or studies.once():
                continue
            renew_slot(owner)
            time.sleep(0.4)
        except Exception:
            time.sleep(0.4)

def main():
    """Run reviews and new research. Starting this process does not interrupt a live lease."""
    jobs.init(interrupt=False)
    loop(uuid.uuid4().hex)

if __name__=='__main__':
    main()
