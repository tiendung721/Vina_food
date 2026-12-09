import {describe,it,expect} from 'vitest';
import {JSDOM} from 'jsdom';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {TextEncoder} from 'node:util';
const core=fs.readFileSync(new URL('../../collector_windows/javascript/core.js',import.meta.url),'utf8');
const driver=fs.readFileSync(new URL('../../collector_windows/javascript/managed_driver.js',import.meta.url),'utf8');
const hash=fs.readFileSync(new URL('../../collector_windows/javascript/identity_hash.js',import.meta.url),'utf8');
const selectors={verified:true,header:'#header',chatRoot:'#chat',frame:'.frame',text:'.text',
 searchInput:'#search',searchResults:'#results',resultRow:'[id^="group-item-"]',resultName:'.name',groupMarker:'[id^="group-item-"]'};
function setup(){
 const dom=new JSDOM('<input id="search" value="Group A"/><div id="results">'+
 '<div id="group-item-a"><span class="name">Group A</span><span class="preview">Private preview</span></div>'+
 '<div id="group-item-b"><span class="name">Group A</span></div></div><div id="header">Other</div>'+
 '<div id="chat"><div class="frame" id="message-frame_123" data-qid="q1"><span class="text">New text</span></div>'+
 '<div class="frame" id="message-frame_124" data-qid="q2"><div class="photo"></div></div></div>',
 {url:'https://chat.zalo.me',runScripts:'outside-only'});
 const win=dom.window as any;win.TextEncoder=TextEncoder;win.eval(core+'\n'+hash+'\n'+driver);
 const run=(operation:string,extra:any={})=>win.runManagedJob(win.document,win,{job_id:Math.random().toString(),operation,
  config:{group_id:'a',group_name:'Group A',expected_row_id:'group-item-a'},tracking_session_id:'s1',...extra},selectors);
 return {dom,win,run};
}
describe('managed shared driver',()=>{
 it('hashes UTF-8 identity values consistently with the collector',()=>{
  const {dom,win}=setup();
  for(const value of ['', 'abc', 'q1', 'Tiếng Việt 🌾', 'x'.repeat(4096)])
   expect(win.collectorIdentityHash(value)).toBe(createHash('sha256').update(value).digest('hex'));
  dom.window.close();
 });
 it('filters deleted bodies, preserves frontier identities and invalidates cached jobs after deletion changes',async()=>{
  const {dom,win,run}=setup();
  win.document.querySelector('#group-item-a').addEventListener('click',()=>{win.document.querySelector('#header').textContent='Group A';});
  run('navigate');await new Promise(resolve=>setTimeout(resolve,300));
  const id='same-scan';expect(run('scan',{job_id:id,deletion_version:'before'}).messages).toHaveLength(1);
  const config={group_id:'a',group_name:'Group A',expected_row_id:'group-item-a',blocked_identities:[{qid_hash:createHash('sha256').update('q1').digest('hex')}]};
  const result=run('scan',{job_id:id,deletion_version:'after',config});
  expect(result.messages).toHaveLength(0);expect(result.visible_identities).toEqual(['qid:q1','qid:q2']);
  expect(result.diagnostics.text_count).toBe(0);dom.window.close();
 });
 it('selects the pinned group among same-name results and exposes metadata-only frame boundaries',async()=>{
  const {dom,win,run}=setup();let clicked=0;
  win.document.querySelector('#group-item-a').addEventListener('click',()=>{clicked++;win.document.querySelector('#header').textContent='Group A';});
  expect(run('navigate').code).toBe('GROUP_CLICKED');
  expect(run('validate').ok).toBe(false); // Proof is established after the click actually executes.
  await new Promise(resolve=>setTimeout(resolve,300));
  expect(clicked).toBe(1);expect(run('validate').observed_row_id).toBe('group-item-a');
  const result=run('scan');expect(result.messages).toHaveLength(1);
  expect(result.visible_identities).toEqual(['qid:q1','qid:q2']);dom.window.close();
 });
 it('rejects ambiguous unpinned groups and mismatched group proof',()=>{
  const {dom,win,run}=setup();
  expect(run('navigate',{config:{group_id:'a',group_name:'Group A'}}).code).toBe('GROUP_AMBIGUOUS');
  win.__vinafoodCollector={proof:{name:'Group A',row_id:'group-item-b',group_id:'b'}};
  win.document.querySelector('#header').textContent='Group A';
  expect(run('scan').code).toBe('GROUP_UNVERIFIED');dom.window.close();
 });
 it('returns activity hints only for configured groups without exporting previews',()=>{
  const {dom,win,run}=setup();const groups=[{group_id:'a',zalo_group_name:'Group A',expected_row_id:'group-item-a'}];
  const first=run('watch',{groups});expect(first.changed_group_ids).toEqual(['a']);
  expect(JSON.stringify(first)).not.toContain('Private preview');
  expect(run('watch',{groups}).changed_group_ids).toEqual([]);
  win.document.querySelector('.preview').textContent='Changed';
  expect(run('watch',{groups}).changed_group_ids).toEqual(['a']);dom.window.close();
 });
 it('caches a repeated job so PAD retries do not navigate twice',async()=>{
  const {dom,win,run}=setup();let clicked=0;
  win.document.querySelector('#group-item-a').addEventListener('click',()=>{clicked++;});
  const job={job_id:'same'};run('navigate',job);run('navigate',job);
  await new Promise(resolve=>setTimeout(resolve,300));expect(clicked).toBe(1);dom.window.close();
 });
 it('fails closed after trusted manual interaction',()=>{
  const {dom,win,run}=setup();
  let invalidate:(event:any)=>void=()=>{};
  const add=win.document.addEventListener.bind(win.document);
  win.document.addEventListener=(name:string,callback:any,...args:any[])=>{
   if(name==='pointerdown')invalidate=callback;return add(name,callback,...args);
  };
  run('watch',{groups:[]});
  win.document.querySelector('#header').textContent='Group A';
  win.__vinafoodCollector={proof:{name:'Group A',row_id:'group-item-a',group_id:'a'}};
  expect(run('scan').ok).toBe(true);
  invalidate({isTrusted:true});
  expect(run('scan').code).toBe('GROUP_UNVERIFIED');dom.window.close();
 });
 it('refuses reversed DOM order rather than treating old messages as new',()=>{
  const {dom,win,run}=setup();
  win.document.querySelector('#header').textContent='Group A';
  win.__vinafoodCollector={proof:{name:'Group A',row_id:'group-item-a',group_id:'a'}};
  const frames=win.document.querySelectorAll('.frame');frames[0].id='message-frame_1795681800001';frames[1].id='message-frame_1795681800000';
  expect(run('scan').code).toBe('DOM_ORDER_UNVERIFIED');dom.window.close();
 });
});
