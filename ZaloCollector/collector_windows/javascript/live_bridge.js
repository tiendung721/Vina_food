/* Browser-side state for a native PAD flow. Uses the existing core.js collector. */
function createLiveBridge(doc, win, config) {
  const collector = direction => createCollector(doc, win, {...config, direction});
  const key = item => item.qid ? 'qid:' + item.qid : item.frame_id ? 'frame:' + item.frame_id : null;
  const state = () => win.__pwsLiveBridge;
  function fresh() {
    return {run_id: 'pad-live-' + (win.crypto.randomUUID ? win.crypto.randomUUID() : Date.now() + '-' + Math.random().toString(36).slice(2)),
      sequence: 0, phase: 'BEGIN', mode: 'initial_backfill', verified: false,
      history: [], scrolls: 0, unchanged: 0, checkpoint: [], catchup_checkpoint: [],
      possible_gap: false, last_scan_at: null, last_scan_count: 0, error: null};
  }
  function bundle(snapshot = null) {
    const s = state();
    const health = {state: s.error ? 'ERROR' : 'RUNNING', error_code: s.error,
      run_id: s.run_id, group_verified: s.verified, last_scan_at: s.last_scan_at,
      last_scan_count: s.last_scan_count, possible_gap: s.possible_gap};
    return {ok: !s.error, code: s.error || 'LIVE_OK', phase: s.phase,
      has_snapshot: !!snapshot, snapshot_json: snapshot ? JSON.stringify(snapshot) : '',
      file_name: snapshot ? 'scan_' + s.run_id + '_' + String(s.sequence).padStart(6, '0') + '.json' : '',
      health_json: JSON.stringify(health), delay_seconds: s.phase === 'POLL' ? config.poll_seconds : 1.5};
  }
  function fail(code) {
    if (!state()) win.__pwsLiveBridge = fresh();
    state().error = code; state().verified = false; state().phase = 'ERROR';
    return bundle();
  }
  function snapshot(result, mode, messages = result.messages) {
    const s = state(); s.sequence++;
    return {schema_version: 1, collector_id: config.collector_id, run_id: s.run_id,
      sequence: s.sequence, group_id: config.group_id, group_name: result.group_name,
      group_verified: true, scan_mode: mode, collected_at: result.collected_at,
      messages, diagnostics: {...result.diagnostics, text_count: messages.length, possible_gap: s.possible_gap}};
  }
  function init() {
    win.__pwsLiveBridge = fresh();
    const verified = collector().group_validate();
    if (!verified.ok) return fail(verified.code);
    state().verified = true;
    return bundle();
  }
  function cycle() {
    if (!state()) return fail('LIVE_SESSION_EXPIRED');
    const s = state();
    if (s.error) return bundle();
    if (['BEGIN', 'UP', 'END'].includes(s.phase)) {
      const result = collector(s.phase === 'UP' ? 'up' : 'bottom').history_scroll();
      if (!result.ok) return fail(result.code);
      if (s.phase === 'UP') s.scrolls++;
      s.phase = s.phase === 'END' ? 'POLL' : 'HISTORY';
      return bundle();
    }
    const result = collector().scan_messages();
    if (!result.ok) return fail(result.code);
    s.verified = true; s.last_scan_at = result.collected_at; s.last_scan_count = result.messages.length;
    if (s.phase === 'HISTORY') {
      const previous = s.history.length;
      const known = new Set(s.history.map(key).filter(Boolean));
      for (const item of result.messages) {
        const identity = key(item);
        if (!identity || !known.has(identity)) {
          s.history.push(item); if (identity) known.add(identity);
        }
      }
      s.unchanged = s.history.length === previous ? s.unchanged + 1 : 0;
      const hit = result.messages.some(item => s.catchup_checkpoint.includes(key(item)));
      const done = s.mode === 'initial_backfill' ? s.history.length >= config.history_target : hit;
      if (done || s.scrolls >= config.history_max_scrolls || s.unchanged >= 2) {
        let history = s.history;
        if (history.length && history.every(item => item.timestamp_ms != null)) {
          history = [...history].sort((a, b) => a.timestamp_ms - b.timestamp_ms).slice(-config.history_target);
        } else {
          history = history.slice(0, config.history_target); if (history.length) s.possible_gap = true;
        }
        if (s.mode === 'catchup' && !hit) s.possible_gap = true;
        const data = snapshot(result, s.mode, history);
        s.history = []; s.phase = 'END';
        return bundle(data);
      }
      s.phase = 'UP'; return bundle();
    }
    if (s.phase === 'POLL') {
      const current = result.messages.map(key).filter(Boolean);
      const gap = current.length && s.checkpoint.length && !current.some(identity => s.checkpoint.includes(identity));
      if (gap) s.possible_gap = true;
      const data = snapshot(result, 'poll');
      if (gap) {
        s.catchup_checkpoint = [...s.checkpoint]; s.mode = 'catchup';
        s.history = []; s.scrolls = 0; s.unchanged = 0; s.phase = 'HISTORY';
      }
      if (current.length) s.checkpoint = current;
      return bundle(data);
    }
    return fail('INVALID_LIVE_PHASE');
  }
  return {init, cycle};
}
