import {useEffect,useState} from 'react';
import {Alert,Button,Card,Input,Modal,Select,Space,Table,Tabs,message} from 'antd';
import type {Key} from 'react';
import {api,query} from './api/client';

const time=(v:string)=>v?new Intl.DateTimeFormat('vi-VN',{dateStyle:'short',timeStyle:'medium',timeZone:'Asia/Ho_Chi_Minh'}).format(new Date(v)):'—';

export default function Trash({groupOptions,refresh,onChange}:{groupOptions:any[];refresh:number;onChange:()=>void}) {
 const [kind,setKind]=useState('messages'),[params,setParams]=useState<any>({page:1,page_size:25});
 const [data,setData]=useState<any>({items:[],total:0}),[selected,setSelected]=useState<Key[]>([]);
 const [pending,setPending]=useState(0),[busy,setBusy]=useState(false),[error,setError]=useState(''),[reload,setReload]=useState(0);
 const [cleanupStatus,setCleanupStatus]=useState<any>({});
 const [modal,modalHolder]=Modal.useModal(),[notice,noticeHolder]=message.useMessage();
 useEffect(()=>{
  let active=true,inFlight=false;const controller=new AbortController();
  async function load(){
   if(document.hidden||inFlight)return;inFlight=true;
   try {
    const [list,status]=await Promise.all([api('/trash/'+kind+'?'+query(params),{signal:controller.signal}),api('/trash/cleanup',{signal:controller.signal})]);
    if(active){setData(list);setPending(status.pending_count);setCleanupStatus(status);setError('');
     setSelected(ids=>ids.filter(id=>list.items.some((row:any)=>(kind==='groups'?row.group_id:row.id)===id)));
     if(!list.items.length&&list.total>0&&params.page>1)setParams((p:any)=>({...p,page:p.page-1}));
    }
   }catch(e){if(active&&(e as Error).name!=='AbortError')setError((e as Error).message);}
   finally{inFlight=false;}
  }
  void load();const timer=setInterval(load,2000);
  return()=>{active=false;controller.abort();clearInterval(timer);};
 },[kind,params,refresh,reload]);
 const act=(ids:Key[],action:'restore'|'purge')=>{
  const permanent=action==='purge',groups=kind==='groups';
  modal.confirm({title:(permanent?'Xóa vĩnh viễn ':'Khôi phục ')+ids.length+(groups?' nhóm?':' tin nhắn?'),
   content:groups?(permanent?'Chỉ xóa cấu hình nhóm khỏi hệ thống. Tin đã thu vẫn được giữ lại. Không thể khôi phục cấu hình này.':
    'Nhóm được khôi phục với theo dõi đang tắt. Bạn có thể bật lại bất cứ lúc nào.'):
    (permanent?'Nội dung tin sẽ bị xóa khỏi cơ sở dữ liệu và các bản lưu do bộ thu quản lý khi máy thu kết nối. Sau đó chỉ có thể yêu cầu Thu lại từ Zalo nếu tin gốc còn truy cập được.':
    'Tin được đưa trở lại danh sách Tin nhắn.'),
   okText:permanent?'Xóa vĩnh viễn':'Khôi phục',cancelText:'Hủy',okButtonProps:{danger:permanent},
   onOk:async()=>{
    setBusy(true);try {
     const result=await api('/trash/'+kind+'/'+action,{method:'POST',body:JSON.stringify({ids})});
     setSelected([]);setReload(v=>v+1);onChange();
     notice.success((permanent?'Đã xóa vĩnh viễn ':'Đã khôi phục ')+result.changed+(groups?' nhóm.':' tin nhắn.'));
    }catch(e){notice.error((e as Error).message);throw e;}finally{setBusy(false);}
   }});
 };
 const change=(values:any)=>{setSelected([]);setParams((p:any)=>({...p,...values,page:1}));};
 return <>{modalHolder}{noticeHolder}
  <Alert type="info" showIcon message="Dữ liệu trong thùng rác được giữ đến khi bạn xóa vĩnh viễn. Xóa nhóm luôn giữ lại tin đã thu." style={{marginBottom:16}}/>
  {pending>0&&<Alert type="warning" showIcon message={`${pending} tin đã xóa trên server, đang chờ máy thu hoàn tất dọn bản lưu. ${cleanupStatus.backup_pending_count?'Có bản sao trong backup cần người vận hành xử lý riêng.':cleanupStatus.error_count?'Máy thu gặp lỗi dọn dữ liệu và sẽ thử lại. Kiểm tra quyền truy cập file nếu lỗi tiếp tục.':'Giữ Agent chạy để tiếp tục.'}`} style={{marginBottom:16}}/>}
  {error&&<Alert type="error" showIcon message={error} style={{marginBottom:16}}/>}
  <Card><Tabs activeKey={kind} onChange={key=>{setKind(key);setSelected([]);setParams({page:1,page_size:25});}}
   items={[{key:'messages',label:'Tin nhắn đã xóa'},{key:'groups',label:'Nhóm đã xóa'}]}/>
   {kind==='messages'&&<Space className="trash-filters" wrap style={{marginBottom:16}}>
    <Input.Search placeholder="Tìm tin trong thùng rác" allowClear onSearch={q=>change({q})} style={{width:280}}/>
    <Select aria-label="Lọc nhóm trong thùng rác" placeholder="Tất cả nhóm" allowClear value={params.group_id}
     options={groupOptions.map(g=>({value:g.group_id,label:g.display_name}))} onChange={group_id=>change({group_id})} style={{minWidth:230}}/>
   </Space>}
   <Space wrap style={{display:'flex',marginBottom:16}}><span>Đã chọn: {selected.length}</span>
    <Button disabled={!selected.length||busy} onClick={()=>act(selected,'restore')}>Khôi phục đã chọn</Button>
    <Button danger disabled={!selected.length||busy} onClick={()=>act(selected,'purge')}>Xóa vĩnh viễn đã chọn</Button>
   </Space>
   <Table<any> rowKey={kind==='groups'?'group_id':'id'} dataSource={data.items} loading={busy}
    rowSelection={{selectedRowKeys:selected,onChange:setSelected}}
    pagination={{current:params.page,pageSize:params.page_size,total:data.total,showSizeChanger:true,pageSizeOptions:[10,25,50,100],
     onChange:(page,page_size)=>{setSelected([]);setParams((p:any)=>({...p,page,page_size}));}}} scroll={{x:900}}
    columns={[...(kind==='groups'?[
     {title:'Nhóm',dataIndex:'display_name',render:(value:string,row:any)=><><strong>{value}</strong><div className="muted">{row.zalo_group_name}</div></>},
     {title:'Máy thu',dataIndex:'collector_id'}]:[
     {title:'Nội dung tin nhắn',dataIndex:'content_raw',render:(value:string,row:any)=><><div className="raw-text" style={{margin:0}}>{value}</div><span className="muted">{row.group_name}</span></>},
     {title:'Người gửi',dataIndex:'sender_name',render:(v:string)=>v||'Không có thông tin'}]),
     {title:'Đã xóa lúc',dataIndex:'deleted_at',width:180,render:time},
     {title:'Thao tác',width:240,render:(_:any,row:any)=><Space wrap>
      <Button disabled={busy} onClick={()=>act([kind==='groups'?row.group_id:row.id],'restore')}>Khôi phục</Button>
      <Button danger disabled={busy} onClick={()=>act([kind==='groups'?row.group_id:row.id],'purge')}>Xóa vĩnh viễn</Button></Space>} ]}/>
  </Card></>;
}
