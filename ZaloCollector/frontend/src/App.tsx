import {useEffect,useState,useCallback,useRef} from 'react';
import {Alert,App as AntApp,Button,Card,Col,Descriptions,Drawer,Empty,Form,Input,Layout,Menu,Modal,Row,Select,Space,Spin,Statistic,Switch,Table,Tag,Typography,message as toast} from 'antd';
import {AppstoreOutlined,MessageOutlined,CloudSyncOutlined,TeamOutlined,AuditOutlined,LogoutOutlined,ReloadOutlined,DownloadOutlined,LockOutlined,SearchOutlined} from '@ant-design/icons';
import {api,exportMessages,query,setCSRF} from './api/client';
import type {Collector,ZaloMessage} from './types';
const {Header,Sider,Content}=Layout;
const formatTime=(v?:string|null)=>v?new Intl.DateTimeFormat('vi-VN',{dateStyle:'short',timeStyle:'medium',timeZone:'Asia/Ho_Chi_Minh'}).format(new Date(v)):'—';
const statusLabels:Record<string,string>={HEALTHY:'Đang thu thập',DEGRADED:'Cần kiểm tra',STALE:'Mất tín hiệu tạm thời',OFFLINE:'Ngoại tuyến',NEVER_SEEN:'Chưa kết nối'};
const statusColors:Record<string,string>={HEALTHY:'success',DEGRADED:'warning',STALE:'warning',OFFLINE:'error',NEVER_SEEN:'default'};
const titles:Record<string,string>={overview:'Tổng quan',messages:'Tin nhắn',collectors:'Giám sát Collector',groups:'Nhóm theo dõi',events:'Sự kiện hệ thống',audit:'Nhật ký quản trị'};
const menus=[{key:'overview',icon:<AppstoreOutlined/>,label:'Tổng quan'},{key:'messages',icon:<MessageOutlined/>,label:'Tin nhắn'},
 {key:'collectors',icon:<CloudSyncOutlined/>,label:'Giám sát Collector'},{key:'groups',icon:<TeamOutlined/>,label:'Nhóm theo dõi'},
 {key:'events',icon:<AuditOutlined/>,label:'Sự kiện hệ thống'},{key:'audit',icon:<AuditOutlined/>,label:'Nhật ký quản trị'}];

function Login({onLogin}:{onLogin:(v:any)=>void}){
 const [busy,setBusy]=useState(false);const [error,setError]=useState('');
 return <div className="login"><div className="login-brand"><span className="brand-icon">V</span><h1>VINAFOOD</h1>
 <p>Không gian tin nhắn tập trung</p><div className="login-copy"><h2>Kết nối cuộc trao đổi.<br/>Giữ trọn thông tin.</h2>
 <p>Thu thập và tra cứu tin nhắn từ nhóm Zalo được theo dõi trong một giao diện quản trị.</p></div></div>
 <Card className="login-card" bordered={false}><Tag color="cyan">ZALO COLLECTOR</Tag><h2>Đăng nhập quản trị</h2><p className="muted">Sử dụng tài khoản được cấp cho hệ thống.</p>
 {error&&<Alert type="error" message={error} showIcon/>}
 <Form layout="vertical" onFinish={async(values)=>{setBusy(true);setError('');try{onLogin(await api('/auth/login',{method:'POST',body:JSON.stringify(values)}));}catch(e){setError((e as Error).message);}finally{setBusy(false);}}}>
 <Form.Item name="username" label="Tên đăng nhập" rules={[{required:true,message:'Nhập tên đăng nhập'}]}><Input autoComplete="username" size="large"/></Form.Item>
 <Form.Item name="password" label="Mật khẩu" rules={[{required:true,message:'Nhập mật khẩu'}]}><Input.Password autoComplete="current-password" size="large"/></Form.Item>
 <Button type="primary" htmlType="submit" block size="large" loading={busy}>Đăng nhập</Button></Form></Card></div>;
}
export default function App(){
 const [user,setUser]=useState<any>(null),[boot,setBoot]=useState(true),[page,setPage]=useState('overview');
 const [data,setData]=useState<any>({items:[],total:0}),[overview,setOverview]=useState<any>({}),[timeline,setTimeline]=useState<any[]>([]);
 const [collectors,setCollectors]=useState<Collector[]>([]),[groups,setGroups]=useState<any[]>([]);
 const [loading,setLoading]=useState(false),[error,setError]=useState(''),[refresh,setRefresh]=useState(0);
 const [params,setParams]=useState<Record<string,any>>({page:1,page_size:25,time_field:'last_collected_at',sort:'-last_collected_at'});
 const [detail,setDetail]=useState<ZaloMessage|null>(null),[passwordOpen,setPasswordOpen]=useState(false);
 const [passwordForm]=Form.useForm();const requestSequence=useRef(0);
 const login=useCallback((u:any)=>{setCSRF(u.csrf_token);setUser(u);},[]);
 useEffect(()=>{api('/auth/me').then(login).catch(()=>{}).finally(()=>setBoot(false));const expire=()=>{setUser(null);setCSRF('');};window.addEventListener('session-expired',expire);return()=>window.removeEventListener('session-expired',expire);},[login]);
 useEffect(()=>{
  if(!user)return; let active=true;let controller:AbortController|null=null;
  async function load(){
   if(document.hidden)return;controller?.abort();controller=new AbortController();
   const read=(path:string)=>api(path,{signal:controller!.signal});
   const sequence=++requestSequence.current;setLoading(true);
   try{
    const suffix='?'+query(params);
    const [cs,gs]=await Promise.all([read('/collectors'),read('/groups')]);
    let result:any={};let stats:any={};let times:any=[];
    if(page==='overview'){[stats,times]=await Promise.all([read('/statistics/overview'+suffix),read('/statistics/timeline'+suffix)]);result=await read('/messages?'+query({...params,page:1,page_size:5}));}
    else if(page==='messages')result=await read('/messages'+suffix);
    else if(page==='events')result=await read('/system/events?'+query({page:params.page,code:params.code,severity:params.severity,date_from:params.date_from,date_to:params.date_to}));
    else if(page==='audit')result=await read('/audit-logs?'+query({page:params.page,actor:params.actor,action:params.action,date_from:params.date_from,date_to:params.date_to}));
    if(active&&sequence===requestSequence.current){setCollectors(cs.items);setGroups(gs.items);setData(result);setOverview(stats);setTimeline(times.items||[]);setError('');}
   }catch(e){if(active&&sequence===requestSequence.current&&(e as Error).name!=='AbortError')setError((e as Error).message);}
   finally{if(active&&sequence===requestSequence.current)setLoading(false);}
  }
  load();const timer=setInterval(load,10000);return()=>{active=false;controller?.abort();clearInterval(timer);};
 },[user,page,params,refresh]);
 const change=(values:Record<string,any>)=>setParams(p=>({...p,...values,page:1}));
 const showDetail=async(record:ZaloMessage)=>{try{setDetail(await api('/messages/'+record.id));}catch(e){toast.error((e as Error).message);}};
 const columns=[{title:'Nội dung tin nhắn',dataIndex:'content_raw',key:'content',render:(v:string,r:ZaloMessage)=><button className="message-link" onClick={()=>showDetail(r)}><span className="preview">{v}</span><span className="message-group">{r.group_name}</span></button>},
 {title:'Người gửi',dataIndex:'sender_name',width:165,render:(v:string|null)=>v||<span className="muted">Không có thông tin</span>},
 {title:'Thu thập gần nhất',dataIndex:'last_collected_at',width:180,render:(v:string|undefined,r:ZaloMessage)=>formatTime(v||r.collected_at)},
 {title:'Nguồn',dataIndex:'collector_id',width:170,render:(v:string)=><Tag>{v}</Tag>}];
 const msgTable=(small=false)=><Table<ZaloMessage> rowKey="id" columns={small?columns:[...columns.slice(0,2),{title:'Giờ gửi ứng viên',dataIndex:'sent_at_candidate',width:170,render:formatTime},{title:'Thu thập lần đầu',dataIndex:'collected_at',width:170,render:formatTime},...columns.slice(2)]} dataSource={data.items||[]} loading={loading}
 pagination={small?false:{current:params.page,pageSize:params.page_size,total:data.total,showSizeChanger:true,showTotal:(n)=>n+' tin',
 onChange:(page,page_size)=>setParams(p=>({...p,page,page_size}))}} scroll={{x:850}}/>;
 const filterBar=<div className="filters">
 <Input.Search placeholder="Tìm trong nội dung tin nhắn…" allowClear enterButton={<SearchOutlined/>} onSearch={(q)=>change({q})} style={{width:300}}/>
 <Input placeholder="Người gửi" value={params.sender||''} allowClear onChange={e=>change({sender:e.target.value})} style={{width:170}}/>
 <Select aria-label="Lọc nhóm" placeholder="Tất cả nhóm" allowClear value={params.group_id} onChange={group_id=>change({group_id})} style={{minWidth:230}}
 options={groups.map(g=>({value:g.group_id,label:g.display_name}))}/>
 <Select aria-label="Trường thời gian" value={params.time_field} onChange={time_field=>change({time_field})} options={[
 {value:'last_collected_at',label:'Theo thu thập gần nhất'},{value:'received_at',label:'Theo server nhận lần đầu'},{value:'collected_at',label:'Theo thu thập lần đầu'},{value:'sent_at_candidate',label:'Theo giờ gửi ứng viên'}]} style={{width:220}}/>
 <label className="date-filter">Từ ngày<Input type="date" value={params.date_from?.slice(0,10)||''} onChange={e=>change({date_from:e.target.value?e.target.value+'T00:00:00+07:00':''})}/></label>
 <label className="date-filter">Đến trước ngày<Input type="date" value={params.date_to?.slice(0,10)||''} onChange={e=>change({date_to:e.target.value?e.target.value+'T00:00:00+07:00':''})}/></label>
 </div>;
 if(boot)return <div className="boot"><Spin size="large"/></div>;
 if(!user)return <Login onLogin={login}/>;
 const pending=collectors.reduce((n,c)=>n+(c.heartbeat?.outbox_pending||0),0);
 const dead=collectors.reduce((n,c)=>n+(c.heartbeat?.outbox_dead_letter||0),0);
 return <Layout className="app-layout"><Sider width={240} breakpoint="lg" collapsedWidth={70}>
 <div className="brand"><span className="brand-icon">V</span><div><strong>VINAFOOD</strong><small>Zalo Collector</small></div></div>
 <div className="nav-caption">KHÔNG GIAN LÀM VIỆC</div><Menu mode="inline" theme="dark" selectedKeys={[page]} items={menus.map(item=>({...item,'aria-label':item.label}))} onClick={e=>{setPage(e.key);setParams({page:1,page_size:25,time_field:'last_collected_at',sort:'-last_collected_at'});}}/>
 <div className="sider-note">Thu thập văn bản<br/><span>Nhóm PWS · Phiên bản 2.0</span></div></Sider>
 <Layout><Header className="header"><span className="header-label">Không gian tin nhắn</span><Space><Tag color="cyan">Giờ Việt Nam</Tag><span>{user.username}</span>
 <Button icon={<LockOutlined/>} title="Đổi mật khẩu" aria-label="Đổi mật khẩu" onClick={()=>setPasswordOpen(true)}/>
 <Button icon={<LogoutOutlined/>} onClick={async()=>{try{await api('/auth/logout',{method:'POST'});setUser(null);setCSRF('');}catch(e){toast.error((e as Error).message);}}}>Đăng xuất</Button></Space></Header>
 <Content className="content"><div className="page-heading"><div><div className="eyebrow">VINAFOOD / {titles[page].toLocaleUpperCase('vi')}</div><h1>{titles[page]}</h1>
 <p className="muted">{page==='overview'?'Theo dõi tin nhắn và tình trạng kết nối của bộ thu.':'Dữ liệu được tải từ hệ thống và cập nhật mỗi 10 giây khi trang đang mở.'}</p></div>
 <Button icon={<ReloadOutlined/>} loading={loading} onClick={()=>setRefresh(v=>v+1)}>Làm mới</Button></div>
 {error&&<Alert type="error" showIcon message={error} action={<Button onClick={()=>setRefresh(v=>v+1)}>Thử lại</Button>} style={{marginBottom:20}}/>}
 {(page==='overview'||page==='messages')&&filterBar}
 {page==='overview'&&<><Row gutter={[16,16]} className="stats"><Col xs={24} sm={12} xl={6}><Card><Statistic title="Tổng tin theo bộ lọc" value={overview.total??'—'}/><span className="stat-note">Bản ghi duy nhất đã lưu trên server</span></Card></Col>
 <Col xs={24} sm={12} xl={6}><Card><Statistic title="Tin hôm nay theo bộ lọc" value={overview.today??'—'}/><span className="stat-note">Theo trường thời gian đang chọn</span></Card></Col>
 <Col xs={24} sm={12} xl={6}><Card><Statistic title="Chờ đồng bộ" value={pending}/><span className="stat-note">Tại heartbeat gần nhất của Agent</span></Card></Col>
 <Col xs={24} sm={12} xl={6}><Card><Statistic title="Lỗi gửi cần xử lý" value={dead}/><span className="stat-note">Dữ liệu vẫn được giữ tại máy thu</span></Card></Col></Row>
 <Row gutter={[20,20]}><Col xs={24} xl={15}><Card title="Số tin theo ngày" extra={<span className="muted">Tối đa 366 ngày hiển thị</span>}>
 {timeline.length?<div className="timeline">{timeline.map(t=><div className="timeline-row" key={t.date||'null'}><span>{t.date||'Thiếu thời gian'}</span><div className="bar-track"><div className="bar" style={{width:(t.count/Math.max(...timeline.map(x=>x.count))*100)+'%'}}/></div><strong>{t.count}</strong></div>)}</div>:<Empty description="Chưa có tin trong khoảng thời gian này"/>}
 <p className="muted">Mặc định biểu đồ hiển thị 30 ngày gần nhất. Tin thiếu thời gian: {overview.missing_time??0}.</p></Card></Col>
 <Col xs={24} xl={9}><Card title="Kết nối bộ thu">{collectors.map(c=><div className="collector-summary" key={c.collector_id}><Space><CloudSyncOutlined/><strong>{c.collector_id}</strong></Space>
 <Tag color={statusColors[c.status]}>{statusLabels[c.status]}</Tag><p className="muted">Quét cuối: {formatTime(c.heartbeat?.last_scan_at)}</p>
 {c.heartbeat?.last_error_code&&<Alert type="warning" message={c.heartbeat.last_error_code}/>}</div>)}</Card></Col></Row>
 <Card className="section-card" title="Tin nhắn thu thập gần đây" extra={<Button type="link" onClick={()=>setPage('messages')}>Xem danh sách</Button>}>{msgTable(true)}</Card>
 <p className="updated">Cập nhật số liệu: {formatTime(overview.updated_at)}</p></>}
 {page==='messages'&&<Card title={'Danh sách · '+(data.total??0)+' tin'} extra={<Space><Select aria-label="Sắp xếp" value={params.sort} onChange={sort=>change({sort})} style={{width:210}} options={[
 {value:'-last_collected_at',label:'Thu gần nhất: mới trước'},{value:'last_collected_at',label:'Thu gần nhất: cũ trước'},{value:'-received_at',label:'Server nhận: mới trước'},{value:'received_at',label:'Server nhận: cũ trước'},{value:'-sent_at_candidate',label:'Giờ gửi ứng viên: mới trước'}]}/>
 <Button icon={<DownloadOutlined/>} onClick={async()=>{try{const truncated=await exportMessages(params);toast[truncated?'warning':'success'](truncated?'Đã xuất tối đa 10.000 tin. Hãy thu hẹp bộ lọc để lấy đầy đủ.':'Đã xuất dữ liệu JSONL.');}catch(e){toast.error((e as Error).message);}}}>Xuất JSONL</Button></Space>}>{msgTable()}</Card>}
 {page==='collectors'&&<><Alert type="info" showIcon message="Agent và PAD được giám sát riêng. Agent còn chạy chưa có nghĩa đang thu được tin." style={{marginBottom:20}}/>
 {collectors.map(c=><Card key={c.collector_id} title={c.collector_id} extra={<Tag color={statusColors[c.status]}>{statusLabels[c.status]}</Tag>}>
 <Descriptions bordered column={{xs:1,md:2}} items={[
 {key:'pad',label:'Trạng thái PAD',children:c.heartbeat?.pad_state||'Chưa có dữ liệu'},
 {key:'group',label:'Đã xác minh nhóm',children:c.heartbeat?.group_verified?'Có':'Chưa'},
 {key:'hb',label:'Heartbeat cuối',children:formatTime(c.last_heartbeat_at)},
 {key:'scan',label:'Quét cuối',children:formatTime(c.heartbeat?.last_scan_at)},
 {key:'pending',label:'Chờ gửi',children:c.heartbeat?.outbox_pending??'—'},
 {key:'dead',label:'Lỗi gửi',children:c.heartbeat?.outbox_dead_letter??'—'},
 {key:'diag',label:'Lỗi dữ liệu cần kiểm tra',children:c.heartbeat?.diagnostic_count??'—'},
 {key:'gap',label:'Có thể thiếu đoạn tin',children:c.heartbeat?.possible_gap?'Có cảnh báo':'Chưa có cảnh báo'},
 {key:'err',label:'Lỗi gần nhất',children:c.heartbeat?.last_error_code||'—'}]}/></Card>)}</>}
 {page==='groups'&&<><Alert type="info" showIcon message="Thay đổi tên tại đây cần cập nhật cấu hình Windows tương ứng. Bật/tắt nhận dữ liệu trên server không điều khiển PAD." style={{marginBottom:20}}/>
 <Table rowKey="group_id" dataSource={groups} pagination={false} columns={[
 {title:'Mã nhóm',dataIndex:'group_id'},{title:'Tên hiển thị',dataIndex:'display_name',render:(name:string,g:any)=><Typography.Text editable={{onChange:async(display_name)=>{try{await api('/groups/'+g.group_id,{method:'PATCH',body:JSON.stringify({display_name})});setRefresh(v=>v+1);}catch(e){toast.error((e as Error).message);}}}}>{name}</Typography.Text>},
 {title:'Nhận dữ liệu',dataIndex:'enabled',render:(enabled:boolean,g:any)=><Switch checked={enabled} checkedChildren="Bật" unCheckedChildren="Tắt" onChange={value=>Modal.confirm({title:value?'Bật nhận dữ liệu nhóm?':'Tạm dừng nhận dữ liệu nhóm?',content:'Agent giữ dữ liệu chờ nếu server từ chối nhận. PAD không tự dừng.',onOk:async()=>{await api('/groups/'+g.group_id,{method:'PATCH',body:JSON.stringify({enabled:value})});setRefresh(v=>v+1);}})}/>},
 {title:'Phiên bản mapping',dataIndex:'revision'}]}/></>}
 {(page==='events'||page==='audit')&&<Card><Space wrap style={{marginBottom:20}}>
 {page==='events'?<><Input placeholder="Mã lỗi" value={params.code||''} allowClear onChange={e=>change({code:e.target.value})}/><Select placeholder="Mức độ" allowClear style={{width:160}} onChange={severity=>change({severity})} options={['info','warning','error'].map(v=>({value:v,label:v}))}/></>:<><Input placeholder="Người thực hiện" allowClear onChange={e=>change({actor:e.target.value})}/><Input placeholder="Thao tác" allowClear onChange={e=>change({action:e.target.value})}/></>}
 <label className="date-filter">Từ ngày<Input type="date" value={params.date_from?.slice(0,10)||''} onChange={e=>change({date_from:e.target.value?e.target.value+'T00:00:00+07:00':''})}/></label>
 <label className="date-filter">Đến trước ngày<Input type="date" value={params.date_to?.slice(0,10)||''} onChange={e=>change({date_to:e.target.value?e.target.value+'T00:00:00+07:00':''})}/></label>
 </Space><Table rowKey="id" dataSource={data.items||[]} loading={loading} pagination={{current:params.page,pageSize:50,total:data.total,onChange:page=>setParams(p=>({...p,page}))}} columns={page==='events'?[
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
