/* One driver for all groups. Jobs contain data only; no code is fetched from the server. */
function runManagedJob(doc, win, job, selectors) {
  if (win.location.origin !== 'https://chat.zalo.me') return {ok:false,code:'ORIGIN_NOT_ALLOWED'};
  const runtime = win.__vinafoodManaged || (win.__vinafoodManaged = {fingerprints:{}});
  if (!runtime.guarded) {
    // Manual interaction invalidates navigation proof, including switches to a same-name chat.
    const invalidate = event => {
      if (event.isTrusted && win.__vinafoodCollector) win.__vinafoodCollector.proof = null;
    };
    doc.addEventListener('pointerdown', invalidate, true);
    doc.addEventListener('keydown', invalidate, true);
    runtime.guarded = true;
  }
  if (runtime.last?.job_id === job.job_id && runtime.last.deletion_version === job.deletion_version) return runtime.last.data;
  function execute() {
    if (selectors.verified !== true) return {ok:false,code:'SELECTORS_UNVERIFIED'};
    if (selectors.login && doc.querySelector(selectors.login)) return {ok:false,code:'LOGIN_REQUIRED'};
    if (job.operation === 'watch') {
      if (!selectors.searchInput || doc.querySelectorAll(selectors.searchInput).length!==1) return {ok:false,code:'DOM_CHANGED'};
      const norm = v => String(v || '').normalize('NFC').trim().replace(/\s+/g,' ');
      const changed = [], visible = [];
      const rows = [...doc.querySelectorAll(selectors.conversationRow || selectors.resultRow)];
      for (const group of job.groups) {
        const matches = rows.filter(row => {
          const names = row.querySelectorAll(selectors.conversationName || selectors.resultName);
          return names.length === 1 && norm(names[0].textContent) === norm(group.zalo_group_name)
            && (!group.expected_row_id || row.id === group.expected_row_id);
        });
        if (!matches.length) continue;
        visible.push(group.group_id);
        // Keep previews in this page only; return no conversation text to the Agent.
        const signature = matches.map(row=>row.id+'|'+row.textContent).join('\n');
        if (runtime.fingerprints[group.group_id] !== signature) changed.push(group.group_id);
        runtime.fingerprints[group.group_id] = signature;
      }
      return {ok:true,code:'WATCH_OK',changed_group_ids:changed,visible_group_ids:visible};
    }
    const cfg = {...job.config, selectors, require_row_id:true, click_delay_ms:250,
      navigation_token:job.config.group_id+':'+(job.tracking_session_id || job.verification_request_id || '')};
    const api = direction => createCollector(doc,win,{...cfg,direction});
    if (job.operation === 'navigate') {
      const current = api().group_validate();
      if (current.ok && current.observed_row_id) return current;
      return api().group_search();
    }
    if (job.operation === 'validate') return api().group_validate();
    if (job.operation === 'scan') {
      const result=api().scan_messages();
      if (!result.ok) return result;
      result.group_id=job.config.group_id;
      const root=doc.querySelector(selectors.chatRoot);
      const frames=[...root.querySelectorAll(selectors.frame)].filter(frame=>!frame.parentElement?.closest(selectors.frame));
      // The frontier algorithm requires oldest-to-newest DOM order. Reject an observable reversal;
      // candidate frame timestamps are used only as a consistency check, never as a sent-time cutoff.
      const candidates=frames.map(frame=>/^message-frame_(\d{13})(?:_|$)/.exec(frame.id||''))
        .filter(Boolean).map(match=>Number(match[1]));
      if (candidates.some((stamp,index)=>index>0 && stamp<candidates[index-1])) return {ok:false,code:'DOM_ORDER_UNVERIFIED'};
      const last=frames[frames.length-1];
      result.boundary_complete=!!(last && (last.getAttribute('data-qid') || last.id));
      const empty=selectors.emptyState?[...root.querySelectorAll(selectors.emptyState)]:[];
      result.empty_verified=!frames.length && empty.length===1 &&
        win.getComputedStyle(empty[0]).display!=='none' && win.getComputedStyle(empty[0]).visibility!=='hidden';
      if (!frames.length && !result.empty_verified) return {ok:false,code:'CHAT_NOT_READY'};
      const blocks=job.config.blocked_identities||[];
      result.messages=result.messages.filter(item=>!blocks.some(rule=>
        (rule.frame_id && item.frame_id===rule.frame_id) ||
        (rule.qid_hash && item.qid && collectorIdentityHash(item.qid)===rule.qid_hash)));
      result.diagnostics.text_count=result.messages.length;
      return result;
    }
    if (job.operation === 'bottom' || job.operation === 'up') {
      const valid = api().group_validate();
      if (!valid.ok) return valid;
      const root = doc.querySelector(selectors.chatRoot);
      if (root && !root.querySelector(selectors.frame)) return {ok:true,code:'SCROLLED',at_top:true};
      return api(job.operation === 'bottom' ? 'bottom' : 'up').history_scroll();
    }
    return {ok:false,code:'UNKNOWN_OPERATION'};
  }
  let result;
  try { result = execute(); } catch (_) { result = {ok:false,code:'DOM_CHANGED'}; }
  runtime.last = {job_id:job.job_id,deletion_version:job.deletion_version,data:result};
  return result;
}
