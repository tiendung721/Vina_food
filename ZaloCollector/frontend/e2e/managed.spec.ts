import {test,expect} from '@playwright/test';

test('admin filters a group, trashes selected messages, restores and permanently deletes from Trash',async({page})=>{
 const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));
 const group={group_id:'one',display_name:'Nhóm một',zalo_group_name:'Nhóm một',collector_id:'win',revision:1,tracking_enabled:false};
 const all:any[]=[1,2].map(i=>({id:String(i).repeat(24),group_id:'one',group_name:'Nhóm một',content_raw:'Tin giả lập '+i,collector_id:'win',collected_at:'2026-12-08T08:00:00Z'}));
 let rows=[...all],trash:any[]=[];const calls:string[]=[];
 await page.route('**/api/v1/**',async route=>{
  const req=route.request(),url=new URL(req.url()),path=url.pathname.replace('/api/v1','');let body:any={items:[]};
  if(path==='/auth/me')body={username:'admin',csrf_token:'csrf'};
  else if(path==='/groups')body={items:[group],options:[group]};
  else if(path==='/messages')body={items:rows,total:rows.length};
  else if(path==='/messages/trash'){
   calls.push(path);const ids=req.postDataJSON().ids;trash.push(...rows.filter(r=>ids.includes(r.id)).map(r=>({...r,deleted_at:'2026-12-08T08:30:00Z'})));
   rows=rows.filter(r=>!ids.includes(r.id));body={changed:ids.length};
  }else if(path==='/trash/messages')body={items:trash,total:trash.length};
  else if(path==='/trash/cleanup')body={pending_count:calls.includes('/trash/messages/purge')?1:0};
  else if(path==='/trash/messages/restore'||path==='/trash/messages/purge'){
   calls.push(path);const ids=req.postDataJSON().ids;
   if(path.endsWith('restore'))rows.push(...trash.filter(r=>ids.includes(r.id)));
   trash=trash.filter(r=>!ids.includes(r.id));body={changed:ids.length};
  }else if(path==='/statistics/overview')body={total:rows.length,today:rows.length,missing_time:0};
  await route.fulfill({json:body});
 });
 await page.goto('/');await page.getByRole('menuitem',{name:'Nhóm theo dõi'}).click();
 const filtered=page.waitForRequest(req=>req.url().includes('/messages?')&&new URL(req.url()).searchParams.get('group_id')==='one');
 await page.getByRole('button',{name:'Xem tin nhắn',exact:true}).click();await filtered;
 await expect(page.getByText('Tin giả lập 1',{exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Xóa tin đã chọn'})).toBeDisabled();
 await page.getByRole('row').filter({hasText:'Tin giả lập 1'}).getByRole('checkbox').check();
 await page.getByRole('button',{name:'Xóa tin đã chọn'}).click();
 await page.getByRole('button',{name:'Đưa vào thùng rác',exact:true}).click();
 await expect(page.getByText('Tin giả lập 1',{exact:true})).toHaveCount(0);
 await expect(page.getByText('Tin giả lập 2',{exact:true})).toBeVisible();
 await page.getByRole('menuitem',{name:'Thùng rác'}).click();
 await expect(page.getByText('Tin giả lập 1',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Khôi phục',exact:true}).click();
 await page.getByRole('dialog').getByRole('button',{name:'Khôi phục',exact:true}).click();
 await expect(page.getByText('Tin giả lập 1',{exact:true})).toHaveCount(0);
 await page.getByRole('menuitem',{name:'Tin nhắn',exact:true}).click();
 await page.getByRole('row').filter({hasText:'Tin giả lập 1'}).getByRole('button',{name:'Xóa',exact:true}).click();
 await page.getByRole('button',{name:'Đưa vào thùng rác',exact:true}).click();
 await page.getByRole('menuitem',{name:'Thùng rác'}).click();
 await page.getByRole('button',{name:'Xóa vĩnh viễn',exact:true}).click();
 await page.getByRole('dialog').getByRole('button',{name:'Xóa vĩnh viễn',exact:true}).click();
 await expect(page.getByText('Tin giả lập 1',{exact:true})).toHaveCount(0);
 await expect(page.getByText(/đang chờ máy thu hoàn tất dọn bản lưu/)).toBeVisible();
 expect(calls).toEqual(['/messages/trash','/trash/messages/restore','/messages/trash','/trash/messages/purge']);
 expect(errors).toEqual([]);
});

test('group Trash preserves messages and restores tracking off',async({page})=>{
 const group:any={group_id:'one',display_name:'Nhóm giữ tin cũ',zalo_group_name:'Nhóm giữ tin cũ',collector_id:'win',revision:1,tracking_enabled:true};
 let deleted=false,purged=false;const calls:string[]=[];
 await page.route('**/api/v1/**',async route=>{
  const req=route.request(),path=new URL(req.url()).pathname.replace('/api/v1','');let body:any={items:[]};
  if(path==='/auth/me')body={username:'admin',csrf_token:'csrf'};
  else if(path==='/groups')body={items:deleted||purged?[]:[group],options:[group]};
  else if(path==='/groups/one/trash'){deleted=true;group.deleted_at='2026-12-08T08:00:00Z';calls.push(path);body={ok:true};}
  else if(path==='/trash/groups')body={items:deleted&&!purged?[group]:[],total:deleted&&!purged?1:0};
  else if(path==='/trash/cleanup')body={pending_count:0};
  else if(path==='/trash/groups/restore'){deleted=false;group.tracking_enabled=false;calls.push(path);body={changed:1};}
  else if(path==='/trash/groups/purge'){purged=true;calls.push(path);body={changed:1,messages_retained:true};}
  else if(path==='/messages')body={items:[{id:'1'.repeat(24),group_id:'one',group_name:group.display_name,content_raw:'Tin cũ được giữ',collector_id:'win'}],total:1};
  await route.fulfill({json:body});
 });
 await page.goto('/');await page.getByRole('menuitem',{name:'Nhóm theo dõi'}).click();
 await page.getByRole('button',{name:'Xóa nhóm',exact:true}).click();
 await expect(page.getByText(/Tất cả tin đã thu vẫn được giữ/)).toBeVisible();
 await page.getByRole('button',{name:'Đưa nhóm vào thùng rác'}).click();
 await expect(page.getByRole('button',{name:'Xóa nhóm',exact:true})).toHaveCount(0);
 await page.getByRole('menuitem',{name:'Thùng rác'}).click();await page.getByRole('tab',{name:'Nhóm đã xóa'}).click();
 await page.getByRole('button',{name:'Khôi phục',exact:true}).click();
 await expect(page.getByText(/theo dõi đang tắt/)).toBeVisible();
 await page.getByRole('dialog').getByRole('button',{name:'Khôi phục',exact:true}).click();
 await page.getByRole('menuitem',{name:'Nhóm theo dõi'}).click();await expect(page.getByRole('switch')).not.toBeChecked();
 await page.getByRole('button',{name:'Xóa nhóm',exact:true}).click();await page.getByRole('button',{name:'Đưa nhóm vào thùng rác'}).click();
 await page.getByRole('menuitem',{name:'Thùng rác'}).click();await page.getByRole('tab',{name:'Nhóm đã xóa'}).click();
 await page.getByRole('button',{name:'Xóa vĩnh viễn',exact:true}).click();
 await expect(page.getByText(/Chỉ xóa cấu hình nhóm/)).toBeVisible();
 await page.getByRole('dialog').getByRole('button',{name:'Xóa vĩnh viễn',exact:true}).click();
 await page.getByRole('menuitem',{name:'Tin nhắn',exact:true}).click();await expect(page.getByText('Tin cũ được giữ',{exact:true})).toBeVisible();
 expect(calls).toEqual(['/groups/one/trash','/trash/groups/restore','/groups/one/trash','/trash/groups/purge']);
});

test('admin adds a group, receives verification, enables and pauses without changing PAD',async({page})=>{
 const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));
 let groups:any[]=[];const requests:string[]=[];let revision=1;
 await page.route('**/api/v1/**',async route=>{
  const request=route.request(),url=new URL(request.url());let body:any={items:[]};
  const path=url.pathname.replace('/api/v1','');requests.push(request.method()+' '+path);
  if(path==='/auth/me')body={username:'synthetic-admin',csrf_token:'synthetic-csrf'};
  else if(path==='/collectors')body={items:[{id:'c1',collector_id:'synthetic-win',status:'HEALTHY'}]};
  else if(path==='/groups'&&request.method()==='POST'){
   const input=request.postDataJSON();groups=[{...input,group_id:'synthetic-group',revision:revision++,tracking_enabled:false,
    runtime_stale:false,runtime_status:{state:'VERIFIED',verified:true,revision:revision-1,observed_row_id:'group-item-test'}}];
   body=groups[0];
  }else if(path==='/groups')body={items:groups};
  else if(path==='/groups/synthetic-group'&&request.method()==='PATCH'){
   const input=request.postDataJSON();groups[0]={...groups[0],...input,revision:revision++};
   groups[0].runtime_status={...groups[0].runtime_status,revision:groups[0].revision,
    state:input.tracking_enabled?'TRACKING':'PAUSED',effective_started_at:'2026-12-08T04:00:00Z',last_scan_at:'2026-12-08T04:00:05Z'};
   body=groups[0];
  }else if(path==='/statistics/overview')body={total:0,today:0,missing_time:0};
  else if(path==='/messages')body={items:[],total:0};
  await route.fulfill({json:body,status:path==='/groups'&&request.method()==='POST'?201:200});
 });
 await page.goto('/');await page.getByRole('menuitem',{name:'Nhóm theo dõi'}).click();
 await page.getByRole('button',{name:'Thêm nhóm',exact:true}).click();
 await page.getByLabel('Tên hiển thị',{exact:true}).fill('Nhóm kho thử nghiệm');
 await page.getByLabel('Tên nhóm chính xác trên Zalo').fill('Nhóm kho Zalo');
 await page.getByRole('button',{name:'Lưu nhóm',exact:true}).click();
 await expect(page.getByRole('cell',{name:'synthetic-group',exact:false})).toBeVisible();
 await expect(page.getByText('Đã xác minh',{exact:true})).toBeVisible();
 const toggle=page.getByRole('switch');await expect(toggle).toBeEnabled();await toggle.click();
 await expect(page.getByText(/Yêu cầu được lưu ngay cả khi máy thu chưa chạy/)).toBeVisible();
 await page.getByRole('button',{name:'Bật theo dõi',exact:true}).click();
 await expect(page.getByText('Đang thu',{exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Chỉnh sửa',exact:true})).toBeDisabled();
 await toggle.click();await page.getByRole('button',{name:'Tạm dừng',exact:true}).click();
 await expect(page.getByText('Đã tạm dừng',{exact:true})).toBeVisible();
 expect(requests).toContain('POST /groups');expect(requests.filter(x=>x==='PATCH /groups/synthetic-group')).toHaveLength(2);
 expect(errors).toEqual([]);
});

test('pending verification allows toggling and stale collectors remain visible without a fifteen-second alarm',async({page})=>{
 const groups=[{group_id:'pending',display_name:'Nhóm chưa kiểm tra',zalo_group_name:'Pending',collector_id:'win',revision:1,tracking_enabled:false},
  {group_id:'slow',display_name:'Nhóm đang chậm',zalo_group_name:'Slow',collector_id:'win',revision:1,tracking_enabled:true,runtime_stale:true,
   runtime_status:{state:'TRACKING',verified:true,revision:1,possible_gap:true,lag_seconds:25}}];
 await page.route('**/api/v1/**',async route=>{
  const path=new URL(route.request().url()).pathname;let body:any={items:[]};
  if(path.endsWith('/auth/me'))body={username:'synthetic-admin',csrf_token:'csrf'};
  else if(path.endsWith('/groups/pending')&&route.request().method()==='PATCH'){
   Object.assign(groups[0],route.request().postDataJSON());body=groups[0];
  }
  else if(path.endsWith('/groups'))body={items:groups};
  else if(path.endsWith('/statistics/overview'))body={total:0,today:0,missing_time:0};
  else if(path.endsWith('/messages'))body={items:[],total:0};
  await route.fulfill({json:body});
 });
 await page.goto('/');await page.getByRole('menuitem',{name:'Nhóm theo dõi'}).click();
 await expect(page.getByRole('row').filter({hasText:'Nhóm chưa kiểm tra'}).getByRole('switch')).toBeEnabled();
 const toggle=page.getByRole('row').filter({hasText:'Nhóm chưa kiểm tra'}).getByRole('switch');
 await toggle.click();await page.getByRole('button',{name:'Bật theo dõi',exact:true}).click();await expect(toggle).toBeChecked();
 await toggle.click();await page.getByRole('button',{name:'Tạm dừng',exact:true}).click();await expect(toggle).not.toBeChecked();
 await expect(page.getByText('Mất tín hiệu máy thu')).toBeVisible();
 await expect(page.getByText('Có thể thiếu đoạn tin')).toBeVisible();
 await expect(page.getByText('Chậm hơn 15 giây')).toHaveCount(0);
});

test('scheduled group shows current count separately and queues selected rereads',async({page})=>{
 const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));
 const group={group_id:'one',display_name:'Nhóm chạy theo lịch',zalo_group_name:'Schedule',collector_id:'win',revision:1,
  tracking_enabled:true,runtime_stale:false,message_count:47,runtime_status:{state:'WAITING',verified:true,revision:1,
   initial_history_count:50,initial_history_target:50,last_run_new_count:3,next_run_at:'2026-12-09T03:02:00Z'}};
 const candidate={message_id:'1'.repeat(24),frame_id:'message-frame_synthetic_deleted',updated_at:'2026-12-09T03:00:00Z'};
 let candidates=[candidate],jobs:any[]=[];let submitted:any;
 await page.route('**/api/v1/**',async route=>{
  const req=route.request(),path=new URL(req.url()).pathname.replace('/api/v1','');let body:any={items:[]};
  if(path==='/auth/me')body={username:'admin',csrf_token:'csrf'};
  else if(path==='/groups')body={items:[group],options:[group]};
  else if(path==='/groups/one/recovery-candidates')body={items:candidates,total:candidates.length};
  else if(path==='/groups/one/recoveries'&&req.method()==='POST'){
   submitted=req.postDataJSON();jobs=[{request_id:'a'.repeat(32),state:'QUEUED',target_count:1,received_count:0,created_at:'2026-12-09T03:01:00Z'}];body=jobs[0];
  }else if(path==='/groups/one/recoveries')body={items:jobs};
  else if(path==='/messages')body={items:[],total:0};
  await route.fulfill({json:body});
 });
 await page.goto('/');await page.getByRole('menuitem',{name:'Nhóm theo dõi'}).click();
 await expect(page.getByText('Chờ lịch',{exact:true})).toBeVisible();
 await expect(page.getByText('Tin hiện có: 47',{exact:true})).toBeVisible();
 await expect(page.getByText('Khởi tạo: 50/50 tin',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Thu lại từ Zalo',exact:true}).click();
 const dialog=page.getByRole('dialog');await dialog.getByRole('row').filter({hasText:candidate.frame_id}).getByRole('checkbox').check();
 await dialog.getByRole('button',{name:'Thu lại các tin đã chọn'}).click();
 await expect(dialog.getByText('Chờ máy thu',{exact:true})).toBeVisible();expect(submitted).toEqual({ids:[candidate.message_id]});
 jobs[0]={...jobs[0],state:'COMPLETED',received_count:1};candidates=[];
 await expect(dialog.getByText('Đã thu lại đầy đủ',{exact:true})).toBeVisible();
 await expect(dialog.getByText('1/1 tin',{exact:true})).toBeVisible();expect(errors).toEqual([]);
});

test('initial history shows progress and an honest count when fewer than fifty messages are available',async({page})=>{
 const group:any={group_id:'history-test',display_name:'Nhóm lịch sử',zalo_group_name:'History',collector_id:'win',revision:1,
  tracking_enabled:true,runtime_stale:false,runtime_status:{state:'BACKFILLING',verified:true,revision:1,
   initial_history_count:8,initial_history_target:50}};
 await page.route('**/api/v1/**',async route=>{
  const path=new URL(route.request().url()).pathname;let body:any={items:[]};
  if(path.endsWith('/auth/me'))body={username:'synthetic-admin',csrf_token:'csrf'};
  else if(path.endsWith('/groups'))body={items:[group]};
  else if(path.endsWith('/statistics/overview'))body={total:0,today:0,missing_time:0};
  else if(path.endsWith('/messages'))body={items:[],total:0};
  await route.fulfill({json:body});
 });
 await page.goto('/');await page.getByRole('menuitem',{name:'Nhóm theo dõi'}).click();
 await expect(page.getByText('Đang tải lịch sử',{exact:true})).toBeVisible();
 await expect(page.getByText('Khởi tạo: 8/50 tin',{exact:true})).toBeVisible();
 group.runtime_status={...group.runtime_status,state:'TRACKING',initial_history_count:12,initial_history_reason:'HISTORY_EXHAUSTED'};
 await page.getByRole('button',{name:/Làm mới/}).click();
 await expect(page.getByText('Đang thu',{exact:true})).toBeVisible();
 await expect(page.getByText('Khởi tạo: 12/50 tin',{exact:false})).toBeVisible();
 await expect(page.getByText('Đã hết tin có thể tải',{exact:true})).toBeVisible();
});
