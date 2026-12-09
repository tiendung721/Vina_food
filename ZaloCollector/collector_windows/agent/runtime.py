"""Durable multi-group scheduler. Only the Agent owns progress; PAD executes bounded jobs."""
import json
import re
import time
from datetime import timezone
from pathlib import Path
from uuid import uuid4
from shared.models import RawMessage, Snapshot, group_name, iso
from shared.runtime import RuntimeConfig, RuntimeReport, GroupStatus, PadJob
from .runtime_io import atomic_json, atomic_text
from .deletions import browser_blocks, blocked
from .scheduled import ScheduledRuns

IDLE = 'function ExecuteScript() { return JSON.stringify({job_id:""}); }\n'


def identity(item):
    return 'qid:' + item['qid'] if item.get('qid') else 'frame:' + item['frame_id'] if item.get('frame_id') else None


class Runtime(ScheduledRuns):
    def __init__(self, db, config):
        self.db, self.config = db, config
        self.folder = config.root / 'data/pad_runtime'
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder/'pending').mkdir(exist_ok=True)
        sources = Path(__file__).resolve().parents[1] / 'javascript'
        self.source = '\n'.join((sources/name).read_text(encoding='utf-8') for name in ('core.js','identity_hash.js','managed_driver.js'))
        self.selectors = json.loads((sources/'selectors.json').read_text(encoding='utf-8-sig'))
        self.last_watch = 0
        self.last_pad_at = self.meta('last_pad_at')
        self.running = True
        self.publish_command()

    def meta(self, key, default=None):
        row = self.db.execute('SELECT value FROM runtime_meta WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set_meta(self, key, value):
        self.db.execute('INSERT OR REPLACE INTO runtime_meta VALUES(?,?)', (key,json.dumps(value)))

    def rows(self):
        return [(json.loads(row['spec_json']),json.loads(row['state_json']))
                for row in self.db.execute('SELECT * FROM runtime_groups ORDER BY group_id')]

    def save(self, spec, state):
        self.db.execute('INSERT OR REPLACE INTO runtime_groups VALUES(?,?,?)',
                        (spec['group_id'],json.dumps(spec),json.dumps(state)))

    def apply_config(self, raw):
        cfg = RuntimeConfig.model_validate(raw)
        if cfg.collector_id != self.config.collector_id:
            raise ValueError('COLLECTOR_ID_MISMATCH')
        previous = {s['group_id']:(s,st) for s,st in self.rows()}
        self.db.execute('BEGIN IMMEDIATE')
        try:
            current_ids = set()
            policy_reset_ids = set()
            for item in cfg.groups:
                spec = item.model_dump(mode='json'); gid = spec['group_id']; current_ids.add(gid)
                if spec['tracking_enabled'] and not spec['tracking_session_id']:
                    raise ValueError('TRACKING_SESSION_REQUIRED')
                old, state = previous.get(gid, ({},{}))
                identity_changed=old.get('zalo_group_name')!=spec.get('zalo_group_name') or (
                    old.get('expected_row_id')!=spec.get('expected_row_id') and spec.get('expected_row_id')!=state.get('observed_row_id'))
                reset = not state or identity_changed
                if reset:
                    state = {'phase':'SEARCH','state':'PENDING','verified':False,'next_due':0,
                             'anchor':None,'baseline':False,'possible_gap':False,'last_completed':0}
                    self.db.execute('DELETE FROM runtime_buffer WHERE group_id=?', (gid,))
                elif spec.get('tracking_session_id') and old.get('tracking_session_id')!=spec['tracking_session_id']:
                    self.db.execute('UPDATE runtime_buffer SET session_id=? WHERE group_id=?',
                        (spec['tracking_session_id'],gid))
                if 'initial_history' not in state:
                    receipt=self.meta('history_initialized:'+gid)
                    has_local_data=self.db.execute('SELECT 1 FROM messages WHERE group_id=? LIMIT 1',(gid,)).fetchone() is not None
                    state['initial_history']=not (receipt or spec['has_messages'] or spec['history_initialized'] or has_local_data)
                    if receipt:
                        state['initial_history_count']=receipt.get('count')
                        state['initial_history_reason']=receipt.get('reason')
                    elif not state['initial_history']:
                        self.set_meta('history_initialized:'+gid,{'count':None,'reason':'EXISTING_DATA','completed_at':iso()})
                    elif state.get('baseline'):
                        # Upgrade an empty group from the old new-messages-only policy, without
                        # resetting checkpoints of groups which already contain collected data.
                        state.update(baseline=False,phase='SEARCH',state='STARTING',visit_done=True,next_due=0)
                        self.db.execute('DELETE FROM runtime_buffer WHERE group_id=?',(gid,))
                        policy_reset_ids.add(gid)
                if old.get('verification_request_id')!=spec.get('verification_request_id'):
                    state['verification_done']=None
                if not spec['tracking_enabled'] and old.get('tracking_enabled'):
                    state.update(phase='IDLE',state='PAUSED',run_finished=True)
                elif not spec['tracking_enabled'] and not spec.get('verification_request_id'):
                    state.update(phase='IDLE',state='PAUSED')
                elif spec['tracking_enabled'] and not old.get('tracking_enabled'):
                    state.update(phase='SEARCH',state='WAITING',next_due=0)
                if not spec['tracking_enabled'] and state.get('verified') and state['state'] in ('STARTING','BACKFILLING','TRACKING'):
                    state.update(phase='IDLE',state='VERIFIED')
                self.save(spec,state)
            for gid in previous.keys()-current_ids:
                self.db.execute('DELETE FROM runtime_groups WHERE group_id=?',(gid,))
                self.db.execute('DELETE FROM runtime_buffer WHERE group_id=?',(gid,))
            self.apply_recoveries(cfg.recoveries)
            self.set_meta('config_revision',cfg.revision)
            pending = self.meta('pending')
            if pending and pending.get('recovery_request_id'):
                row=self.db.execute('SELECT state_json FROM runtime_recoveries WHERE request_id=?',(pending['recovery_request_id'],)).fetchone()
                if not row or json.loads(row[0])['state'] not in ('QUEUED','RUNNING'):self.set_meta('pending',None)
            elif pending and pending.get('group_id'):
                current = next((s for s,_ in self.rows() if s['group_id']==pending['group_id']),None)
                if not current or current['revision'] != pending['revision'] or pending['group_id'] in policy_reset_ids:
                    self.set_meta('pending',None)
            self.db.commit()
        except BaseException:
            self.db.rollback(); raise
        self.publish_command()

    def publish_command(self):
        job = self.meta('pending')
        batch=self.meta('batch') or {}
        if not job:
            if batch.get('state')=='RUNNING':
                atomic_text(self.folder/'current.js',IDLE);return
            atomic_text(self.folder/'current.js','function ExecuteScript() { return JSON.stringify({job_id:"STOP",batch_id:typeof padBatchId!=="undefined"?padBatchId:'+json.dumps(batch.get('batch_id',''))+'}); }\n'); return
        job['deletion_version']=self.meta('deletions_version','')
        if job['operation']=='scan':job['config']['blocked_identities']=browser_blocks(self.db,job['group_id'],job.get('recovery_request_id'))
        context = json.dumps(job,ensure_ascii=True)
        selectors = json.dumps(self.selectors,ensure_ascii=True)
        guard=('if(typeof padBatchId==="undefined")return JSON.stringify({job_id:'+json.dumps(job['job_id'])+',data:{ok:false,code:"PAD_FLOW_UPDATE_REQUIRED"}});\n'
            +'if(padBatchId!=='+json.dumps(batch.get('batch_id',''))+')return JSON.stringify({job_id:"STOP",batch_id:padBatchId});\n')
        text = ('function ExecuteScript() {\n'+guard+self.source+'\nconst job='+context+';\n'
                'const result=runManagedJob(document,window,job,'+selectors+');\n'
                'return JSON.stringify({job_id:job.job_id,recovery_request_id:job.recovery_request_id,data:result});\n}\n')
        atomic_text(self.folder/'current.js',text)

    def fail(self, state, code, now):
        state.update(state='ERROR',last_error_code=code,next_due=now+self.config.schedule_seconds,phase='SEARCH',tries=0,run_finished=True,visit_done=True)

    def accept(self, response, now=None):
        now = time.time() if now is None else now
        if not isinstance(response,dict): raise ValueError('INVALID_PAD_RESULT')
        if response.get('job_id')=='STOP':
            batch=self.meta('batch')
            if batch and response.get('batch_id')==batch['batch_id'] and batch['state']=='CLOSING':
                self.set_meta('batch',None);self.set_meta('pending',None);self.publish_command();return True
            return False
        job = self.meta('pending')
        if not job or response.get('job_id') != job['job_id'] or now>job['deadline']:
            return False
        data = response.get('data')
        if not isinstance(data,dict):
            raise ValueError('INVALID_PAD_RESULT')
        self.db.execute('BEGIN IMMEDIATE')
        try:
            self.set_meta('pending',None)
            self.last_pad_at = iso(); self.set_meta('last_pad_at',self.last_pad_at)
            batch=self.meta('batch')
            if batch:
                batch['pad_started']=True;self.set_meta('batch',batch);self.set_meta('launcher_error',None)
            if job.get('recovery_request_id'):
                row=self.db.execute('SELECT * FROM runtime_recoveries WHERE request_id=?',(job['recovery_request_id'],)).fetchone()
                if row:
                    spec,state=json.loads(row['spec_json']),json.loads(row['state_json'])
                    self.advance_recovery(spec,state,job,data,now);self.save_recovery(spec,state)
            elif job['operation']=='watch':
                changes = set(data.get('changed_group_ids',[])) if data.get('ok') else set()
                for spec,state in self.rows():
                    if spec['tracking_enabled'] and spec['group_id'] in changes and state['state']!='ERROR':
                        state['next_due']=min(state.get('next_due',now),now); self.save(spec,state)
                self.set_meta('watch_error',None if data.get('ok') else data.get('code','DOM_CHANGED'))
            else:
                row = self.db.execute('SELECT * FROM runtime_groups WHERE group_id=?',(job['group_id'],)).fetchone()
                if row:
                    spec,state = json.loads(row['spec_json']),json.loads(row['state_json'])
                    if spec['revision']==job['revision'] and spec.get('tracking_session_id')==job.get('tracking_session_id'):
                        self.advance(spec,state,job,data,now)
                        if state['phase']=='IDLE' or (state.get('baseline') and state.get('visit_done') and state['phase']=='SEARCH' and not state.get('catchup')):
                            state['run_finished']=True
                            state['last_run_new_count']=state.get('run_new_count',0)
                            if spec['tracking_enabled'] and state['state']!='ERROR':state['state']='WAITING'
                        if state.get('run_finished') and not spec['tracking_enabled'] and state['state']!='ERROR':
                            state['verification_done']=spec.get('verification_request_id')
                        self.save(spec,state)
            self.db.commit()
        except BaseException:
            self.db.rollback(); raise
        self.publish_command()
        return True

    def advance(self, spec, state, job, data, now):
        code = data.get('code','DOM_CHANGED')
        if not isinstance(code,str) or not re.fullmatch(r'[A-Z0-9_]{1,100}',code):
            code = 'INVALID_PAD_RESULT'
        if not data.get('ok'):
            state['tries']=state.get('tries',0)+1
            if code in ('GROUP_UNVERIFIED','DOM_CHANGED') and state['tries']<15 and job['operation'] in ('navigate','validate'):
                state['next_due']=now+.4; return
            self.fail(state,code,now); return
        state['last_error_code']=None
        op=job['operation']
        if op=='navigate':
            state['tries']=state.get('tries',0)+1
            if code=='SEARCH_WAIT':
                if state['tries']>=20: self.fail(state,'GROUP_NOT_FOUND',now)
                else: state.update(state='VERIFYING',next_due=now+.4)
                return
            state.update(phase='VALIDATE',state='VERIFYING',next_due=now+.4)
        elif op=='validate':
            row_id=data.get('observed_row_id')
            if not row_id or not re.fullmatch(r'group-item-\S{1,500}',row_id):
                self.fail(state,'GROUP_UNVERIFIED',now); return
            if spec.get('expected_row_id') and row_id!=spec['expected_row_id']:
                self.fail(state,'GROUP_UNVERIFIED',now); return
            if any(other['group_id']!=spec['group_id'] and (
                    other.get('expected_row_id')==row_id or other_state.get('observed_row_id')==row_id)
                    for other,other_state in self.rows()):
                self.fail(state,'GROUP_ALREADY_REGISTERED',now);return
            state.update(verified=True,observed_row_id=row_id,tries=0,verification_done=spec.get('verification_request_id'))
            if not spec.get('tracking_session_id') and spec['tracking_enabled']:
                self.fail(state,'TRACKING_SESSION_REQUIRED',now);return
            if not spec['tracking_enabled']:
                state.update(phase='IDLE',state='VERIFIED',last_completed=now)
            else:
                status='BACKFILLING' if state.get('history_started') and not state['baseline'] else 'STARTING' if not state['baseline'] else 'TRACKING'
                state.update(phase='BOTTOM',state=status,next_due=now)
        elif op in ('bottom','up'):
            state.update(phase='SCAN',next_due=now+(.8 if state.get('history_started') and not state['baseline'] else .4))
            if op=='bottom':
                state.update(visit_first=True,visit_pages=0)
                if state.get('history_started') and not state['baseline']:
                    state['history_restoring']=bool(state.get('history_previous_ids'))
            if op=='up':
                state['scrolls']=state.get('scrolls',0)+1
                state['history_at_top']=bool(data.get('at_top'))
        elif op=='scan':
            self.scan(spec,state,data,now)

    def scan(self, spec, state, data, now):
        if not data.get('group_verified') or group_name(data.get('group_name',''))!=group_name(spec['zalo_group_name']):
            self.fail(state,'GROUP_UNVERIFIED',now); return
        raws = [RawMessage.model_validate(x).model_dump(mode='json') for x in data.get('messages',[])]
        if len(raws)>500: raise ValueError('INVALID_PAD_RESULT')
        raws=[x for x in raws if not blocked(self.db,spec['group_id'],x,spec.get('tracking_session_id'),raw=True,source_key=spec.get('source_key'))]
        ids = data.get('visible_identities')
        if not isinstance(ids,list) or len(ids)>10000 or any(not isinstance(x,str) or len(x)>4608 for x in ids):
            raise ValueError('INVALID_PAD_RESULT')
        if any(identity(item) not in ids for item in raws): raise ValueError('INVALID_PAD_RESULT')
        observed = data['collected_at']
        # Validate observation time and diagnostics through the existing contract.
        Snapshot.model_validate(dict(schema_version=1,collector_id=self.config.collector_id,run_id='validation',sequence=0,
            group_id=spec['group_id'],group_name=data['group_name'],group_verified=True,scan_mode='poll',
            collected_at=observed,messages=raws,diagnostics=data['diagnostics']))
        state['last_read_at']=observed
        if state['baseline']:
            self.db.execute('INSERT OR IGNORE INTO runtime_sessions(session_id,group_id,group_name,started_at,source_key) VALUES(?,?,?,?,?)',
                (spec['tracking_session_id'],spec['group_id'],spec['zalo_group_name'],observed,spec.get('source_key')))
        if not state['baseline']:
            if not state.get('history_started'):
                if not ((data['diagnostics']['frame_count']>0 and ids and data.get('boundary_complete')) or
                        (data['diagnostics']['frame_count']==0 and data.get('empty_verified'))):
                    self.fail(state,'BASELINE_UNVERIFIED',now); return
                state['effective_started_at']=observed
                self.db.execute('INSERT OR IGNORE INTO runtime_sessions(session_id,group_id,group_name,started_at,source_key) VALUES(?,?,?,?,?)',
                    (spec['tracking_session_id'],spec['group_id'],spec['zalo_group_name'],observed,spec.get('source_key')))
                if state.get('initial_history'):
                    state.update(history_started=True,history_frontier=ids[-1] if ids else None,
                                 history_keys=[],history_previous_ids=[],history_unchanged=0,scrolls=0,
                                 initial_history_count=0,state='BACKFILLING')
                else:
                    state.update(baseline=True,anchor=ids[-1] if ids else None,
                                 state='TRACKING',phase='SEARCH',last_scan_at=observed,last_completed=now,
                                 next_due=now+self.config.poll_seconds,scrolls=0,visit_done=True)
                    return
            self.scan_initial_history(spec,state,data,raws,ids,now)
            return
        anchor=state['anchor']; hit=anchor is None or anchor in ids
        if state.pop('visit_first',False):
            state['frontier']=ids[-1] if ids else anchor
        index=ids.index(anchor) if anchor in ids else -1
        eligible={value for i,value in enumerate(ids) if i>index} if hit else set(ids)
        for item in raws:
            key=identity(item)
            if key in eligible:
                existing=self.db.execute('SELECT raw_json FROM runtime_buffer WHERE group_id=? AND session_id=? AND identity=?',
                    (spec['group_id'],spec['tracking_session_id'],key)).fetchone()
                if existing and json.loads(existing[0])['content_raw']!=item['content_raw']:
                    self.fail(state,'CONTENT_CHANGED',now); return
                self.db.execute('INSERT OR IGNORE INTO runtime_buffer VALUES(?,?,?,?,?)',
                    (spec['group_id'],spec['tracking_session_id'],key,observed,json.dumps(item)))
        if hit:
            self.flush(spec,state)
            state.update(anchor=state['frontier'],phase='SEARCH',state='TRACKING',catchup=False,
                         possible_gap=False,last_scan_at=observed,last_completed=now,
                         next_due=now+self.config.poll_seconds,scrolls=0,unchanged=0)
            state.update(visit_done=True,resume_cursor=None)
        else:
            signature=ids[0] if ids else None
            state['unchanged']=state.get('unchanged',0)+1 if state.get('oldest')==signature else 0
            state.update(catchup=True,possible_gap=True,oldest=signature,phase='UP',next_due=now)
            # A visit reads at most three new pages. On return, replay visible pages to the saved
            # identity (never assume a scroll offset survives switching chats), then continue.
            restoring=state.get('resume_cursor') and state['resume_cursor'] not in ids
            if not restoring:
                state['resume_cursor']=None
                state['visit_pages']=state.get('visit_pages',0)+1
            if state.get('visit_pages',0)>=3:
                state.update(resume_cursor=signature,phase='SEARCH',next_due=now+.2,visit_done=True)
            if state.get('scrolls',0)>=self.config.catchup_max_scrolls or state['unchanged']>=2:
                self.fail(state,'CHECKPOINT_NOT_REACHED',now)

    def scan_initial_history(self, spec, state, data, raws, ids, now):
        target=self.config.history_target
        previous=state['history_previous_ids']
        old_keys=state['history_keys']
        if not ids:
            self.finish_initial_history(spec,state,data,now,'HISTORY_EXHAUSTED',False)
            return
        eligible=set(ids)
        if previous:
            previous_ids=set(previous)
            overlaps=[i for i,key in enumerate(ids) if key in previous_ids]
            if not overlaps:
                if not state.get('history_restoring'):
                    self.finish_initial_history(spec,state,data,now,'HISTORY_DISCONTINUITY',True)
                    return
                signature=ids[0]
                state['history_unchanged']=state.get('history_unchanged',0)+1 if state.get('history_seek_oldest')==signature else 0
                state.update(history_seek_oldest=signature,phase='UP',next_due=now,state='BACKFILLING')
                if state['history_unchanged']>=2 or state.get('scrolls',0)>=self.config.history_max_scrolls:
                    self.finish_initial_history(spec,state,data,now,'HISTORY_RESTORE_LIMIT',True)
                return
            state['history_restoring']=False
            eligible=set(ids[:min(overlaps)])
        known=set(old_keys)
        older=[]
        for item in raws:
            key=identity(item)
            if key in eligible and key not in known:
                older.append(key);known.add(key)
        selected=(older+old_keys)[-target:]
        selected_set=set(selected)
        for item in raws:
            key=identity(item)
            if key not in selected_set: continue
            existing=self.db.execute('SELECT raw_json FROM runtime_buffer WHERE group_id=? AND session_id=? AND identity=?',
                (spec['group_id'],spec['tracking_session_id'],key)).fetchone()
            if existing and json.loads(existing[0])['content_raw']!=item['content_raw']:
                self.fail(state,'CONTENT_CHANGED',now);return
            self.db.execute('INSERT OR IGNORE INTO runtime_buffer VALUES(?,?,?,?,?)',
                (spec['group_id'],spec['tracking_session_id'],key,data['collected_at'],json.dumps(item)))
        if selected:
            marks=','.join('?' for _ in selected)
            self.db.execute('DELETE FROM runtime_buffer WHERE group_id=? AND session_id=? AND identity NOT IN ('+marks+')',
                (spec['group_id'],spec['tracking_session_id'],*selected))
        state['history_unchanged']=state.get('history_unchanged',0)+1 if ids==previous else 0
        state.update(history_keys=selected,history_previous_ids=ids,initial_history_count=len(selected),state='BACKFILLING')
        if len(selected)>=target:
            self.finish_initial_history(spec,state,data,now,'TARGET_REACHED',False)
        elif state.get('history_unchanged',0)>=2:
            at_top=state.get('history_at_top',False)
            self.finish_initial_history(spec,state,data,now,'HISTORY_EXHAUSTED' if at_top else 'NO_MORE_VISIBLE_TEXT',not at_top)
        elif state.get('scrolls',0)>=self.config.history_max_scrolls:
            self.finish_initial_history(spec,state,data,now,'SCROLL_LIMIT',True)
        else:
            state.update(phase='UP',next_due=now)
            state['visit_pages']=state.get('visit_pages',0)+1
            if state['visit_pages']>=3:
                state.update(phase='SEARCH',next_due=now+.2,visit_done=True)

    def finish_initial_history(self, spec, state, data, now, reason, gap):
        count=len(state['history_keys'])
        state['possible_gap']=gap
        self.flush(spec,state,scan_mode='initial_backfill')
        self.set_meta('history_initialized:'+spec['group_id'],
                      {'count':count,'reason':reason,'completed_at':data['collected_at']})
        state.update(baseline=True,initial_history=False,anchor=state['history_frontier'],state='TRACKING',phase='SEARCH',
                     initial_history_count=count,initial_history_reason=reason,last_scan_at=data['collected_at'],
                     last_completed=now,next_due=now,visit_done=True,scrolls=0,catchup=False,resume_cursor=None)
        for key in ('history_keys','history_previous_ids','history_restoring','history_seek_oldest','history_unchanged','history_at_top'):
            state.pop(key,None)

    def flush(self, spec, state, scan_mode=None):
        rows=self.db.execute('SELECT observed_at,raw_json FROM runtime_buffer WHERE group_id=? AND session_id=? ORDER BY observed_at,identity',
                            (spec['group_id'],spec['tracking_session_id'])).fetchall()
        # Persist publications in the same transaction as the checkpoint, before touching spool files.
        from itertools import groupby
        for observed, observed_rows in groupby(rows,key=lambda row:row['observed_at']):
            observed_rows=list(observed_rows)
            for offset in range(0,len(observed_rows),100):
                chunk=observed_rows[offset:offset+100]; run='managed_'+uuid4().hex
                snap=Snapshot(schema_version=1,collector_id=self.config.collector_id,run_id=run,sequence=1,
                    group_id=spec['group_id'],group_name=spec['zalo_group_name'],group_verified=True,
                    tracking_session_id=spec['tracking_session_id'],config_revision=spec['revision'],
                    scan_mode=scan_mode or ('catchup' if state.get('catchup') else 'poll'),collected_at=observed,
                    messages=[json.loads(row['raw_json']) for row in chunk],
                    diagnostics={'frame_count':len(chunk),'text_count':len(chunk),'skipped_non_text':0,
                                 'possible_gap':bool(state.get('possible_gap')) if scan_mode=='initial_backfill' else False})
                fid=f'{self.config.collector_id}:{run}:1'
                self.db.execute('INSERT INTO runtime_exports VALUES(?,?)',(fid,snap.model_dump_json()))
        state['run_new_count']=state.get('run_new_count',0)+len(rows)
        self.db.execute('DELETE FROM runtime_buffer WHERE group_id=? AND session_id=?',(spec['group_id'],spec['tracking_session_id']))

    def export_spool(self):
        for row in self.db.execute('SELECT * FROM runtime_exports').fetchall():
            if self.db.execute('SELECT 1 FROM spool_files WHERE file_id=?',(row['file_id'],)).fetchone():
                self.db.execute('DELETE FROM runtime_exports WHERE file_id=?',(row['file_id'],)); continue
            snap=json.loads(row['snapshot_json'])
            path=self.config.root/'data/spool'/f"scan_{snap['run_id']}_{snap['sequence']:06d}.json"
            if not path.exists(): atomic_text(path,row['snapshot_json'])

    def tick(self, now=None):
        now=time.time() if now is None else now
        result_path=self.folder/'result.json'
        if result_path.exists():
            processing=self.folder/'result.processing'
            result_path.replace(processing)
            try:
                if processing.stat().st_size>16*1024*1024: raise ValueError('INVALID_PAD_RESULT')
                result=json.loads(processing.read_text(encoding='utf-8-sig'))
                self.accept(result,now)
                processing.unlink(missing_ok=True)
            except (ValueError,KeyError,TypeError):
                # Keep malformed input for diagnosis without exposing conversation text in logs.
                target=self.config.root/'data/quarantine'/('pad_result_'+uuid4().hex+'.json')
                processing.replace(target)
                self.db.execute('INSERT INTO diagnostic_items(reason,raw_ref,created_at) VALUES(?,?,?)',
                                ('INVALID_PAD_RESULT',str(target),iso()))
                pending=self.meta('pending')
                if pending: pending['deadline']=0; self.set_meta('pending',pending)
        pending=self.meta('pending')
        if pending and now>=pending['deadline']:
            if pending.get('recovery_request_id'):
                row=self.db.execute('SELECT * FROM runtime_recoveries WHERE request_id=?',(pending['recovery_request_id'],)).fetchone()
                if row:
                    spec,state=json.loads(row['spec_json']),json.loads(row['state_json'])
                    state.update(state='ERROR',last_error_code='PAD_JOB_TIMEOUT');self.save_recovery(spec,state)
            elif pending.get('group_id'):
                row=self.db.execute('SELECT * FROM runtime_groups WHERE group_id=?',(pending['group_id'],)).fetchone()
                if row:
                    spec,state=json.loads(row['spec_json']),json.loads(row['state_json'])
                    self.fail(state,'PAD_JOB_TIMEOUT',now); self.save(spec,state)
            self.set_meta('pending',None); self.publish_command(); pending=None
        self.export_spool()
        if pending: return
        self.db.execute('BEGIN IMMEDIATE')
        try:
            self.schedule(now);self.db.commit()
        except BaseException:
            self.db.rollback();raise

    def report(self, now=None):
        now=time.time() if now is None else now
        from datetime import datetime
        batch=self.meta('batch')
        pad_state='STOPPED' if not self.running else 'WAITING' if not batch else 'RUNNING'
        if self.meta('launcher_error'):pad_state='ERROR'
        next_run=self.meta('next_run_at')
        next_at=iso(datetime.fromtimestamp(next_run,timezone.utc)) if next_run else None
        reports=[]
        pending={row['group_id']:row for row in self.db.execute("""SELECT m.group_id,count(*) AS count,
            min(coalesce(json_extract(m.payload_json,'$.last_collected_at'),json_extract(m.payload_json,'$.collected_at'))) AS oldest
            FROM messages m JOIN outbox o USING(event_id) WHERE o.status IN ('PENDING','SENDING','RETRY') GROUP BY m.group_id""")}
        for spec,state in self.rows():
            lag=max(0,now-state['last_completed']) if spec['tracking_enabled'] and state.get('last_completed') else None
            queued=pending.get(spec['group_id'])
            queue_age=max(0,now-datetime.fromisoformat(queued['oldest'].replace('Z','+00:00')).timestamp()) if queued else None
            if queue_age is not None: lag=max(lag or 0,queue_age)
            reports.append(GroupStatus(group_id=spec['group_id'],revision=spec['revision'],
                tracking_session_id=spec.get('tracking_session_id'),verification_request_id=spec.get('verification_request_id'),
                state=state['state'],verified=state.get('verified',False),observed_row_id=state.get('observed_row_id'),
                effective_started_at=state.get('effective_started_at'),last_scan_at=state.get('last_scan_at'),
                last_error_code=state.get('last_error_code'),possible_gap=state.get('possible_gap',False),lag_seconds=lag,
                outbox_pending=queued['count'] if queued else 0,oldest_pending_seconds=queue_age,
                initial_history_count=state.get('initial_history_count'),initial_history_target=self.config.history_target,
                initial_history_reason=state.get('initial_history_reason'),next_run_at=next_at if spec['tracking_enabled'] else None,
                last_run_new_count=state.get('last_run_new_count',0)))
        # Report batches avoid imposing a group count limit through request size.
        return [RuntimeReport(collector_id=self.config.collector_id,config_revision=self.meta('config_revision',''),
            pad_state=pad_state,last_pad_at=self.last_pad_at,groups=reports[i:i+200],next_run_at=next_at,
            schedule_seconds=self.config.schedule_seconds,launcher_error=self.meta('launcher_error'),
            recoveries=[dict(request_id=s['request_id'],state=st['state'],found_ids=st.get('found_ids',[]),
                last_error_code=st.get('last_error_code')) for s,st in self.recovery_rows()][i:i+200]).model_dump(mode='json')
            for i in range(0,max(1,len(reports),len(self.recovery_rows())),200)]

    def stop(self):
        self.running=False
        self.set_meta('pending',None)
        batch=self.meta('batch')
        if batch:
            batch.update(state='CLOSING',closed_at=time.time());self.set_meta('batch',batch)
        self.publish_command()
