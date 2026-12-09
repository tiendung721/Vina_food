import {useEffect,useState} from 'react';
import {Alert,Button,Modal,Space,Table,Tag,message} from 'antd';
import type {Key} from 'react';
import {api} from './api/client';

const labels:Record<string,string>={PREPARING:'Đang tạo yêu cầu',QUEUED:'Chờ máy thu',RUNNING:'Đang tìm trên Zalo',SCANNED:'Đã tìm xong',
 SENDING:'Đang đồng bộ',COMPLETED:'Đã thu lại đầy đủ',PARTIAL:'Chưa thu lại đủ',ERROR:'Cần kiểm tra'};
const time=(v?:string)=>v?new Intl.DateTimeFormat('vi-VN',{dateStyle:'short',timeStyle:'medium',timeZone:'Asia/Ho_Chi_Minh'}).format(new Date(v)):'—';

export default function Recovery({group,onClose,onChange}:{group:{group_id:string;display_name:string};onClose:()=>void;onChange:()=>void}) {
 const [data,setData]=useState<any>({items:[],total:0}),[requests,setRequests]=useState<any[]>([]);
 const [page,setPage]=useState(1),[pageSize,setPageSize]=useState(25),[selected,setSelected]=useState<Key[]>([]),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const [reload,setReload]=useState(0),[notice,holder]=message.useMessage();
 useEffect(()=>{
  let active=true,inFlight=false;const controller=new AbortController();
  const load=async()=>{
   if(inFlight||document.hidden)return;inFlight=true;
   try{
    const [list,jobs]=await Promise.all([api(`/groups/${group.group_id}/recovery-candidates?page=${page}&page_size=${pageSize}`,{signal:controller.signal}),
     api(`/groups/${group.group_id}/recoveries`,{signal:controller.signal})]);
    if(active){setData(list);setRequests(jobs.items);setError('');setSelected(ids=>ids.filter(id=>list.items.some((x:any)=>x.message_id===id)));}
   }catch(e){if(active&&(e as Error).name!=='AbortError')setError((e as Error).message);}
   finally{inFlight=false;}
  };
  void load();const timer=setInterval(load,2000);return()=>{active=false;controller.abort();clearInterval(timer);};
 },[group.group_id,page,pageSize,reload]);
 const pending=requests.some(x=>['PREPARING','QUEUED','RUNNING','SENDING'].includes(x.state));
 const submit=async()=>{
  setBusy(true);try{
   await api(`/groups/${group.group_id}/recoveries`,{method:'POST',body:JSON.stringify({ids:selected})});
   setSelected([]);setReload(x=>x+1);onChange();notice.success('Đã xếp lịch thu lại các tin được chọn.');
  }catch(e){notice.error((e as Error).message);}finally{setBusy(false);}
 };
 return <Modal open title={'Thu lại từ Zalo — '+group.display_name} onCancel={onClose} footer={<Button onClick={onClose}>Đóng</Button>} width={900}>
  {holder}<Alert type="info" showIcon style={{marginBottom:16}} message="Tin còn trong thùng rác có thể khôi phục trực tiếp tại Thùng rác. Danh sách dưới đây chỉ gồm tin đã xóa vĩnh viễn; PAD sẽ tìm lại trên Zalo mà không đổi mốc thu tin mới."/>
  {error&&<Alert type="error" message={error} style={{marginBottom:16}}/>}
  <Space style={{marginBottom:12}}><span>Đã chọn: {selected.length}</span>
   <Button type="primary" loading={busy} disabled={!selected.length||pending} onClick={()=>void submit()}>Thu lại các tin đã chọn</Button></Space>
  <Table<any> size="small" rowKey="message_id" dataSource={data.items} locale={{emptyText:'Không có tin đã xóa vĩnh viễn cần thu lại'}}
   rowSelection={{selectedRowKeys:selected,onChange:setSelected}}
   pagination={{current:page,total:data.total,pageSize,showSizeChanger:true,pageSizeOptions:[25,50,100],onChange:(p,size)=>{setPage(p);setPageSize(size);setSelected([]);}}}
   columns={[{title:'Định danh tin đã xóa',render:(_,row)=><span style={{overflowWrap:'anywhere'}}>{row.frame_id||row.qid_hash}</span>},
    {title:'Cập nhật lúc',dataIndex:'updated_at',render:time}]}/>
  <p>Yêu cầu thu lại gần đây</p>
  <Table<any> size="small" rowKey="request_id" dataSource={requests} pagination={false}
   columns={[{title:'Yêu cầu lúc',dataIndex:'created_at',render:time},
    {title:'Trạng thái',render:(_,row)=><><Tag color={row.state==='COMPLETED'?'success':row.state==='ERROR'||row.state==='PARTIAL'?'warning':'default'}>{labels[row.state]||row.state}</Tag>
     {row.last_error_code&&<div>{row.last_error_code==='RECOVERY_INCOMPLETE'?'Một số tin chưa tìm thấy hoặc lịch sử không tải được.':row.last_error_code}</div>}</>},
    {title:'Đã nhập lại',render:(_,row)=>`${row.received_count}/${row.target_count} tin`}]}/>
 </Modal>;
}
