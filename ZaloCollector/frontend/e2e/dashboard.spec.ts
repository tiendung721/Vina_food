import {test,expect} from '@playwright/test';
import fs from 'node:fs';
const entries=fs.readFileSync(new URL('../../.env',import.meta.url),'utf8').split(/\r?\n/).filter(x=>x.includes('=')).map(x=>[x.slice(0,x.indexOf('=')),x.slice(x.indexOf('=')+1)]);
const env=Object.fromEntries(entries);
test('login, overview, search, detail, export, monitoring and logout',async({page})=>{
 const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('/');
 await expect(page.getByRole('heading',{name:'Đăng nhập quản trị'})).toBeVisible();
 await page.getByLabel('Tên đăng nhập',{exact:true}).fill(env.ADMIN_USERNAME);
 await page.getByLabel('Mật khẩu',{exact:true}).fill(env.ADMIN_BOOTSTRAP_PASSWORD);
 await page.getByRole('button',{name:'Đăng nhập',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Tổng quan tin nhắn Zalo',exact:true})).toBeVisible();
 await page.getByRole('menuitem',{name:'Tin nhắn',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Tin nhắn',exact:true})).toBeVisible();
 const search=page.getByPlaceholder('Tìm trong nội dung tin nhắn…');
 const sample=await (await page.request.get('/api/v1/messages?page=1&page_size=1')).json();
 expect(sample.items.length).toBeGreaterThan(0);
 const keyword=sample.items[0].content_raw.match(/[\p{L}\p{N}]{2,}/u)?.[0]||sample.items[0].content_raw.trim();
 await search.fill(keyword);await search.press('Enter');
 await expect(page.locator('.message-link').first()).toBeVisible();
 const preview=await page.locator('.message-link .preview').first().textContent();
 await page.locator('.message-link').first().click();
 await expect(page.getByText('Chi tiết tin nhắn',{exact:true})).toBeVisible();
 await expect(page.locator('.raw-text')).toHaveText(preview!);
 expect(await page.evaluate(()=>Boolean((window as any).__unsafe))).toBe(false);
 await page.keyboard.press('Escape');
 const downloadPromise=page.waitForEvent('download');await page.getByRole('button',{name:'Xuất JSONL'}).click();
 const download=await downloadPromise;expect(download.suggestedFilename()).toBe('vinafood-messages.jsonl');
 await page.getByRole('menuitem',{name:'Giám sát Collector'}).click();
 await expect(page.getByText('Trạng thái PAD',{exact:true})).toBeVisible();
 await page.getByRole('menuitem',{name:'Nhóm theo dõi'}).click();
 await expect(page.getByRole('heading',{name:'Nhóm theo dõi',exact:true})).toBeVisible();
 await page.getByRole('menuitem',{name:'Sự kiện hệ thống'}).click();
 await expect(page.getByRole('heading',{name:'Sự kiện hệ thống',exact:true})).toBeVisible();
 await page.getByRole('menuitem',{name:'Nhật ký quản trị'}).click();
 await expect(page.getByRole('heading',{name:'Nhật ký quản trị',exact:true})).toBeVisible();
 await page.screenshot({path:'../data/exports/dashboard-audit.png',fullPage:true});
 expect(errors).toEqual([]);
 await page.getByRole('button',{name:'Đăng xuất'}).click();
 await expect(page.getByRole('heading',{name:'Đăng nhập quản trị'})).toBeVisible();
});

test('rescanned messages update the displayed collection time in the same row',async({page})=>{
 let observed='2026-12-07T04:20:21Z';
 let messageQuery=new URLSearchParams();
 const record=()=>({id:'synthetic-ui-row',event_id:'synthetic-ui-event',group_id:'pws_demo',group_name:'Nhóm giả lập',
  collector_id:'synthetic-ui',sender_name:'Người thử',content_raw:'[DỮ LIỆU GIẢ LẬP] Kiểm tra giờ quét lại',
  collected_at:'2026-12-07T03:35:54Z',received_at:'2026-12-07T03:48:45Z',last_collected_at:observed});
 await page.route('**/api/v1/**',async route=>{
  const url=new URL(route.request().url());let body:any={items:[]};
  if(url.pathname.endsWith('/auth/me'))body={username:'synthetic-admin',csrf_token:'synthetic-csrf'};
  else if(url.pathname.endsWith('/analytics/status'))body={enabled:false,ready:false,kibana_ready:false,
   dashboard_url:'/kibana/app/dashboards#/view/synthetic',embed_url:'/kibana/app/dashboards#/view/synthetic'};
  else if(url.pathname.endsWith('/statistics/overview'))body={total:1,today:1,missing_time:0};
  else if(url.pathname.endsWith('/messages')){messageQuery=url.searchParams;body={items:[record()],total:1,page:1,page_size:25};}
  else if(url.pathname.endsWith('/messages/synthetic-ui-row'))body=record();
  await route.fulfill({json:body});
 });
 await page.goto('/');
 await page.getByRole('menuitem',{name:'Tin nhắn',exact:true}).click();
 await expect(page.getByRole('columnheader',{name:'Thu thập gần nhất',exact:true})).toBeVisible();
 await expect(page.locator('.ant-table-tbody')).toContainText('11:20:21');
 await expect(page.locator('.ant-table-tbody')).not.toContainText('10:48:45');
 observed='2026-12-07T04:30:00Z';
 await page.getByRole('button',{name:/Làm mới/}).click();
 await expect(page.locator('.ant-table-tbody')).toContainText('11:30:00');
 await expect(page.locator('.message-link')).toHaveCount(1);
 await page.locator('.message-link').click();
 await expect(page.getByText('Server nhận lần đầu',{exact:true})).toBeVisible();
 await expect(page.locator('.ant-descriptions')).toContainText('10:48:45');
 await page.keyboard.press('Escape');
 const order=page.getByRole('combobox',{name:'Lọc và sắp xếp theo',exact:true});
 const orderControl=page.locator('.filters .ant-select[aria-label="Lọc và sắp xếp theo"]');
 await expect(order).toHaveCount(1);
 await expect(page.getByRole('combobox',{name:'Trường thời gian',exact:true})).toHaveCount(0);
 await expect(page.getByRole('combobox',{name:'Sắp xếp',exact:true})).toHaveCount(0);
 const remove=page.getByRole('button',{name:'Xóa tin đã chọn',exact:true});
 await expect(remove).toBeDisabled();
 await expect(page.locator('#message-selection-hint')).toBeVisible();
 await page.locator('tr[data-row-key="synthetic-ui-row"]').getByRole('checkbox').check();
 await expect(remove).toBeEnabled();
 await remove.click();
 await expect(page.getByRole('dialog',{name:'Đưa 1 tin nhắn vào thùng rác?',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Hủy',exact:true}).click();
 await page.getByLabel('Từ ngày',{exact:true}).fill('2026-12-01');
 await page.getByLabel('Đến trước ngày',{exact:true}).fill('2026-12-10');
 // One choice must change the date field and row order together, preserving the date range.
 await orderControl.click();
 await page.locator('.ant-select-dropdown:visible').getByText('Server nhận lần đầu · Cũ trước',{exact:true}).click();
 await expect(page.locator('.ant-select-dropdown:visible')).toHaveCount(0);
 await expect.poll(()=>Object.fromEntries(messageQuery)).toMatchObject({
  time_field:'received_at',sort:'received_at',page:'1',
  date_from:'2026-12-01T00:00:00+07:00',date_to:'2026-12-10T00:00:00+07:00'});
 await expect(remove).toBeDisabled();
 await expect(page.locator('#message-selection-hint')).toBeVisible();
 await orderControl.click();
 await page.locator('.ant-select-dropdown:visible').getByText('Thu thập lần đầu · Mới trước',{exact:true}).click();
 await expect(page.locator('.ant-select-dropdown:visible')).toHaveCount(0);
 await expect.poll(()=>Object.fromEntries(messageQuery)).toMatchObject({time_field:'collected_at',sort:'-collected_at',page:'1',
  date_from:'2026-12-01T00:00:00+07:00',date_to:'2026-12-10T00:00:00+07:00'});
 await page.screenshot({path:'../data/exports/message-filter-unified.png',fullPage:true});
 for(const width of [390,320]){
  await page.setViewportSize({width,height:1000});
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await expect(orderControl).toBeVisible();
 }
});
