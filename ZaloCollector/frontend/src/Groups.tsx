import {useState} from 'react';
import {Alert,Button,Form,Input,Modal,Select,Space,Switch,Table,Tag,Typography,message} from 'antd';
import {api} from './api/client';
import type {Collector} from './types';
import Recovery from './Recovery';

export interface TrackedGroup {
 group_id:string;display_name:string;zalo_group_name:string;collector_id:string;revision:number;
 tracking_enabled:boolean;expected_row_id?:string;runtime_stale?:boolean;
 message_count?:number;purged_count?:number;
 runtime_status?:{state:string;verified:boolean;revision:number;effective_started_at?:string;
  last_scan_at?:string;last_error_code?:string;possible_gap:boolean;lag_seconds?:number;outbox_pending?:number;
  initial_history_count?:number|null;initial_history_target?:number;initial_history_reason?:string|null;next_run_at?:string;last_run_new_count?:number};
}
const labels:Record<string,string>={PENDING:'Chờ áp dụng',VERIFYING:'Đang kiểm tra',VERIFIED:'Đã xác minh',
 STARTING:'Đang thu',BACKFILLING:'Đang tải lịch sử',TRACKING:'Đang thu',WAITING:'Chờ lịch',PAUSED:'Đã tạm dừng',ERROR:'Cần kiểm tra'};
const historyReasons:Record<string,string>={TARGET_REACHED:'Đã lấy đủ số tin yêu cầu',HISTORY_EXHAUSTED:'Đã hết tin có thể tải',
 SCROLL_LIMIT:'Đã chạm giới hạn cuộn',NO_MORE_VISIBLE_TEXT:'Giao diện không tải thêm tin',
 HISTORY_DISCONTINUITY:'Không xác minh được trang lịch sử tiếp theo',HISTORY_RESTORE_LIMIT:'Chưa trở lại được trang lịch sử đang đọc'};
const errors:Record<string,string>={GROUP_NOT_FOUND:'Không tìm thấy nhóm. Kiểm tra tên nhóm và tài khoản Zalo.',
 GROUP_AMBIGUOUS:'Có nhiều nhóm trùng tên. Cần bổ sung mã nhận diện nhóm.',
 GROUP_UNVERIFIED:'Chưa xác minh được đúng nhóm. Hãy kiểm tra lại nhóm.',
 LOGIN_REQUIRED:'Cần đăng nhập lại Zalo trên máy thu.',DOM_CHANGED:'Giao diện Zalo chưa sẵn sàng hoặc đã thay đổi.',
 PAD_JOB_TIMEOUT:'PAD chưa trả kết quả. Kiểm tra flow và kết nối trình duyệt.',
 PAD_BATCH_TIMEOUT:'Lượt thu vượt thời gian cho phép. Máy thu sẽ thử lại ở lượt sau.',
 PAD_FLOW_UPDATE_REQUIRED:'Cần cập nhật flow PAD sang bản chạy theo lịch.',
 GROUP_ALREADY_REGISTERED:'Nhóm Zalo này đã được gán cho một cấu hình nhóm khác trên máy thu.',
 CHECKPOINT_NOT_REACHED:'Chưa thu bù được tới mốc cũ; có thể thiếu đoạn tin.',
 SELECTORS_UNVERIFIED:'Bộ đọc giao diện chưa được xác minh.',CONTENT_CHANGED:'Nội dung tại cùng định danh đã thay đổi.',
 CHAT_NOT_READY:'Hội thoại đang tải hoặc chưa xác minh được trạng thái trống.',
 DOM_ORDER_UNVERIFIED:'Thứ tự tin trên giao diện đã thay đổi; cần kiểm tra bộ đọc.',
 BASELINE_UNVERIFIED:'Chưa xác định được mốc bắt đầu theo dõi. Máy thu sẽ thử lại.'};
const time=(v?:string)=>v?new Intl.DateTimeFormat('vi-VN',{dateStyle:'short',timeStyle:'medium',timeZone:'Asia/Ho_Chi_Minh'}).format(new Date(v)):'—';

export default function Groups({groups,collectors,onChange,onViewMessages}:{groups:TrackedGroup[];collectors:Collector[];onChange:()=>void;onViewMessages:(gid:string)=>void}) {
 const [editing,setEditing]=useState<TrackedGroup|null|undefined>(undefined);
 const [recovering,setRecovering]=useState<TrackedGroup|null>(null);
 const [busy,setBusy]=useState(false);const [form]=Form.useForm();
 const [modal,modalHolder]=Modal.useModal();const [notice,noticeHolder]=message.useMessage();
 const mutate=async(path:string,body?:unknown)=>{try{await api(path,{method:body?'PATCH':'POST',...(body?{body:JSON.stringify(body)}:{})});onChange();}catch(e){notice.error((e as Error).message);throw e;}};
 const edit=(g:TrackedGroup|null)=>{setEditing(g);form.resetFields();form.setFieldsValue(g||{collector_id:collectors[0]?.collector_id});};
 return <>
  {modalHolder}{noticeHolder}
  <Alert type="info" showIcon message="Máy thu chạy theo lịch mỗi 2 phút và dừng PAD sau mỗi lượt. Lượt đầu lấy tối đa 50 tin gần nhất; các lượt sau chỉ lấy tin mới. Tin đã xóa chỉ được lấy lại khi bạn yêu cầu." style={{marginBottom:16}}/>
  <Button type="primary" onClick={()=>edit(null)} style={{marginBottom:16}}>Thêm nhóm</Button>
  <Table rowKey="group_id" dataSource={groups} scroll={{x:1150}} pagination={{pageSize:20,showSizeChanger:true}} columns={[
   {title:'Nhóm',key:'name',render:(_,g)=><><strong>{g.display_name}</strong><div>{g.zalo_group_name}</div><Typography.Text type="secondary">{g.group_id}</Typography.Text></>},
   {title:'Máy thu',dataIndex:'collector_id'},
   {title:'Theo dõi',key:'enabled',render:(_,g)=><Switch checked={g.tracking_enabled} checkedChildren="Bật" unCheckedChildren="Tắt"
    onChange={value=>modal.confirm({title:value?'Bắt đầu theo dõi nhóm?':'Tạm dừng theo dõi nhóm?',okText:value?'Bật theo dõi':'Tạm dừng',cancelText:'Hủy',
     content:value?'Yêu cầu được lưu ngay cả khi máy thu chưa chạy. Đến lượt, PAD kiểm tra đúng nhóm rồi thu tin. Bật lại sẽ tiếp tục từ mốc đã lưu và thu bù tin mới.':'Nhóm sẽ ngừng được lên lịch thu. Dữ liệu đã lấy vẫn được đồng bộ và mốc thu được giữ để tiếp tục khi bật lại.',
     onOk:()=>mutate('/groups/'+g.group_id,{tracking_enabled:value})})}/>},
   {title:'Trạng thái',key:'state',render:(_,g)=>{
    const st=g.runtime_status;const applied=st?.revision===g.revision;
    const label=!applied?'Chờ áp dụng':g.runtime_stale?'Mất tín hiệu máy thu':labels[st!.state]||st!.state;
    return <><Tag color={applied&&!g.runtime_stale&&['TRACKING','WAITING'].includes(st?.state||'')?'success':st?.state==='ERROR'?'error':'default'}>{label}</Tag>
     {st?.last_error_code&&<div>{errors[st.last_error_code]||st.last_error_code}</div>}
     {st?.possible_gap&&<div><Tag color="warning">Có thể thiếu đoạn tin</Tag></div>}
     {!!st?.outbox_pending&&<div>Chờ gửi: {st.outbox_pending}</div>}
     <div>Tin hiện có: {g.message_count??0}</div>
     {st?.initial_history_count!=null&&<div>Khởi tạo: {st.initial_history_count}/{st.initial_history_target||50} tin
      {st.initial_history_reason&&historyReasons[st.initial_history_reason]&&<div className="muted">{historyReasons[st.initial_history_reason]}</div>}</div>}
     {st?.last_run_new_count!=null&&<div>Lượt gần nhất: {st.last_run_new_count} tin mới</div>}</>;
   }},
   {title:'Bắt đầu thực tế',key:'start',render:(_,g)=>time(g.runtime_status?.effective_started_at)},
   {title:'Thu thành công gần nhất',key:'scan',render:(_,g)=>time(g.runtime_status?.last_scan_at)},
   {title:'Lượt tiếp theo',key:'next',render:(_,g)=>g.tracking_enabled?time(g.runtime_status?.next_run_at):'—'},
   {title:'Thao tác',key:'actions',render:(_,g)=><Space direction="vertical">
    <Button onClick={()=>onViewMessages(g.group_id)}>Xem tin nhắn</Button>
    <Button onClick={()=>setRecovering(g)}>Thu lại từ Zalo</Button>
    <Button disabled={g.tracking_enabled} onClick={()=>{void mutate('/groups/'+g.group_id+'/verify').catch(()=>{});}}>Kiểm tra nhóm</Button>
    <Button disabled={g.tracking_enabled} onClick={()=>edit(g)}>Chỉnh sửa</Button>
    <Button danger onClick={()=>modal.confirm({title:'Xóa nhóm “'+g.display_name+'”?',
     content:'Nhóm sẽ vào thùng rác và ngừng thu tin. Tất cả tin đã thu vẫn được giữ trong danh sách Tin nhắn.',
     okText:'Đưa nhóm vào thùng rác',cancelText:'Hủy',okButtonProps:{danger:true},
     onOk:async()=>{await mutate('/groups/'+g.group_id+'/trash');notice.success('Đã đưa nhóm vào thùng rác. Tin cũ được giữ lại.');}})}>Xóa nhóm</Button></Space>}
  ]}/>
  {recovering&&<Recovery group={recovering} onClose={()=>setRecovering(null)} onChange={onChange}/>}
  <Modal title={editing?'Chỉnh sửa nhóm':'Thêm nhóm theo dõi'} okText="Lưu nhóm" cancelText="Hủy" open={editing!==undefined} confirmLoading={busy}
   onCancel={()=>setEditing(undefined)} onOk={()=>form.submit()} destroyOnClose>
   <Form form={form} layout="vertical" onFinish={async values=>{
    setBusy(true);try{
     const body={...values,expected_row_id:values.expected_row_id||null};
     await api(editing?'/groups/'+editing.group_id:'/groups',{method:editing?'PATCH':'POST',body:JSON.stringify(body)});
     setEditing(undefined);onChange();notice.success(editing?'Đã cập nhật cấu hình.':'Đã thêm nhóm. Bạn có thể bật theo dõi để thu theo lịch.');
    }catch(e){notice.error((e as Error).message);}finally{setBusy(false);}
   }}>
    <Form.Item name="display_name" label="Tên hiển thị" rules={[{required:true,whitespace:true,max:300}]}><Input/></Form.Item>
    <Form.Item name="zalo_group_name" label="Tên nhóm chính xác trên Zalo" rules={[{required:true,whitespace:true,max:300}]}><Input/></Form.Item>
    <Form.Item name="collector_id" label="Máy thu" rules={[{required:true}]}><Select options={collectors.map(c=>({value:c.collector_id,label:c.collector_id}))}/></Form.Item>
    <Form.Item name="expected_row_id" label="Mã nhận diện nhóm (nếu cần phân biệt nhóm trùng tên)" rules={[{pattern:/^group-item-\S+$/,message:'Mã nhận diện phải bắt đầu bằng group-item-'}]}><Input placeholder="Để trống nếu chưa cần phân biệt"/></Form.Item>
   </Form>
  </Modal>
 </>;
}
