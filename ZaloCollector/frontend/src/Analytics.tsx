import {useCallback,useEffect,useMemo,useRef,useState} from 'react';
import {Alert,Button,DatePicker,Input,Select,Spin,Tooltip} from 'antd';
import {CalendarOutlined,ExpandOutlined,FullscreenExitOutlined,ReloadOutlined,SearchOutlined,TeamOutlined} from '@ant-design/icons';
import dayjs from 'dayjs';
import {api} from './api/client';
import {analyticsTheme} from './analyticsTheme';
import {analyticsLayoutReady} from './analyticsLayout';
import './analytics.css';

type Status={enabled:boolean;ready:boolean;kibana_ready:boolean;dashboard_url:string;embed_url:string;last_seen_at?:string;last_change_at?:string};
type Period='today'|'7d'|'30d'|'90d'|'custom';
type Group={group_id:string;display_name:string};

// RISON is the URL state format used by Kibana. Quote before URL-encoding so
// group names and sender queries cannot change the structure of dashboard state.
export const risonString=(value:string)=>"'"+value.replace(/!/g,'!!').replace(/'/g,"!'")+"'";
function rison(value:unknown):string{
 if(value===null)return '!n';
 if(typeof value==='boolean')return value?'!t':'!f';
 if(typeof value==='number')return String(value);
 if(typeof value==='string')return risonString(value);
 if(Array.isArray(value))return '!('+value.map(rison).join(',')+')';
 return '('+Object.entries(value as Record<string,unknown>).map(([key,item])=>risonString(key)+':'+rison(item)).join(',')+')';
}
export function dashboardUrl(url:string,period:Period,group:string|undefined,sender:string,range:[string,string]|null,resetToken?:number){
 const time=period==='custom'&&range?{from:range[0],to:range[1]}:
  {from:period==='today'?'now/d':'now-'+(period==='custom'?'30d':period),to:'now'};
 const filters=[];
 const filter=(field:string,value:string,alias:string)=>({$state:{store:'globalState'},
  meta:{index:'vinafood-messages-view',alias,disabled:false,negate:false},query:{match_phrase:{[field]:value}}});
 if(group)filters.push(filter('group_id',group,'Nhóm Zalo đã chọn'));
 if(sender.trim())filters.push(filter('sender_name.folded',sender.trim(),'Người gửi: '+sender.trim()));
 // Global header filters leave Kibana's in-memory chart selections intact.
 // Kibana 9.5 does not serialize those selections into the embed URL's _a.
 const globalState=rison({filters,refreshInterval:{pause:false,value:15000},time});
 const reset=resetToken===undefined?'':'&_a='+encodeURIComponent('(filters:!(),query:(language:kuery,query:\'\'),viewMode:view)')+'&vfReset='+resetToken;
 return url.split('?')[0]+'?embed=true&show-query-input=false&show-time-filter=false&show-filter-bar=true&_g='+encodeURIComponent(globalState)+reset;
}

export default function Analytics({refresh=0}:{refresh?:number}){
 const [status,setStatus]=useState<Status|null>(null),[error,setError]=useState(''),[attempt,setAttempt]=useState(0);
 const [period,setPeriod]=useState<Period>('30d'),[group,setGroup]=useState<string>(),[sender,setSender]=useState(''),[senderFilter,setSenderFilter]=useState('');
 const [range,setRange]=useState<[string,string]|null>(null),[groups,setGroups]=useState<Group[]>([]),[groupsError,setGroupsError]=useState('');
 const [frameReady,setFrameReady]=useState(false),[frameError,setFrameError]=useState(''),[frameHeight,setFrameHeight]=useState(850),[fullscreen,setFullscreen]=useState(false);
 const [resetToken,setResetToken]=useState(0);const appliedReset=useRef(-1);
 const container=useRef<HTMLDivElement>(null),frame=useRef<HTMLIFrameElement>(null),cleanupFrame=useRef<()=>void>(()=>{});
 useEffect(()=>{
  const controller=new AbortController();let pending=false;
  const load=async()=>{if(document.hidden||pending)return;pending=true;try{
   const result=await api<Status>('/analytics/status',{signal:controller.signal});
   if(!controller.signal.aborted){setStatus(result);setError('');}
  }catch(e){if(!controller.signal.aborted)setError((e as Error).message);}finally{pending=false;}};
  load();const timer=setInterval(load,15000);document.addEventListener('visibilitychange',load);
  return()=>{controller.abort();clearInterval(timer);document.removeEventListener('visibilitychange',load);};
 },[attempt,refresh]);
 useEffect(()=>{
  const controller=new AbortController();
  api<{options?:Group[];items:Group[]}>('/groups',{signal:controller.signal})
   .then(result=>{setGroups(result.options||result.items);setGroupsError('');})
   .catch(e=>{if(!controller.signal.aborted)setGroupsError((e as Error).message);});
  return()=>controller.abort();
 },[attempt]);
 useEffect(()=>{const timer=setTimeout(()=>setSenderFilter(sender),400);return()=>clearTimeout(timer);},[sender]);
 useEffect(()=>{const update=()=>setFullscreen(document.fullscreenElement===container.current);document.addEventListener('fullscreenchange',update);return()=>document.removeEventListener('fullscreenchange',update);},[]);
 const src=useMemo(()=>status?dashboardUrl(status.embed_url,period,group,senderFilter,range,
  resetToken===appliedReset.current?undefined:resetToken):'', [status?.embed_url,period,group,senderFilter,range,resetToken]);
 const dashboardIdentity=status?.embed_url.split('?')[0];
 useEffect(()=>{if(src)appliedReset.current=resetToken;},[src,resetToken]);
 useEffect(()=>{cleanupFrame.current();setFrameReady(false);setFrameError('');},[dashboardIdentity]);
 const connectFrame=useCallback(()=>{
  cleanupFrame.current();
  const document=frame.current?.contentDocument;
  if(!document?.head)return;
  const style=document.createElement('style');style.id='vinafood-dashboard-theme';style.textContent=analyticsTheme;document.head.appendChild(style);
  let mounted=true;
  let invalidLayoutTimer:ReturnType<typeof setTimeout>|undefined;
  const update=()=>{
   if(!mounted)return;
   const grid=document.querySelector('.kbnGrid');
   if(grid){
    const bottom=grid.getBoundingClientRect().bottom+document.documentElement.scrollTop;
    setFrameHeight(Math.ceil(bottom+8));
    if(analyticsLayoutReady(document)){
     if(invalidLayoutTimer){clearTimeout(invalidLayoutTimer);invalidLayoutTimer=undefined;}
     setFrameReady(true);setFrameError('');
    }else{
     setFrameReady(false);
     if(!invalidLayoutTimer)invalidLayoutTimer=setTimeout(()=>{
      if(mounted&&!analyticsLayoutReady(document))setFrameError('Dashboard đang giữ bố cục cũ hoặc chưa tải đủ biểu đồ. Hãy tải lại Dashboard để lấy bản hiện tại.');
     },1500);
    }
   }
   // Dismiss only Kibana's unauthenticated-cluster marketing notification.
   // Authentication remains enforced by the existing application proxy.
   document.querySelectorAll('.euiToast').forEach(toast=>{
    if(toast.textContent?.includes('Your data is not secure'))(toast as HTMLElement).style.display='none';
   });
  };
  const observer=new MutationObserver(update);observer.observe(document.body,{childList:true,subtree:true});
  const resize=new ResizeObserver(update);resize.observe(document.body);
  update();
  const timeout=setTimeout(()=>{if(!analyticsLayoutReady(document))setFrameError('Dashboard chưa tải được đầy đủ. Vui lòng thử tải lại.');},60000);
  cleanupFrame.current=()=>{mounted=false;observer.disconnect();resize.disconnect();clearTimeout(timeout);clearTimeout(invalidLayoutTimer);style.remove();};
 },[]);
 useEffect(()=>()=>cleanupFrame.current(),[]);
 useEffect(()=>{
  if(refresh&&frame.current?.contentWindow){setFrameReady(false);frame.current.contentWindow.location.reload();}
 },[refresh]);
 const reset=()=>{setGroup(undefined);setSender('');setSenderFilter('');setPeriod('30d');setRange(null);setResetToken(value=>value+1);};
 const connected=!!status?.enabled&&status.ready&&status.kibana_ready&&!error&&!frameError;
 const updated=status?.last_seen_at?new Intl.DateTimeFormat('vi-VN',{hour:'2-digit',minute:'2-digit',second:'2-digit',timeZone:'Asia/Ho_Chi_Minh'}).format(new Date(status.last_seen_at)):'—';
 return <div className="analytics-page" ref={container}>
  <div className="analytics-heading brand-hero"><div className="hero-copy"><div className="eyebrow">VNF1FLOUR / KHÔNG GIAN TIN NHẮN</div><h1>Tổng quan tin nhắn Zalo</h1><p className="analytics-subtitle">Theo dõi cuộc trao đổi, nắm bắt hoạt động của các nhóm Zalo.</p></div>
   <div className="analytics-actions"><Button icon={<ReloadOutlined/>} onClick={()=>{setAttempt(v=>v+1);if(frame.current?.contentWindow){setFrameReady(false);frame.current.contentWindow.location.reload();}}}>Làm mới</Button>
    <Button type="primary" className="analytics-fullscreen" aria-label={fullscreen?'Thoát toàn màn hình':'Trình chiếu'} icon={fullscreen?<FullscreenExitOutlined/>:<ExpandOutlined/>} onClick={async()=>{
     try{if(document.fullscreenElement)await document.exitFullscreen();else await container.current?.requestFullscreen();}catch{setFrameError('Trình duyệt chưa cho phép chế độ toàn màn hình.');}
    }}>{fullscreen?'Thoát toàn màn hình':'Trình chiếu'}</Button></div>
  </div>
  <div className="analytics-filterbar"><div className="analytics-filters">
   <Select aria-label="Khoảng thời gian" className="analytics-period" value={period} suffixIcon={<CalendarOutlined/>} onChange={setPeriod} options={[
    {value:'today',label:'Hôm nay'},{value:'7d',label:'7 ngày qua'},{value:'30d',label:'30 ngày qua'},{value:'90d',label:'90 ngày qua'},{value:'custom',label:'Tùy chọn ngày'}]}/>
   {period==='custom'&&<DatePicker.RangePicker className="analytics-custom-range" aria-label="Khoảng ngày tùy chọn" format="DD/MM/YYYY" allowClear={false}
    value={range?[dayjs(range[0]),dayjs(range[1])]:null}
    onChange={dates=>{if(dates?.[0]&&dates[1])setRange([dates[0].format('YYYY-MM-DD')+'T00:00:00+07:00',dates[1].format('YYYY-MM-DD')+'T23:59:59.999+07:00']);}}/>}
   <Select aria-label="Lọc nhóm Zalo" className="analytics-group" placeholder="Tất cả nhóm Zalo" suffixIcon={<TeamOutlined/>} showSearch optionFilterProp="label" allowClear value={group} onChange={setGroup}
    options={groups.map(g=>({value:g.group_id,label:g.display_name}))}/>
   <Input aria-label="Lọc người gửi" className="analytics-sender" placeholder="Tìm người gửi" prefix={<SearchOutlined className="analytics-filter-icon"/>} allowClear value={sender} onChange={e=>setSender(e.target.value)}/>
   <Tooltip title="Chưa có dữ liệu phân loại AI để lọc."><Select aria-label="Lọc phân loại AI" className="analytics-ai" disabled placeholder="Phân loại AI · Chưa có"/></Tooltip>
   <button type="button" className="analytics-clear" onClick={reset}>Đặt lại bộ lọc</button>
  </div>
   <div className="analytics-status" role="status"><span className={'analytics-status-dot'+(error?' is-error':connected?'':' is-pending')}/><span>{error?'Lỗi kết nối':frameError?'Dashboard chưa sẵn sàng':connected?'Đã kết nối':'Đang kết nối'}</span>
    <span className="analytics-status-divider"/><span>Cập nhật {updated}</span><span className="analytics-status-divider"/><span>Tự động 15 giây</span></div>
  </div>
  {error&&<Alert type="error" showIcon message={error} action={<Button onClick={()=>setAttempt(v=>v+1)}>Thử lại</Button>}/>}
  {groupsError&&<Alert type="warning" showIcon message={'Chưa tải được bộ lọc nhóm. '+groupsError} action={<Button onClick={()=>setAttempt(v=>v+1)}>Thử lại</Button>}/>}
  {frameError&&<Alert type="warning" showIcon message={frameError} action={<Button onClick={()=>{setAttempt(value=>value+1);if(frame.current?.contentWindow)frame.current.contentWindow.location.reload();}}>Tải lại Dashboard</Button>}/>}
  {!status&&!error&&<Spin tip="Đang kiểm tra dữ liệu thống kê…"><div style={{height:160}}/></Spin>}
  {status&&!status.enabled&&<Alert type="warning" message="Dịch vụ thống kê chưa được bật."/>}
  {status?.enabled&&(!status.ready||!status.kibana_ready)&&<Alert type="warning" showIcon message="Đang chuẩn bị dữ liệu thống kê"
   description="Hệ thống đang kết nối và đồng bộ dữ liệu. Trang sẽ tự kiểm tra lại; anh/chị có thể tiếp tục xem tin nhắn."/>}
  {status?.enabled&&<section className={'analytics-dashboard'+(frameReady?'':' is-loading')} aria-label="Dashboard tổng quan">
   <div className="analytics-dashboard-wrap">
    {!frameReady&&<div className="analytics-loading"><Spin size="small"/>Đang tải dashboard phân tích…</div>}
    <iframe key={dashboardIdentity} ref={frame} title="Thống kê tin nhắn Kibana" src={src} className="kibana-frame" style={{height:frameHeight}} onLoad={connectFrame} allow="fullscreen"/>
   </div>
  </section>}
  <div className="analytics-footer"><span>Theo lần thu đầu · Giờ Việt Nam · Mỗi tin được đếm một lần. Số tin không phải số sự cố.</span>
   {status&&<a href={status.dashboard_url} target="_blank" rel="noopener noreferrer">Phân tích trong Kibana ↗</a>}</div>
 </div>;
}
