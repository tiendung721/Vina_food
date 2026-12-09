"""Finite PAD rounds, persisted schedules and separately scoped history rereads."""
import json
from uuid import uuid4
from shared.models import RawMessage, Snapshot, group_name
from shared.runtime import PadJob
from shared.deletions import matches
from .runtime_io import atomic_text
from .deletions import blocked


class ScheduledRuns:
    def recovery_rows(self):
        return [(json.loads(r['spec_json']),json.loads(r['state_json']))
            for r in self.db.execute('SELECT * FROM runtime_recoveries ORDER BY request_id')]

    def save_recovery(self, spec, state):
        self.db.execute('INSERT OR REPLACE INTO runtime_recoveries VALUES(?,?,?)',
            (spec['request_id'],json.dumps(spec),json.dumps(state)))

    def apply_recoveries(self, recoveries):
        for value in recoveries:
            spec=value.model_dump(mode='json')
            if not self.db.execute('SELECT 1 FROM runtime_recoveries WHERE request_id=?',(spec['request_id'],)).fetchone():
                self.save_recovery(spec,{'state':'QUEUED','phase':'SEARCH','found_ids':[], 'scrolls':0,'unchanged':0,'next_due':0})
        current={x.request_id for x in recoveries}
        for spec,state in self.recovery_rows():
            if spec['request_id'] not in current and state['state'] in ('QUEUED','RUNNING'):
                state.update(state='ERROR',last_error_code='RECOVERY_CANCELLED')
                self.save_recovery(spec,state)
            elif spec['request_id'] not in current:
                self.db.execute('DELETE FROM runtime_recoveries WHERE request_id=?',(spec['request_id'],))

    def schedule(self, now):
        batch=self.meta('batch')
        if batch and batch['state']=='CLOSING':
            # The old flow carries its original batch ID and cannot execute a later round.
            if now-batch['closed_at']>=self.config.pad_launch_timeout_seconds:
                self.set_meta('launcher_error','PAD_STOP_TIMEOUT')
                self.set_meta('batch',None)
            self.publish_command()
            return
        if batch and now-batch['started_at']>self.config.pad_batch_timeout_seconds:
            for spec,state in self.rows():
                if 'g:'+spec['group_id'] in batch['members'] and not state.get('run_finished'):
                    self.fail(state,'PAD_BATCH_TIMEOUT',now);self.save(spec,state)
            for spec,state in self.recovery_rows():
                if 'r:'+spec['request_id'] in batch['members'] and state['state'] in ('QUEUED','RUNNING'):
                    state.update(state='ERROR',last_error_code='PAD_BATCH_TIMEOUT');self.save_recovery(spec,state)
        if not batch:
            due=self.meta('next_run_at',0)<=now
            groups=[(s,st) for s,st in self.rows() if (s['tracking_enabled'] and due) or
                (not s['tracking_enabled'] and s.get('verification_request_id') and st.get('verification_done')!=s['verification_request_id']
                 and (due or st.get('verification_attempt')!=s['verification_request_id']))]
            recoveries=[(s,st) for s,st in self.recovery_rows() if st['state']=='QUEUED']
            if not groups and not recoveries:
                if due:self.set_meta('next_run_at',now+self.config.schedule_seconds)
                return
            batch={'batch_id':uuid4().hex,'state':'RUNNING','started_at':now,
                'members':['g:'+s['group_id'] for s,_ in groups]+['r:'+s['request_id'] for s,_ in recoveries]}
            self.set_meta('batch',batch)
            atomic_text(self.folder/'batch.id',batch['batch_id'])
            if due:
                next_run=self.meta('next_run_at',now) or now
                while next_run<=now:next_run+=self.config.schedule_seconds
                self.set_meta('next_run_at',next_run)
            for spec,state in groups:
                state.update(run_finished=False,phase='SEARCH',next_due=now,visit_done=True,run_new_count=0)
                state['state']='STARTING' if spec['tracking_enabled'] else 'VERIFYING'
                if not spec['tracking_enabled']:state['verification_attempt']=spec.get('verification_request_id')
                self.save(spec,state)
            for spec,state in recoveries:
                state.update(state='RUNNING',phase='SEARCH',next_due=now)
                self.save_recovery(spec,state)
        ready=[]
        for spec,state in self.rows():
            if 'g:'+spec['group_id'] not in batch['members'] or state.get('run_finished'):continue
            if not spec['tracking_enabled'] and state['phase']=='IDLE':continue
            ready.append(('group',spec,state))
        for spec,state in self.recovery_rows():
            if 'r:'+spec['request_id'] in batch['members'] and state['state'] in ('QUEUED','RUNNING'):
                ready.append(('recovery',spec,state))
        if not ready:
            batch.update(state='CLOSING',closed_at=now);self.set_meta('batch',batch)
            next_run=self.meta('next_run_at',now+self.config.schedule_seconds)
            while next_run<=now:next_run+=self.config.schedule_seconds
            self.set_meta('next_run_at',next_run);self.publish_command();return
        current=self.meta('active_work')
        def key(item):return ('g:'+item[1]['group_id']) if item[0]=='group' else ('r:'+item[1]['request_id'])
        continuing=next((item for item in ready if key(item)==current and not item[2].get('visit_done',False)),None)
        candidates=[continuing] if continuing else sorted(ready,key=lambda x:x[2].get('last_served',0))
        kind,spec,state=candidates[0]
        if state.get('next_due',0)>now:return
        if not continuing:state.update(last_served=now,visit_done=False)
        self.set_meta('active_work',key((kind,spec,state)))
        if kind=='group':self.save(spec,state)
        else:self.save_recovery(spec,state)
        operation={'SEARCH':'navigate','VALIDATE':'validate','BOTTOM':'bottom','SCAN':'scan','UP':'up'}[state['phase']]
        gid=spec['group_id'];rid=spec.get('request_id') if kind=='recovery' else None
        job={'operation':operation,'group_id':gid,'revision':spec['revision'],
            'tracking_session_id':('recovery_'+rid) if rid else spec.get('tracking_session_id'),
            'verification_request_id':None if rid else spec.get('verification_request_id'),
            'recovery_request_id':rid,'config':{'group_id':gid,'group_name':spec['zalo_group_name'],
                'expected_row_id':spec.get('expected_row_id') or state.get('observed_row_id')},
            'job_id':str(uuid4()),'deadline':now+(self.config.pad_launch_timeout_seconds if not batch.get('pad_started') else self.config.pad_job_timeout_seconds)}
        self.set_meta('pending',PadJob.model_validate(job).model_dump(mode='json',exclude_none=True))
        self.publish_command()

    def advance_recovery(self, spec, state, job, data, now):
        if not data.get('ok'):
            state.update(state='ERROR',last_error_code=data.get('code','DOM_CHANGED'));return
        op=job['operation'];state['last_error_code']=None
        if op=='navigate':
            if data.get('code')=='SEARCH_WAIT':
                state['tries']=state.get('tries',0)+1
                if state['tries']>=20:state.update(state='ERROR',last_error_code='GROUP_NOT_FOUND')
            else:state['phase']='VALIDATE'
        elif op=='validate':
            row=data.get('observed_row_id')
            if not row or (spec.get('expected_row_id') and spec['expected_row_id']!=row):
                state.update(state='ERROR',last_error_code='GROUP_UNVERIFIED');return
            state.update(observed_row_id=row,phase='BOTTOM')
        elif op in ('bottom','up'):
            state.update(phase='SCAN',at_top=bool(data.get('at_top')))
            if op=='up':state['scrolls']+=1
        elif op=='scan':
            if not data.get('group_verified') or group_name(data.get('group_name',''))!=group_name(spec['zalo_group_name']):
                state.update(state='ERROR',last_error_code='GROUP_UNVERIFIED');return
            raws=[RawMessage.model_validate(x).model_dump(mode='json') for x in data.get('messages',[])]
            rid=spec['request_id'];session='recovery_'+rid
            snap=Snapshot(schema_version=1,collector_id=self.config.collector_id,run_id='recovery_'+uuid4().hex,sequence=1,
                group_id=spec['group_id'],group_name=data['group_name'],group_verified=True,scan_mode='recovery',
                collected_at=data['collected_at'],messages=[],diagnostics=data['diagnostics'],
                tracking_session_id=session,config_revision=spec['revision'],recovery_request_id=rid)
            self.db.execute('INSERT OR IGNORE INTO runtime_sessions(session_id,group_id,group_name,started_at,source_key) VALUES(?,?,?,?,?)',
                (session,spec['group_id'],spec['zalo_group_name'],data['collected_at'],spec['source_key']))
            selected=[]
            for item in raws:
                if blocked(self.db,spec['group_id'],item,session,raw=True,source_key=spec['source_key'],recovery_request_id=rid):continue
                targets=[t for t in spec['targets'] if t['message_id'] not in state['found_ids'] and matches(t,spec['group_id'],spec['source_key'],item,True)]
                if targets:
                    selected.append(item);state['found_ids'].extend(t['message_id'] for t in targets)
            if selected:
                snap.messages=selected;snap.diagnostics.text_count=len(selected)
                self.db.execute('INSERT INTO runtime_exports VALUES(?,?)',
                    (f'{self.config.collector_id}:{snap.run_id}:1',snap.model_dump_json()))
            identities=data.get('visible_identities',[])
            state['unchanged']=state.get('unchanged',0)+1 if identities==state.get('previous_ids') else 0
            state['previous_ids']=identities
            if len(state['found_ids'])==len(spec['targets']) or state.get('at_top') or state['unchanged']>=2 or state['scrolls']>=self.config.catchup_max_scrolls:
                state.update(state='SCANNED',phase='IDLE')
                if len(state['found_ids'])<len(spec['targets']):state['last_error_code']='RECOVERY_INCOMPLETE'
            else:state['phase']='UP'
        state['next_due']=now+(.8 if op in ('up','bottom') else .4)
