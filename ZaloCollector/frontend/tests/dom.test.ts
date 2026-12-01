import {describe,it,expect} from 'vitest';
import {JSDOM} from 'jsdom';
import fs from 'node:fs';
const core=fs.readFileSync(new URL('../../collector_windows/javascript/core.js',import.meta.url),'utf8');
const name='Nhóm kiểm soát issue PWS (Tạm thời)';
function setup(html=''){
 const dom=new JSDOM('<div id="evidence" data-group="pws"></div><h1 id="header">'+name+'</h1><div id="chat">'+html+'</div>',{url:'https://chat.zalo.me',runScripts:'outside-only'});
 dom.window.eval(core+';window.createCollector=createCollector;');
 const config={group_name:name,selectors:{verified:true,header:'#header',chatRoot:'#chat',frame:'.frame',text:'.text',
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
 it('opens exact group through scoped search',()=>{
  const {dom,config}=setup();const doc=dom.window.document;
  doc.body.insertAdjacentHTML('afterbegin','<input id="search"/><div id="results"><div class="row group"><span class="name">'+name+'</span></div><div class="row group"><span class="name">'+name+' mở rộng</span></div></div>');
  let clicked=false;doc.querySelector('.row')!.addEventListener('click',()=>{clicked=true;});
  const api=(dom.window as any).createCollector(doc,dom.window,config);
  expect(api.group_search().code).toBe('SEARCH_WAIT');expect(api.group_search().code).toBe('GROUP_CLICKED');expect(clicked).toBe(true);
 });
 it('rejects duplicate group names',()=>{
  const {dom,config}=setup();dom.window.document.body.insertAdjacentHTML('afterbegin','<input id="search"/><div id="results">'+('<div class="row group"><span class="name">'+name+'</span></div>').repeat(2)+'</div>');
  const api=(dom.window as any).createCollector(dom.window.document,dom.window,config);api.group_search();
  expect(api.group_search().code).toBe('GROUP_AMBIGUOUS');
 });
 it('probe excludes input values and chat content',()=>{
  const {dom,api}=setup('<div class="frame"><div class="text">PRIVATE_CHAT_SENTINEL</div></div>');
  dom.window.document.body.insertAdjacentHTML('beforeend','<input value="PRIVATE_INPUT_SENTINEL" placeholder="Tìm kiếm"/>');
  const output=JSON.stringify(api.probe());expect(output).not.toContain('PRIVATE_CHAT_SENTINEL');expect(output).not.toContain('PRIVATE_INPUT_SENTINEL');
 });
});
