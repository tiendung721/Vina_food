import {useEffect,useState,useCallback,useRef} from 'react';
import {Alert,Avatar,Button,Card,Descriptions,Drawer,Form,Input,Layout,Menu,Modal,Select,Space,Spin,Table,Tag,Typography,message as toast} from 'antd';
import {AppstoreOutlined,MessageOutlined,CloudSyncOutlined,TeamOutlined,AuditOutlined,LogoutOutlined,ReloadOutlined,DownloadOutlined,LockOutlined,SearchOutlined,DeleteOutlined,FileTextOutlined,ClockCircleOutlined} from '@ant-design/icons';
import {api,exportMessages,query,setCSRF} from './api/client';
import type {Collector,ZaloMessage} from './types';
import Groups from './Groups';
import Trash from './Trash';
import Analytics from './Analytics';
const {Header,Sider,Content}=Layout;
const formatTime=(v?:string|null)=>v?new Intl.DateTimeFormat('vi-VN',{dateStyle:'short',timeStyle:'medium',timeZone:'Asia/Ho_Chi_Minh'}).format(new Date(v)):'—';
const statusLabels:Record<string,string>={HEALTHY:'Đang thu thập',READY:'Sẵn sàng',DEGRADED:'Cần kiểm tra',STALE:'Mất tín hiệu tạm thời',OFFLINE:'Ngoại tuyến',NEVER_SEEN:'Chưa kết nối'};
const statusColors:Record<string,string>={HEALTHY:'success',READY:'processing',DEGRADED:'warning',STALE:'warning',OFFLINE:'error',NEVER_SEEN:'default'};
const titles:Record<string,string>={overview:'Tổng quan',messages:'Tin nhắn',collectors:'Giám sát Collector',groups:'Nhóm theo dõi',trash:'Thùng rác',events:'Sự kiện hệ thống',audit:'Nhật ký quản trị'};
const menus=[{key:'overview',icon:<AppstoreOutlined/>,label:'Tổng quan'},{key:'messages',icon:<MessageOutlined/>,label:'Tin nhắn'},
 {key:'groups',icon:<TeamOutlined/>,label:'Nhóm theo dõi'},{key:'collectors',icon:<CloudSyncOutlined/>,label:'Giám sát Collector'},
 {key:'trash',icon:<DeleteOutlined/>,label:'Thùng rác'},{key:'events',icon:<AuditOutlined/>,label:'Sự kiện hệ thống'},{key:'audit',icon:<AuditOutlined/>,label:'Nhật ký quản trị'}];
const messageOrderOptions=[
 {field:'last_collected_at',label:'Thu thập gần nhất'},
 {field:'collected_at',label:'Thu thập lần đầu'},
 {field:'received_at',label:'Server nhận lần đầu'},
 {field:'sent_at_candidate',label:'Giờ gửi ứng viên'}
].flatMap(({field,label})=>[
 {value:'-'+field,label:label+' · Mới trước'},
 {value:field,label:label+' · Cũ trước'}
]);

function Brand(){
 return <div className="brand"><div className="brand-logo-window"><img className="brand-logo" src="/brand/vnf1flour-logo.png" alt="VNF1FLOUR — Tung cánh bay xa" width={214} height={72}/></div><span className="brand-product">ZALO COLLECTOR</span></div>;
}

function Login({onLogin}:{onLogin:(v:any)=>void}){
 const [busy,setBusy]=useState(false);const [error,setError]=useState('');
 return <div className="login"><div className="login-brand"><Brand/>
 <div className="login-copy"><div className="eyebrow">KHÔNG GIAN TIN NHẮN TẬP TRUNG</div><h2>Kết nối cuộc trao đổi.<br/>Giữ trọn thông tin.</h2>
 <p>Thu thập và tra cứu tin nhắn từ nhóm Zalo được theo dõi trong một giao diện quản trị.</p></div></div>
 <Card className="login-card" bordered={false}><div className="eyebrow">CHÀO MỪNG TRỞ LẠI</div><h2>Đăng nhập quản trị</h2><p className="muted">Sử dụng tài khoản được cấp cho hệ thống.</p>
 {error&&<Alert type="error" message={error} showIcon/>}
 <Form layout="vertical" onFinish={async(values)=>{setBusy(true);setError('');try{onLogin(await api('/auth/login',{method:'POST',body:JSON.stringify(values)}));}catch(e){setError((e as Error).message);}finally{setBusy(false);}}}>
 <Form.Item name="username" label="Tên đăng nhập" rules={[{required:true,message:'Nhập tên đăng nhập'}]}><Input autoComplete="username" size="large"/></Form.Item>
 <Form.Item name="password" label="Mật khẩu" rules={[{required:true,message:'Nhập mật khẩu'}]}><Input.Password autoComplete="current-password" size="large"/></Form.Item>
 <Button type="primary" htmlType="submit" block size="large" loading={busy}>Đăng nhập</Button></Form></Card></div>;
}
export default function App(){
 const [user,setUser]=useState<any>(null),[boot,setBoot]=useState(true),[page,setPage]=useState('overview');
 const [data,setData]=useState<any>({items:[],total:0});
 const [collectors,setCollectors]=useState<Collector[]>([]),[groups,setGroups]=useState<any[]>([]);
 const [groupOptions,setGroupOptions]=useState<any[]>([]),[selected,setSelected]=useState<React.Key[]>([]),[deleting,setDeleting]=useState(false);
 const [modal,modalHolder]=Modal.useModal();const [notice,noticeHolder]=toast.useMessage();
 const [loading,setLoading]=useState(false),[error,setError]=useState(''),[refresh,setRefresh]=useState(0);
 const [params,setParams]=useState<Record<string,any>>({page:1,page_size:25,time_field:'last_collected_at',sort:'-last_collected_at'});
 const [detail,setDetail]=useState<ZaloMessage|null>(null),[passwordOpen,setPasswordOpen]=useState(false);
 const [passwordForm]=Form.useForm();const requestSequence=useRef(0);
 const login=useCallback((u:any)=>{setCSRF(u.csrf_token);setUser(u);},[]);
 useEffect(()=>{api('/auth/me').then(login).catch(()=>{}).finally(()=>setBoot(false));const expire=()=>{setUser(null);setCSRF('');};window.addEventListener('session-expired',expire);return()=>window.removeEventListener('session-expired',expire);},[login]);
 useEffect(()=>{
  if(!user||page==='overview')return; let active=true;let inFlight=false;let controller:AbortController|null=null;
  async function load(){
   if(document.hidden||inFlight)return;inFlight=true;controller?.abort();controller=new AbortController();
   const read=(path:string)=>api(path,{signal:controller!.signal});
   const sequence=++requestSequence.current;setLoading(true);
   try{
    const suffix='?'+query(params);
    const [cs,gs]=await Promise.all([read('/collectors'),read('/groups')]);
    let result:any={};
    if(page==='messages')result=await read('/messages'+suffix);
    else if(page==='events')result=await read('/system/events?'+query({page:params.page,code:params.code,severity:params.severity,date_from:params.date_from,date_to:params.date_to}));
    else if(page==='audit')result=await read('/audit-logs?'+query({page:params.page,actor:params.actor,action:params.action,date_from:params.date_from,date_to:params.date_to}));
    if(active&&sequence===requestSequence.current){setCollectors(cs.items);setGroups(gs.items);setGroupOptions(gs.options||gs.items);setData(result);setError('');
     setSelected(ids=>ids.filter(id=>(result.items||[]).some((row:any)=>row.id===id)));
     if(page==='messages'&&!result.items.length&&result.total>0&&params.page>1)setParams(p=>({...p,page:p.page-1}));
    }
   }catch(e){if(active&&sequence===requestSequence.current&&(e as Error).name!=='AbortError')setError((e as Error).message);}
   finally{inFlight=false;if(active&&sequence===requestSequence.current)setLoading(false);}
  }
  load();const timer=setInterval(load,(params.q||params.sender)?10000:2000);return()=>{active=false;controller?.abort();clearInterval(timer);};
 },[user,page,params,refresh]);
 const change=(values:Record<string,any>)=>{setSelected([]);setParams(p=>({...p,...values,page:1}));};
 const trashMessages=(ids:React.Key[])=>modal.confirm({title:'Đưa '+ids.length+' tin nhắn vào thùng rác?',
  content:'Bạn có thể khôi phục hoặc xóa vĩnh viễn trong Thùng rác. Tin gốc trên Zalo vẫn giữ nguyên.',
  okText:'Đưa vào thùng rác',cancelText:'Hủy',okButtonProps:{danger:true},onOk:async()=>{
   setDeleting(true);try{const result=await api('/messages/trash',{method:'POST',body:JSON.stringify({ids})});
    setSelected([]);if(detail&&ids.includes(detail.id))setDetail(null);setRefresh(v=>v+1);notice.success('Đã đưa '+result.changed+' tin vào thùng rác.');
   }catch(e){notice.error((e as Error).message);throw e;}finally{setDeleting(false);}
  }});
 const showDetail=async(record:ZaloMessage)=>{try{setDetail(await api('/messages/'+record.id));}catch(e){toast.error((e as Error).message);}};
 const columns=[{title:'Nội dung tin nhắn',dataIndex:'content_raw',key:'content',render:(v:string,r:ZaloMessage)=><button className="message-link" onClick={()=>showDetail(r)}><span className="preview">{v}</span><span className="message-group">{r.group_name}</span></button>},
 {title:'Người gửi',dataIndex:'sender_name',width:165,render:(v:string|null)=>v||<span className="muted">Không có thông tin</span>},
 {title:'Thu thập gần nhất',dataIndex:'last_collected_at',width:180,render:(v:string|undefined,r:ZaloMessage)=>formatTime(v||r.collected_at)},
 {title:'Nguồn',dataIndex:'collector_id',width:170,render:(v:string)=><Tag>{v}</Tag>}];
 const msgTable=(small=false)=><Table<ZaloMessage> rowKey="id" rowSelection={small?undefined:{selectedRowKeys:selected,onChange:setSelected}} columns={small?columns:[...columns.slice(0,2),{title:'Giờ gửi ứng viên',dataIndex:'sent_at_candidate',width:170,render:formatTime},{title:'Thu thập lần đầu',dataIndex:'collected_at',width:170,render:formatTime},...columns.slice(2),{title:'Thao tác',width:90,render:(_:any,r:ZaloMessage)=><Button danger disabled={deleting} onClick={()=>trashMessages([r.id])}>Xóa</Button>}]} dataSource={data.items||[]} loading={loading}
 pagination={small?false:{current:params.page,pageSize:params.page_size,total:data.total,showSizeChanger:true,showTotal:(n)=>n+' tin',
 pageSizeOptions:[10,25,50,100],onChange:(page,page_size)=>{setSelected([]);setParams(p=>({...p,page,page_size}));}}} scroll={{x:850}}/>;
 const filterBar=<div className="filters">
 <Input.Search placeholder="Tìm trong nội dung tin nhắn…" allowClear enterButton={<SearchOutlined/>} onSearch={(q)=>change({q})} style={{width:300}}/>
 <Select aria-label="Cách tìm nội dung" value={params.search_mode||'all'} onChange={search_mode=>change({search_mode})} style={{width:180}} options={[
 {value:'all',label:'Đủ từ · có/không dấu'},{value:'phrase',label:'Đúng cụm từ'},{value:'literal',label:'Chứa nguyên chuỗi'}]}/>
 <Input placeholder="Người gửi" value={params.sender||''} allowClear onChange={e=>change({sender:e.target.value})} style={{width:170}}/>
 <Select aria-label="Lọc nhóm" placeholder="Tất cả nhóm" allowClear value={params.group_id} onChange={group_id=>change({group_id})} style={{minWidth:230}}
 options={groupOptions.map(g=>({value:g.group_id,label:g.display_name}))}/>
 <div className="date-filter" style={{width:280}}><label htmlFor="message-order">Lọc và sắp xếp theo</label><Select id="message-order" aria-label="Lọc và sắp xếp theo" value={params.sort}
 onChange={sort=>change({sort,time_field:sort.replace(/^-/,'')})} options={messageOrderOptions} style={{width:'100%'}}/></div>
 <label className="date-filter">Từ ngày<Input type="date" value={params.date_from?.slice(0,10)||''} onChange={e=>change({date_from:e.target.value?e.target.value+'T00:00:00+07:00':''})}/></label>
 <label className="date-filter">Đến trước ngày<Input type="date" value={params.date_to?.slice(0,10)||''} onChange={e=>change({date_to:e.target.value?e.target.value+'T00:00:00+07:00':''})}/></label>
 </div>;
 if(boot)return <div className="boot"><Spin size="large"/></div>;
 if(!user)return <Login onLogin={login}/>;
 return <Layout className="app-layout">{modalHolder}{noticeHolder}<Sider className="app-sidebar" width={248} breakpoint="lg" collapsedWidth={70} theme="light"><div className="sidebar-inner">
 <Brand/>
 <nav className="sidebar-navigation" aria-label="Điều hướng chính"><div className="nav-caption">KHÔNG GIAN LÀM VIỆC</div><Menu mode="inline" theme="light" selectedKeys={[page]} items={menus.map(item=>({...item,'aria-label':item.label}))} onClick={e=>{setPage(e.key);setSelected([]);setParams({page:1,page_size:25,time_field:'last_collected_at',sort:'-last_collected_at'});}}/></nav>
 <div className="sidebar-footer"><div className="sider-note"><FileTextOutlined aria-hidden="true"/><div>Thu thập văn bản<span>Chu kỳ thu: 2 phút</span></div></div>
 <div className="sidebar-profile"><Avatar className="profile-avatar">{user.username?.charAt(0).toLocaleUpperCase('vi')||'A'}</Avatar><div className="profile-copy"><strong>Quản trị viên</strong><span>{user.username}</span></div>
 <Button type="text" icon={<LogoutOutlined/>} title="Đăng xuất" aria-label="Đăng xuất" onClick={async()=>{try{await api('/auth/logout',{method:'POST'});setUser(null);setCSRF('');}catch(e){toast.error((e as Error).message);}}}/></div></div></div></Sider>
 <Layout className="workspace"><Header className="header"><div className="header-breadcrumb"><span className="header-label">Không gian làm việc</span><span className="breadcrumb-divider" aria-hidden="true">/</span><strong>{titles[page]}</strong></div><Space size="middle"><span className="header-timezone"><ClockCircleOutlined/> Giờ Việt Nam</span>
 <Button type="text" icon={<LockOutlined/>} title="Đổi mật khẩu" aria-label="Đổi mật khẩu" onClick={()=>setPasswordOpen(true)}/><Avatar className="profile-avatar header-avatar" size={30}>{user.username?.charAt(0).toLocaleUpperCase('vi')||'A'}</Avatar></Space></Header>
 <Content className={'content'+(page==='overview'?' content-overview':'')}>{page!=='overview'&&<div className="page-heading brand-hero"><div className="hero-copy"><div className="eyebrow">VNF1FLOUR / KHÔNG GIAN TIN NHẮN</div><h1>{titles[page]}</h1>
 <p className="muted">{page==='overview'?'Thống kê tin nhắn, lọc dữ liệu và theo dõi xu hướng trên dashboard Kibana.':(params.q||params.sender)?'Kết quả tìm kiếm tự cập nhật mỗi 10 giây.':'Dữ liệu được tải từ hệ thống và cập nhật mỗi 2 giây khi trang đang mở.'}</p></div>
 <Button icon={<ReloadOutlined/>} loading={loading} onClick={()=>setRefresh(v=>v+1)}>Làm mới</Button></div>}
 {page!=='overview'&&error&&<Alert type="error" showIcon message={error} action={<Button onClick={()=>setRefresh(v=>v+1)}>Thử lại</Button>} style={{marginBottom:20}}/>}
 {page==='messages'&&filterBar}
 {page==='overview'&&<Analytics refresh={refresh}/>}
 {page==='messages'&&<Card title={'Danh sách · '+(data.total??0)+' tin'} extra={
 <Button icon={<DownloadOutlined/>} onClick={async()=>{try{const truncated=await exportMessages(params);toast[truncated?'warning':'success'](truncated?'Đã xuất tối đa 10.000 tin. Hãy thu hẹp bộ lọc để lấy đầy đủ.':'Đã xuất dữ liệu JSONL.');}catch(e){toast.error((e as Error).message);}}}>Xuất JSONL</Button>}>
 <Space wrap style={{marginBottom:16}}><span>Đã chọn: {selected.length}</span><Button danger disabled={!selected.length||deleting} aria-describedby={!selected.length?'message-selection-hint':undefined} onClick={()=>trashMessages(selected)}>Xóa tin đã chọn</Button>
 {!selected.length&&<span id="message-selection-hint" className="muted">Chọn tin nhắn trong bảng để xóa.</span>}</Space>{msgTable()}</Card>}
 {page==='collectors'&&<><Alert type="info" showIcon message="Agent và PAD được giám sát riêng. Agent còn chạy chưa có nghĩa đang thu được tin." style={{marginBottom:20}}/>
 {collectors.map(c=><Card key={c.collector_id} title={c.collector_id} extra={<Tag color={statusColors[c.status]}>{statusLabels[c.status]}</Tag>}>
 <Descriptions bordered column={{xs:1,md:2}} items={[
 {key:'pad',label:'Trạng thái PAD',children:c.runtime?.pad_state==='WAITING'?'Chờ lịch':c.runtime?.pad_state||c.heartbeat?.pad_state||'Chưa có dữ liệu'},
 {key:'next',label:'Lượt tiếp theo',children:formatTime(c.runtime?.next_run_at)},
 {key:'launcher',label:'Khởi chạy PAD',children:c.runtime?.launcher_error||'—'},
 {key:'group',label:c.runtime?'Nhóm đang bật theo dõi':'Đã xác minh nhóm',children:c.runtime?c.tracking_group_count:c.heartbeat?.group_verified?'Có':'Chưa'},
 {key:'hb',label:'Heartbeat cuối',children:formatTime(c.last_heartbeat_at)},
 {key:'scan',label:'Quét cuối',children:formatTime(c.runtime?.last_scan_at||c.heartbeat?.last_scan_at)},
 {key:'pending',label:'Chờ gửi',children:c.heartbeat?.outbox_pending??'—'},
 {key:'dead',label:'Lỗi gửi',children:c.heartbeat?.outbox_dead_letter??'—'},
 {key:'diag',label:'Lỗi dữ liệu cần kiểm tra',children:c.heartbeat?.diagnostic_count??'—'},
 {key:'gap',label:'Có thể thiếu đoạn tin',children:c.heartbeat?.possible_gap?'Có cảnh báo':'Chưa có cảnh báo'},
 {key:'err',label:'Lỗi gần nhất',children:c.heartbeat?.last_error_code||'—'}]}/></Card>)}</>}
 {page==='groups'&&<Groups groups={groups} collectors={collectors} onChange={()=>setRefresh(v=>v+1)} onViewMessages={group_id=>{setSelected([]);setPage('messages');setParams({page:1,page_size:25,time_field:'last_collected_at',sort:'-last_collected_at',group_id});}}/>}
 {page==='trash'&&<Trash groupOptions={groupOptions} refresh={refresh} onChange={()=>setRefresh(v=>v+1)}/>}
 {(page==='events'||page==='audit')&&<Card><Space className="record-filters" wrap style={{marginBottom:20}}>
 {page==='events'?<><Input placeholder="Mã lỗi" value={params.code||''} allowClear onChange={e=>change({code:e.target.value})}/><Select placeholder="Mức độ" allowClear style={{width:160}} onChange={severity=>change({severity})} options={['info','warning','error'].map(v=>({value:v,label:v}))}/></>:<><Input placeholder="Người thực hiện" allowClear onChange={e=>change({actor:e.target.value})}/><Input placeholder="Thao tác" allowClear onChange={e=>change({action:e.target.value})}/></>}
 <label className="date-filter">Từ ngày<Input type="date" value={params.date_from?.slice(0,10)||''} onChange={e=>change({date_from:e.target.value?e.target.value+'T00:00:00+07:00':''})}/></label>
 <label className="date-filter">Đến trước ngày<Input type="date" value={params.date_to?.slice(0,10)||''} onChange={e=>change({date_to:e.target.value?e.target.value+'T00:00:00+07:00':''})}/></label>
 </Space><Table rowKey="id" dataSource={data.items||[]} loading={loading} scroll={{x:700}} pagination={{current:params.page,pageSize:50,total:data.total,onChange:page=>setParams(p=>({...p,page}))}} columns={page==='events'?[
 {title:'Thời gian',dataIndex:'created_at',render:formatTime},{title:'Mã sự kiện',dataIndex:'code'},{title:'Mức độ',dataIndex:'severity',render:(v:string)=><Tag color={v==='error'?'error':v==='warning'?'warning':'default'}>{v}</Tag>},{title:'Collector',dataIndex:'collector_id'}]:[
 {title:'Thời gian',dataIndex:'created_at',render:formatTime},{title:'Người thực hiện',dataIndex:'actor'},{title:'Thao tác',dataIndex:'action'},{title:'Đối tượng',dataIndex:'object_id'}]}/></Card>}
 </Content></Layout>
 <Drawer title="Chi tiết tin nhắn" open={!!detail} onClose={()=>setDetail(null)} width={Math.min(window.innerWidth,720)}>
 {detail&&<><Tag color="cyan">Văn bản gốc</Tag><div className="raw-text">{detail.content_raw}</div><Descriptions column={1} bordered size="small" items={[
 {key:'sender',label:'Người gửi',children:detail.sender_name||'Không có thông tin'},{key:'group',label:'Nhóm',children:detail.group_name},
 {key:'sent',label:'Giờ gửi ứng viên',children:formatTime(detail.sent_at_candidate)},{key:'tsrc',label:'Nguồn thời gian',children:detail.timestamp_source},
 {key:'display',label:'Giờ hiển thị trên Zalo',children:detail.display_time||'Không đọc được'},
 {key:'last_collected',label:'Thu thập gần nhất',children:formatTime(detail.last_collected_at||detail.collected_at)},
 {key:'collected',label:'Thu thập lần đầu',children:formatTime(detail.collected_at)},{key:'received',label:'Server nhận lần đầu',children:formatTime(detail.received_at)},
 {key:'event',label:'Event ID',children:<Typography.Text copyable>{detail.event_id}</Typography.Text>},{key:'frame',label:'Frame ID',children:detail.frame_id||'—'},
 {key:'identity',label:'Chất lượng định danh',children:detail.identity_quality},{key:'quote',label:'Có trích dẫn',children:detail.has_quote===null?'Chưa xác định':detail.has_quote?'Có':'Không'},
 {key:'media',label:'Có media',children:detail.has_media===null?'Chưa xác định':detail.has_media?'Có':'Không'}]}/></>}
 </Drawer>
 <Modal title="Đổi mật khẩu" open={passwordOpen} onCancel={()=>setPasswordOpen(false)} onOk={()=>passwordForm.submit()} destroyOnClose>
 <Form form={passwordForm} layout="vertical" onFinish={async(values)=>{try{await api('/auth/change-password',{method:'POST',body:JSON.stringify(values)});toast.success('Đã đổi mật khẩu và thu hồi các phiên khác.');passwordForm.resetFields();setPasswordOpen(false);}catch(e){toast.error((e as Error).message);}}}>
 <Form.Item name="current_password" label="Mật khẩu hiện tại" rules={[{required:true}]}><Input.Password autoComplete="current-password"/></Form.Item>
 <Form.Item name="new_password" label="Mật khẩu mới (ít nhất 14 ký tự)" rules={[{required:true,min:14}]}><Input.Password autoComplete="new-password"/></Form.Item></Form></Modal>
 </Layout>;
}
