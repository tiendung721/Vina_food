function ExecuteScript() {
try {
/* Single source for all PAD JavaScript. Reads only visible DOM, never session storage. */
function createCollector(doc, win, cfg) {
  const s = cfg.selectors || {};
  const norm = value => String(value || '').normalize('NFC').trim().replace(/\s+/g, ' ');
  const error = code => ({ok:false,code});
  const one = (selector, scope=doc) => {
    if (!selector) return null;
    const nodes=scope.querySelectorAll(selector);
    return nodes.length===1?nodes[0]:null;
  };
  const originOK = () => win.location.origin==='https://chat.zalo.me';
  const ready = () => originOK() && s.verified===true;
  const state = () => win.__vinafoodCollector || (win.__vinafoodCollector={});
  function validate() {
    if(!originOK())return error('ORIGIN_NOT_ALLOWED');
    if(!ready())return error('SELECTORS_UNVERIFIED');
    if(s.login && doc.querySelector(s.login))return error('LOGIN_REQUIRED');
    const header=one(s.header),root=one(s.chatRoot);
    if(!header || !root)return error('DOM_CHANGED');
    if(norm(header.textContent)!==norm(cfg.group_name))return error('GROUP_UNVERIFIED');
    const proof=state().proof;
    if(s.groupEvidence && s.expectedGroupEvidence) {
      const evidence=one(s.groupEvidence);
      if(!evidence || evidence.getAttribute(s.groupEvidenceAttribute)!==s.expectedGroupEvidence)
        return error('GROUP_UNVERIFIED');
    } else if(!proof || proof.name!==norm(cfg.group_name))return error('GROUP_UNVERIFIED');
    return {ok:true,code:'GROUP_VERIFIED',group_name:norm(header.textContent),root,header};
  }
  function probe() {
    if(!originOK())return error('ORIGIN_NOT_ALLOWED');
    const describe=node=>({tag:node.tagName,role:node.getAttribute('role'),placeholder:node.getAttribute('placeholder'),
      aria_label:node.getAttribute('aria-label'),component:node.getAttribute('data-component'),
      class_name:String(node.className || '').slice(0,200),
      ancestors:[node.parentElement,node.parentElement?.parentElement].filter(Boolean).map(n=>({tag:n.tagName,
        role:n.getAttribute('role'),component:n.getAttribute('data-component'),class_name:String(n.className||'').slice(0,150)}))});
    return {ok:true,code:'PROBE',inputs:[...doc.querySelectorAll('input,[role="searchbox"]')].slice(0,30).map(describe),
      headings:[...doc.querySelectorAll('header,[role="heading"]')].slice(0,15).map(describe)};
  }
  function search() {
    if(!originOK())return error('ORIGIN_NOT_ALLOWED');
    if(!ready())return error('SELECTORS_UNVERIFIED');
    if(s.login && doc.querySelector(s.login))return error('LOGIN_REQUIRED');
    const input=one(s.searchInput);
    if(!input)return error('DOM_CHANGED');
    if(norm(input.value)!==norm(cfg.group_name)) {
      const setter=Object.getOwnPropertyDescriptor(win.HTMLInputElement.prototype,'value')?.set;
      if(setter)setter.call(input,cfg.group_name);else input.value=cfg.group_name;
      input.dispatchEvent(new win.Event('input',{bubbles:true}));
      input.dispatchEvent(new win.Event('change',{bubbles:true}));
      return {ok:true,code:'SEARCH_WAIT'};
    }
    const results=one(s.searchResults);
    if(!results)return {ok:true,code:'SEARCH_WAIT'};
    const matches=[...results.querySelectorAll(s.resultRow)].filter(row=>{
      const name=one(s.resultName,row);
      return name && norm(name.textContent)===norm(cfg.group_name);
    });
    if(matches.length>1)return error('GROUP_AMBIGUOUS');
    if(!matches.length)return {ok:true,code:'SEARCH_WAIT'};
    const row=matches[0];
    if(!s.groupMarker || !(row.matches(s.groupMarker)||row.querySelector(s.groupMarker)))return error('GROUP_AMBIGUOUS');
    row.click();
    state().proof={name:norm(cfg.group_name)};
    return {ok:true,code:'GROUP_CLICKED'};
  }
  function textOf(node) {
    if(typeof node.innerText==='string')return node.innerText;
    const blocks=new Set(['DIV','P','LI']);
    function walk(n) {
      if(n.nodeType===3)return n.nodeValue||'';
      if(n.nodeType!==1)return '';
      if(n.tagName==='BR')return '\n';
      const text=[...n.childNodes].map(walk).join('');
      return blocks.has(n.tagName)?text+'\n':text;
    }
    return walk(node).replace(/\n$/,'');
  }
  function scan() {
    const before=validate();
    if(!before.ok)return before;
    const root=before.root;
    const nodes=[...root.querySelectorAll(s.frame)].filter(frame=>!frame.parentElement?.closest(s.frame));
    const messages=[];let skipped=0;
    for(const frame of nodes) {
      const textNodes=[...frame.querySelectorAll(s.text)].filter(n=>n.closest(s.frame)===frame && !(s.quote&&n.closest(s.quote)));
      const parts=[];
      for(const textNode of textNodes) {
        const clone=textNode.cloneNode(true);
        if(s.quote)clone.querySelectorAll(s.quote).forEach(n=>n.remove());
        clone.querySelectorAll('script,style').forEach(n=>n.remove());
        parts.push(textOf(clone));
      }
      const text=parts.join('\n');
      if(!text.trim()){skipped++;continue;}
      const sender=s.sender?frame.querySelector(s.sender):null;
      const frame_id=frame.id||null;
      const match=/^message-frame_(\d{13})(?:_|$)/.exec(frame_id||'');
      let timestamp_ms=match?Number(match[1]):null;
      if(timestamp_ms && (new Date(timestamp_ms).getUTCFullYear()<2000 || new Date(timestamp_ms).getUTCFullYear()>2100))timestamp_ms=null;
      const sender_name=sender?norm(sender.textContent)||null:null;
      messages.push({frame_id,qid:frame.getAttribute('data-qid')||null,sender_name,
        sender_source:sender_name?'displayed':'unknown',timestamp_ms,
        timestamp_source:timestamp_ms?'frame_id_candidate':'unknown',
        display_time:s.displayTime?norm(frame.querySelector(s.displayTime)?.textContent)||null:null,
        content_raw:text,has_quote:s.quote?!!frame.querySelector(s.quote):null,
        has_media:s.media?!!frame.querySelector(s.media):null});
    }
    const after=validate();
    if(!after.ok || after.root!==before.root || after.header!==before.header)return error('GROUP_UNVERIFIED');
    return {ok:true,code:messages.length?'SCAN_OK':'EMPTY_OK',group_name:before.group_name,group_verified:true,
      collected_at:new Date().toISOString(),messages,
      diagnostics:{frame_count:nodes.length,text_count:messages.length,skipped_non_text:skipped,possible_gap:false}};
  }
  function scroll() {
    const valid=validate();if(!valid.ok)return valid;
    const node=one(s.scrollRoot);
    if(!node || !(valid.root===node || valid.root.contains(node) || node.contains(valid.root)))return error('DOM_CHANGED');
    if(cfg.direction==='bottom')node.scrollTop=node.scrollHeight;
    else node.scrollTop=Math.max(0,node.scrollTop-Math.max(200,node.clientHeight*.8));
    node.dispatchEvent(new win.Event('scroll',{bubbles:true}));
    return {ok:true,code:'SCROLLED',at_top:node.scrollTop===0};
  }
  return {probe,group_search:search,group_validate:()=>{const v=validate();return v.ok?
    {ok:true,code:v.code,group_name:v.group_name}:v;},scan_messages:scan,history_scroll:scroll};
}

const api=createCollector(document,window,{"group_name": "Nh\u00f3m ki\u1ec3m so\u00e1t issue PWS (T\u1ea1m th\u1eddi)", "selectors": {"verified": false, "evidence_date": null, "pad_version": "11.2611.191.0", "notes": "Fill UI selectors from a permitted DOM probe and test before setting verified=true. Known message selectors are observed, not verified on this PAD.", "header": null, "chatRoot": null, "searchInput": null, "searchResults": null, "resultRow": null, "resultName": null, "groupMarker": null, "scrollRoot": null, "login": null, "groupEvidence": null, "groupEvidenceAttribute": null, "expectedGroupEvidence": null, "frame": "[data-component=\"message-content-view\"]", "text": "[data-component=\"message-text-content\"]", "sender": ".message-sender-name-content .truncate", "quote": ".message-quote-fragment__container", "media": "[data-component=\"photo\"],.album,.file-message-v2", "displayTime": null}, "direction": "up"});
return JSON.stringify(api.history_scroll());
} catch (_) { return JSON.stringify({ok:false,code:'DOM_CHANGED'}); }
}
