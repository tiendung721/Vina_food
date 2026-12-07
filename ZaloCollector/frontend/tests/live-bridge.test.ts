import {describe,it,expect} from 'vitest';
import {JSDOM} from 'jsdom';
import fs from 'node:fs';

const core=fs.readFileSync(new URL('../../collector_windows/javascript/core.js',import.meta.url),'utf8');
const live=fs.readFileSync(new URL('../../collector_windows/javascript/live_bridge.js',import.meta.url),'utf8');
const selectors=JSON.parse(fs.readFileSync(new URL('../../collector_windows/javascript/selectors.json',import.meta.url),'utf8'));
const group='Nhóm giả lập để kiểm thử';
function frame(index:number,text='Tin giả lập'){
 return `<div data-component="message-content-view" id="message-frame_${1795681800000+index}" data-qid="SYNTHETIC_LIVE_${index}"><div data-component="message-text-content">${text}</div></div>`;
}
function setup(html=frame(1),overrides={}){
 const dom=new JSDOM(`<div id="header"><div class="header-title">${group}</div></div><div id="chatViewContainer"><div class="transform-gpu" style="overflow-y:auto">${html}</div></div>`,{url:'https://chat.zalo.me',runScripts:'outside-only'});
 const win=dom.window as any;
 win.eval(core+'\n'+live+'\nwindow.createLiveBridge=createLiveBridge;');
 win.__vinafoodCollector={proof:{name:group}};
 const scroll=win.document.querySelector('.transform-gpu');
 Object.defineProperties(scroll,{clientHeight:{value:170},scrollHeight:{value:2000}});
 const config={group_name:group,collector_id:'synthetic-win',group_id:'synthetic-group',selectors,
  history_target:1,history_max_scrolls:2,poll_seconds:5,...overrides};
 const api=win.createLiveBridge(win.document,win,config);
 return {dom,win,scroll,api};
}
function beginPolling(api:any){
 expect(api.init().ok).toBe(true);
 expect(api.cycle().phase).toBe('HISTORY');
 const initial=api.cycle();expect(initial.has_snapshot).toBe(true);
 expect(api.cycle().phase).toBe('POLL');
 return JSON.parse(initial.snapshot_json);
}

describe('native PAD live bridge',()=>{
 it('backfills and keeps publishing new snapshots without stopping after four rounds',()=>{
  const {api,dom}=setup();const initial=beginPolling(api);
  expect(initial.scan_mode).toBe('initial_backfill');
  for(let i=0;i<6;i++){
   const out=api.cycle();const snapshot=JSON.parse(out.snapshot_json);
   expect(out.ok).toBe(true);expect(out.phase).toBe('POLL');expect(out.delay_seconds).toBe(5);
   expect(snapshot.scan_mode).toBe('poll');expect(snapshot.sequence).toBe(i+2);
   expect(snapshot.messages[0].frame_id).toBe(initial.messages[0].frame_id);
  }
  dom.window.close();
 });
 it('merges overlapping virtualized history and retains the most recent target',()=>{
  const {api,dom,scroll}=setup(frame(2)+frame(3),{history_target:3});
  api.init();api.cycle();expect(api.cycle().phase).toBe('UP');
  api.cycle();scroll.innerHTML=frame(1)+frame(2);
  const out=api.cycle();const snapshot=JSON.parse(out.snapshot_json);
  expect(snapshot.messages.map((m:any)=>m.frame_id)).toEqual([1,2,3].map(i=>'message-frame_'+(1795681800000+i)));
  expect(snapshot.diagnostics.text_count).toBe(3);dom.window.close();
 });
 it('publishes newly visible text and preserves mentions while excluding quoted text',()=>{
  const {api,dom,scroll}=setup();beginPolling(api);api.cycle();
  scroll.innerHTML+=frame(2,'<span class="message-quote-fragment__container">OLD_QUOTE</span><a>@Người thử</a> chào 🌾<br/>Dòng hai');
  const out=api.cycle();const snapshot=JSON.parse(out.snapshot_json);
  expect(snapshot.messages).toHaveLength(2);
  expect(snapshot.messages[1].content_raw).toBe('@Người thử chào 🌾\nDòng hai');
  expect(JSON.parse(out.health_json).group_verified).toBe(true);dom.window.close();
 });
 it('stops collection and publishes error health when the group changes',()=>{
  const {api,dom}=setup();beginPolling(api);
  dom.window.document.querySelector('.header-title')!.textContent='Nhóm khác';
  const out=api.cycle();expect(out.ok).toBe(false);expect(out.has_snapshot).toBe(false);
  expect(out.code).toBe('GROUP_UNVERIFIED');
  expect(JSON.parse(out.health_json)).toMatchObject({state:'ERROR',group_verified:false});dom.window.close();
 });
 it('detects a lost checkpoint and enters bounded catchup',()=>{
  const {api,dom,scroll}=setup();beginPolling(api);api.cycle();
  scroll.innerHTML=frame(9);
  const poll=api.cycle();expect(poll.phase).toBe('HISTORY');
  expect(JSON.parse(poll.snapshot_json).diagnostics.possible_gap).toBe(true);
  let recovered:any;
  for(let i=0;i<8;i++){
   const out=api.cycle();if(out.has_snapshot){recovered=JSON.parse(out.snapshot_json);break;}
  }
  expect(recovered.scan_mode).toBe('catchup');expect(recovered.diagnostics.possible_gap).toBe(true);
  dom.window.close();
 });
 it('does not collect without group-selection proof or after a page reload',()=>{
  const {api,dom,win}=setup();delete win.__vinafoodCollector;
  expect(api.init().code).toBe('GROUP_UNVERIFIED');
  delete win.__pwsLiveBridge;
  const out=api.cycle();expect(out.code).toBe('LIVE_SESSION_EXPIRED');expect(out.has_snapshot).toBe(false);
  dom.window.close();
 });
});
