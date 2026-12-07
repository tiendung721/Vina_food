import {describe,it,expect} from 'vitest';
import {JSDOM} from 'jsdom';
import fs from 'node:fs';
const core=fs.readFileSync(new URL('../../collector_windows/javascript/core.js',import.meta.url),'utf8');
const observedSelectors=JSON.parse(fs.readFileSync(new URL('../../collector_windows/javascript/selectors.json',import.meta.url),'utf8'));
const name='Nhóm kiểm soát issue PWS (Tạm thời)';
function setup(html=''){
 const dom=new JSDOM('<div id="evidence" data-group="pws"></div><h1 id="header">'+name+'</h1><div id="chat">'+html+'</div>',{url:'https://chat.zalo.me',runScripts:'outside-only'});
 dom.window.eval(core+';window.createCollector=createCollector;');
 const config={group_name:name,click_delay_ms:20,selectors:{verified:true,header:'#header',chatRoot:'#chat',frame:'.frame',text:'.text',
 sender:'.sender',quote:'.quote',media:'.photo',groupEvidence:'#evidence',groupEvidenceAttribute:'data-group',expectedGroupEvidence:'pws',
 searchInput:'#search',searchResults:'#results',resultRow:'.row',resultName:'.name',groupMarker:'.group'}};
 return {dom,config,api:(dom.window as any).createCollector(dom.window.document,dom.window,config)};
}
describe('DOM collector',()=>{
 it('keeps mention, Unicode, emoji and multiline, removes quote',()=>{
  const {api}=setup('<div class="frame" id="message-frame_1795681800000_suffix" data-qid="synthetic"><div class="sender">Thành viên A</div><div class="text"><span class="quote">Nội dung cũ</span><a>@Người thử</a> chào 🌾<br/>Dòng hai</div></div>');
  const result=api.scan_messages();
  expect(result.ok).toBe(true);expect(result.messages[0].content_raw).toBe('@Người thử chào 🌾\nDòng hai');
  expect(result.messages[0].frame_id).toBe('message-frame_1795681800000_suffix');expect(result.messages[0].has_quote).toBe(true);
 });
 it('keeps sender null and skips media-only frames',()=>{
  const {api}=setup('<div class="frame" id="message-frame_1795681800000"><div class="text">Tin thử</div></div><div class="frame"><img class="photo"/></div>');
  const r=api.scan_messages();expect(r.messages[0].sender_name).toBe(null);expect(r.diagnostics.skipped_non_text).toBe(1);
 });
 it('fails closed on a different group',()=>{
  const {api,dom}=setup('<div class="frame"><div class="text">Không được lấy</div></div>');
  dom.window.document.querySelector('#header')!.textContent='Nhóm khác';
  const r=api.scan_messages();expect(r.code).toBe('GROUP_UNVERIFIED');expect(r.messages).toBeUndefined();
 });
 it('does not accept unverified selectors',()=>{
  const {api,config,dom}=setup();config.selectors.verified=false;
  expect((dom.window as any).createCollector(dom.window.document,dom.window,config).scan_messages().code).toBe('SELECTORS_UNVERIFIED');
 });
 it('returns empty valid snapshot',()=>expect(setup().api.scan_messages().code).toBe('EMPTY_OK'));
 it('opens exact group through scoped search',async()=>{
  const {dom,config}=setup();const doc=dom.window.document;
  doc.body.insertAdjacentHTML('afterbegin','<input id="search"/><div id="results"></div>');
  const first=(dom.window as any).createCollector(doc,dom.window,config);
  expect(first.group_search().code).toBe('SEARCH_WAIT');
  doc.querySelector('#results')!.innerHTML='<div class="row group"><span class="name">'+name+'</span></div><div class="row group"><span class="name">'+name+' mở rộng</span></div>';
  let clicked=false;doc.querySelector('.row')!.addEventListener('click',()=>{clicked=true;});
  const api=(dom.window as any).createCollector(doc,dom.window,config);
  expect(api.group_search().code).toBe('GROUP_CLICKED');
  await new Promise(resolve=>setTimeout(resolve,150));expect(clicked).toBe(true);
 });
 it('rejects duplicate group names',()=>{
  const {dom,config}=setup();dom.window.document.body.insertAdjacentHTML('afterbegin','<input id="search"/>'+('<div id="results"><div class="row group"><span class="name">'+name+'</span></div></div>').repeat(2));
  const api=(dom.window as any).createCollector(dom.window.document,dom.window,config);
  const result=api.group_search();
  expect(result.code).toBe('GROUP_AMBIGUOUS');
  expect(result.reason).toBe('MULTIPLE_DISTINCT_GROUPS');
 });
 it('deduplicates two renderings of the same group result',async()=>{
  const row='<div id="group-item-123"><div class="conv-item-title__name">'+name+'</div></div>';
  const html='<input id="contact-search-input"/><div id="searchResultList">'+row+'</div>'+
   '<div id="searchResultList">'+row+'</div>';
  const dom=new JSDOM(html,{url:'https://chat.zalo.me',runScripts:'outside-only'});
  dom.window.eval(core+';window.createCollector=createCollector;');
  let clicked=0;
  dom.window.document.querySelectorAll('[id^="group-item-"]')[1].addEventListener('click',()=>{clicked++;});
  const api=(dom.window as any).createCollector(dom.window.document,dom.window,{group_name:name,click_delay_ms:20,selectors:observedSelectors});
  expect(api.group_search().code).toBe('GROUP_CLICKED');
  await new Promise(resolve=>setTimeout(resolve,150));
  expect(clicked).toBe(1);
 });
 it('opens the observed Zalo group and verifies its header',async()=>{
  const html='<div id="contact-search"><input id="contact-search-input" value="Nhóm kiểm soát"/></div>'+
   '<div id="searchResultList"></div><div id="searchResultList"><div id="group-item-123"><div class="avatar-multi"></div>'+
   '<div class="conv-item-title__name"><span>Nh</span><span>óm kiểm soát issue PWS (Tạm thời)</span></div></div></div>'+
   '<div id="chatViewContainer"><header id="header"><div class="header-title">'+name+'</div></header></div>';
  const dom=new JSDOM(html,{url:'https://chat.zalo.me',runScripts:'outside-only'});
  dom.window.eval(core+';window.createCollector=createCollector;');
  let clicked=false;
  dom.window.document.querySelector('[id^="group-item-"]')!.addEventListener('click',()=>{clicked=true;});
  const api=(dom.window as any).createCollector(dom.window.document,dom.window,{group_name:name,click_delay_ms:20,selectors:observedSelectors});
  expect(api.group_search().code).toBe('GROUP_CLICKED');
  await new Promise(resolve=>setTimeout(resolve,150));
  expect(clicked).toBe(true);
  expect(api.group_validate().code).toBe('GROUP_VERIFIED');
  expect(api.scan_messages().code).toBe('EMPTY_OK');
  dom.window.document.querySelector('#header .header-title')!.textContent='Nhóm khác';
  expect(api.group_validate().code).toBe('GROUP_UNVERIFIED');
 });
 it('scrolls the unique live chat container and reads only message text',()=>{
  const html='<div id="chatViewContainer"><header id="header"><div class="header-title">'+name+'</div></header>'+
   '<div class="transform-gpu" style="overflow-y:auto"><div data-component="message-content-view" id="message-frame_1795681800000">'+
   '<div data-component="message-text-content">Tin giả lập</div></div></div></div>';
  const dom=new JSDOM(html,{url:'https://chat.zalo.me',runScripts:'outside-only'});
  dom.window.eval(core+';window.createCollector=createCollector;');
  (dom.window as any).__vinafoodCollector={proof:{name}};
  const scroll=dom.window.document.querySelector('.transform-gpu')!;
  Object.defineProperties(scroll,{clientHeight:{value:170},scrollHeight:{value:2619}});
  const api=(dom.window as any).createCollector(dom.window.document,dom.window,{group_name:name,direction:'bottom',selectors:observedSelectors});
  expect(api.history_scroll().code).toBe('SCROLLED');
  expect((scroll as HTMLElement).scrollTop).toBeGreaterThan(0);
  const result=api.scan_messages();
  expect(result.code).toBe('SCAN_OK');
  expect(result.messages).toHaveLength(1);
  expect(result.messages[0].content_raw).toBe('Tin giả lập');
 });
 it('refuses ambiguous chat scroll containers',()=>{
  const frame='<div data-component="message-content-view"></div>';
  const html='<div id="chatViewContainer"><header id="header"><div class="header-title">'+name+'</div></header>'+
   '<div class="transform-gpu" style="overflow-y:auto">'+frame+'</div>'+
   '<div class="transform-gpu" style="overflow-y:auto">'+frame+'</div></div>';
  const dom=new JSDOM(html,{url:'https://chat.zalo.me',runScripts:'outside-only'});
  dom.window.eval(core+';window.createCollector=createCollector;');
  (dom.window as any).__vinafoodCollector={proof:{name}};
  dom.window.document.querySelectorAll('.transform-gpu').forEach(node=>
    Object.defineProperties(node,{clientHeight:{value:170},scrollHeight:{value:2619}}));
  const api=(dom.window as any).createCollector(dom.window.document,dom.window,{group_name:name,direction:'bottom',selectors:observedSelectors});
  expect(api.history_scroll().code).toBe('DOM_CHANGED');
 });
 it('probe excludes input values and chat content',()=>{
  const {dom,api}=setup('<div class="frame"><div class="text">PRIVATE_CHAT_SENTINEL</div></div>');
  dom.window.document.body.insertAdjacentHTML('beforeend','<input value="PRIVATE_INPUT_SENTINEL" placeholder="Tìm kiếm"/>');
  const output=JSON.stringify(api.probe());expect(output).not.toContain('PRIVATE_CHAT_SENTINEL');expect(output).not.toContain('PRIVATE_INPUT_SENTINEL');
 });
});
