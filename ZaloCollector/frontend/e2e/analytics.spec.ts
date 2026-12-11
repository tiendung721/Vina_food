import {test,expect} from '@playwright/test';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import {randomUUID} from 'node:crypto';
const entries=fs.readFileSync(new URL('../../.env',import.meta.url),'utf8').split(/\r?\n/).filter(x=>x.includes('=')).map(x=>[x.slice(0,x.indexOf('=')),x.slice(x.indexOf('=')+1)]);
const env=Object.fromEntries(entries);
const authFile=new URL('../../data/exports/dashboard-test-auth.json',import.meta.url);

test('an existing browser session upgrades from the four-panel dashboard to the deployed layout',async({page})=>{
 test.setTimeout(150000);page.setDefaultTimeout(20000);
 const login=await page.request.post('/api/v1/auth/login',{data:{username:env.ADMIN_USERNAME,password:env.ADMIN_BOOTSTRAP_PASSWORD}});
 expect(login.ok()).toBe(true);const credentials=await login.json();
 const status=await (await page.request.get('/api/v1/analytics/status')).json();
 expect(status.embed_url).toContain('vinafood-messages-overview-premium-v1');
 const fixtureId='vinafood-dashboard-cache-check-'+randomUUID();
 const ids=['vinafood-total','vinafood-daily','vinafood-groups','vinafood-senders'];
 const legacy={type:'dashboard',id:fixtureId,attributes:{title:'Synthetic legacy layout regression',
  panelsJSON:JSON.stringify(ids.map((id,i)=>({panelIndex:String(i),type:'visualization',panelRefName:'fixture-'+i,
   embeddableConfig:{},gridData:{x:(i%2)*24,y:Math.floor(i/2)*8,w:24,h:8,i:String(i)}}))),
  optionsJSON:JSON.stringify({useMargins:true,hidePanelTitles:false}),version:1,timeRestore:true,timeFrom:'now-30d',timeTo:'now',
  refreshInterval:{pause:false,value:15000},kibanaSavedObjectMeta:{searchSourceJSON:JSON.stringify({query:{query:'',language:'kuery'},filter:[]})}},
  references:ids.map((id,i)=>({name:'fixture-'+i,type:'visualization',id}))};
 const imported=await page.request.post('/kibana/api/saved_objects/_import',{headers:{'kbn-xsrf':'layout-regression'},
  multipart:{file:{name:'layout-regression.ndjson',mimeType:'application/ndjson',buffer:Buffer.from(JSON.stringify(legacy)+'\n')}}});
 expect((await imported.json()).success).toBe(true);
 let useLegacy=true;
 try{
  await page.route('**/api/v1/analytics/status',route=>route.fulfill({json:useLegacy?{...status,
   dashboard_url:'/kibana/app/dashboards#/view/'+fixtureId,embed_url:'/kibana/app/dashboards#/view/'+fixtureId+'?embed=true'}:status}));
  await page.setViewportSize({width:1920,height:1080});await page.goto('/');
  const iframe=page.frameLocator('iframe[title="Thống kê tin nhắn Kibana"]');
  await expect(iframe.locator('[data-test-subj="dashboardPanel"]')).toHaveCount(4,{timeout:60000});
  await expect(page.locator('.analytics-dashboard')).toHaveClass(/is-loading/);
  await expect(page.getByRole('button',{name:'Tải lại Dashboard',exact:true})).toBeVisible();
  const stamp=await page.evaluate(()=>{(window as any).__layoutUpgradeStamp=Math.random();return (window as any).__layoutUpgradeStamp;});
  const previousIframe=page.frames().find(frame=>frame.url().includes(fixtureId))!;
  useLegacy=false;
  await page.getByRole('button',{name:'Tải lại Dashboard',exact:true}).click();
  await expect(iframe.locator('[data-test-subj="dashboardPanel"]')).toHaveCount(13,{timeout:60000});
  await expect(iframe.locator('svg.marks')).toHaveCount(13,{timeout:60000});
  await expect(page.locator('.analytics-dashboard')).not.toHaveClass(/is-loading/);
  await expect(page.getByRole('button',{name:'Tải lại Dashboard',exact:true})).toHaveCount(0);
  expect(await page.evaluate(()=>(window as any).__layoutUpgradeStamp)).toBe(stamp);
  expect(previousIframe.isDetached()).toBe(true);
  await page.screenshot({path:'../data/exports/kibana-dashboard-upgrade-existing-session.png',fullPage:true});
  // Reload in the same browser context, retaining Kibana's session/local storage.
  await page.reload();
  await expect(iframe.locator('[data-test-subj="dashboardPanel"]')).toHaveCount(13,{timeout:60000});
  await expect(page.locator('iframe')).toHaveAttribute('src',/vinafood-messages-overview-premium-v1/);
 }finally{
  const removed=await page.request.delete('/kibana/api/saved_objects/dashboard/'+fixtureId,{headers:{'kbn-xsrf':'layout-regression'}});
  expect(removed.ok()).toBe(true);
  await page.request.post('/api/v1/auth/logout',{headers:{'X-CSRF-Token':credentials.csrf_token}});
 }
});

test('premium overview uses live Kibana data, linked filters and presentation mode',async({page,request})=>{
 test.setTimeout(240000);
 page.setDefaultTimeout(15000);
 expect((await request.get('/kibana/api/status')).status()).toBe(401);
 expect((await request.get('/api/v1/analytics/status')).status()).toBe(401);
 const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));
 const oldOverviewRequests:string[]=[];
 page.on('request',r=>{if(/\/api\/v1\/(messages|statistics\/overview|statistics\/timeline)(\?|$)/.test(r.url()))oldOverviewRequests.push(r.url());});
 if(fs.existsSync(authFile))await page.context().addCookies(JSON.parse(fs.readFileSync(authFile,'utf8')).cookies);
 await page.goto('/');
 await expect(page.locator('.boot')).toHaveCount(0);
 if(await page.locator('#username').isVisible()){
  await page.getByLabel('Tên đăng nhập',{exact:true}).fill(env.ADMIN_USERNAME);
  await page.getByLabel('Mật khẩu',{exact:true}).fill(env.ADMIN_BOOTSTRAP_PASSWORD);
  await page.getByRole('button',{name:'Đăng nhập',exact:true}).click();
 }
 await expect(page.getByRole('heading',{name:'Tổng quan tin nhắn Zalo',exact:true})).toBeVisible();
 await page.context().storageState({path:fileURLToPath(authFile)});
 await expect(page.getByRole('menuitem',{name:'Thống kê Kibana',exact:true})).toHaveCount(0);
 await expect(page.getByPlaceholder('Tìm trong nội dung tin nhắn…')).toHaveCount(0);
 const iframe=page.frameLocator('iframe[title="Thống kê tin nhắn Kibana"]');
 await expect(iframe.locator('[data-test-subj="dashboardPanel"]')).toHaveCount(13,{timeout:120000});
 await expect(iframe.locator('svg.marks')).toHaveCount(13,{timeout:120000});
 await expect(iframe.locator('#panel-groups [data-test-subj="embeddablePanelTitle"]')).toHaveText('Phân bổ tin nhắn theo nhóm');
 await expect(iframe.locator('#panel-heatmap [data-test-subj="embeddablePanelTitle"]')).toHaveText('Mật độ hoạt động');
 await expect(iframe.locator('#panel-quality [data-test-subj="embeddablePanelTitle"]')).toHaveText('Chất lượng dữ liệu');
 await expect(page.getByRole('combobox',{name:'Lọc phân loại AI',exact:true})).toBeDisabled();
 await expect(iframe.locator('#panel-classification')).toContainText('Chưa có dữ liệu phân loại');
 await expect(iframe.locator('[data-test-subj="embeddableError"]')).toHaveCount(0);
 await expect(iframe.locator('[data-test-subj="embeddablePanelToggleMenuIcon"]').first()).toBeHidden();
 expect(oldOverviewRequests).toEqual([]);
 const from=new Date(Date.now()-30*24*60*60*1000).toISOString();
 const overview=await (await page.request.get('/api/v1/statistics/overview?time_field=collected_at&date_from='+encodeURIComponent(from))).json();
 const totalPanel=iframe.locator('#panel-kpi-total');
 await expect(totalPanel.getByText(new Intl.NumberFormat('en-US').format(overview.total),{exact:true})).toBeVisible();
 // Single-day real data must have a valid time scale, not NaN tick labels.
 await expect(iframe.locator('#panel-trend')).not.toContainText('NaN');
 for(const interval of ['Ngày','Tuần','Tháng','Giờ']){
  await iframe.locator('#panel-trend select[name="interval"]').selectOption(interval);
  await expect(iframe.locator('#panel-trend .point path').first()).toBeVisible();
  await expect(iframe.locator('#panel-trend')).not.toContainText('NaN');
  expect(await iframe.locator('#panel-trend .point path').evaluateAll(elements=>elements.every(element=>{
   const item=(element as any).__data__;return Number.isFinite(item.x)&&Number.isFinite(item.datum.end);
  }))).toBe(true);
 }
 for(const viewport of [{width:1920,height:1080},{width:2560,height:1440}]){
  await page.setViewportSize(viewport);
  await expect.poll(async()=>{
   const box=await iframe.locator('#panel-kpi-total').boundingBox();return box?.height;
  }).toBe(viewport.width===1920?144:166);
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.screenshot({path:`../data/exports/kibana-dashboard-${viewport.width}.png`,fullPage:true});
 }
 // A nonexistent sender is a true empty result, never stale or fabricated data.
 await page.getByLabel('Lọc người gửi',{exact:true}).fill('vinafood-no-matching-sender-7e8c4f \' ! " \\ ()');
 await expect(totalPanel.getByText('0',{exact:true})).toBeVisible({timeout:30000});
 await expect(iframe.locator('#panel-trend')).not.toContainText('NaN');
 await page.getByRole('button',{name:'Đặt lại bộ lọc'}).click();
 await expect(totalPanel.getByText(String(overview.total),{exact:true})).toBeVisible({timeout:30000});
 // A real registered group must agree with the existing statistics endpoint.
 const groupResult=await (await page.request.get('/api/v1/groups')).json();
 const selectedGroup=(groupResult.options||groupResult.items)[0];
 if(selectedGroup){
  const groupStats=await (await page.request.get('/api/v1/statistics/overview?time_field=collected_at&date_from='+encodeURIComponent(from)+'&group_id='+encodeURIComponent(selectedGroup.group_id))).json();
  await page.locator('.analytics-group').click();
  await page.locator('.ant-select-dropdown:visible').getByTitle(selectedGroup.display_name,{exact:true}).click();
  await expect(totalPanel.getByText(String(groupStats.total),{exact:true})).toBeVisible({timeout:30000});
 }
 // Clicking a native Vega bar adds a Kibana filter and recomputes every panel.
 const senderBar=iframe.locator('#panel-senders .bar path').first();
 if(await senderBar.count()){
  const selectedCount=await iframe.locator('#panel-senders .bar + .mark-text text').first().textContent();
  await senderBar.click();
  await expect(iframe.locator('[data-test-subj="globalQueryBar"]')).toBeVisible();
  await expect(totalPanel.getByText(selectedCount!,{exact:true})).toBeVisible({timeout:30000});
  await page.locator('.analytics-period').click();
  await page.getByTitle('7 ngày qua',{exact:true}).click();
  await expect(totalPanel.getByText(selectedCount!,{exact:true})).toBeVisible({timeout:30000});
  await expect(iframe.locator('[data-test-subj="globalQueryBar"]')).toBeVisible();
  await page.getByRole('button',{name:'Đặt lại bộ lọc'}).click();
  await expect(totalPanel.getByText(String(overview.total),{exact:true})).toBeVisible({timeout:30000});
 }
 // A custom Vietnam date range outside the collected data is an honest empty state.
 await page.locator('.analytics-period').click();
 await page.getByTitle('Tùy chọn ngày',{exact:true}).click();
 const dateInputs=page.locator('.analytics-custom-range input');
 await dateInputs.nth(0).fill('01/01/2099');await dateInputs.nth(0).press('Tab');
 await dateInputs.nth(1).fill('02/01/2099');await dateInputs.nth(1).press('Enter');
 await page.keyboard.press('Escape');
 await expect(totalPanel.getByText('0',{exact:true})).toBeVisible({timeout:30000});
 await expect(iframe.locator('#panel-trend')).not.toContainText('NaN');
 await page.getByRole('button',{name:'Đặt lại bộ lọc'}).click();
 await expect(totalPanel.getByText(String(overview.total),{exact:true})).toBeVisible({timeout:30000});
 // Check the other native interactions against the selected mark's actual count.
 for(const selector of ['#panel-groups .slice path','#panel-heatmap .cell path']){
  const marks=iframe.locator(selector);
  const choice=await marks.evaluateAll(elements=>elements.findIndex(element=>(element as any).__data__?.datum?.count>0));
  if(choice>=0){
   const count=await marks.nth(choice).evaluate(element=>(element as any).__data__.datum.count);
   if(selector.includes('.slice')){
    // The center of a donut's bounding box is its hole. Click the visible arc.
    const position=await marks.nth(choice).evaluate(element=>{
     const item=(element as any).__data__,angle=(item.startAngle+item.endAngle)/2;
     const svg=(element as SVGPathElement).ownerSVGElement!,point=svg.createSVGPoint();
     const radius=(item.innerRadius+item.outerRadius)/2;
     point.x=item.x+Math.sin(angle)*radius;point.y=item.y-Math.cos(angle)*radius;
     const screen=point.matrixTransform(svg.getScreenCTM()!),box=element.getBoundingClientRect();
     return {x:screen.x-box.x,y:screen.y-box.y};
    });
    await marks.nth(choice).click({position});
   }else await marks.nth(choice).click();
   await expect(totalPanel.getByText(String(count),{exact:true})).toBeVisible({timeout:30000});
   await page.getByRole('button',{name:'Đặt lại bộ lọc'}).click();
   await expect(totalPanel.getByText(String(overview.total),{exact:true})).toBeVisible({timeout:30000});
  }
 }
 await page.getByRole('button',{name:'Trình chiếu',exact:true}).click();
 await expect.poll(()=>page.evaluate(()=>!!document.fullscreenElement)).toBe(true);
 await page.getByRole('button',{name:'Thoát toàn màn hình',exact:true}).click();
 await expect.poll(()=>page.evaluate(()=>!!document.fullscreenElement)).toBe(false);
 // Auto refresh must update the native visualizations without reloading either document.
 const nativeFrame=page.frames().find(f=>f.url().includes('/kibana/app/'))!;
 const stamp=await nativeFrame.evaluate(()=>{(window as any).__dashboardDocumentStamp=Math.random();return (window as any).__dashboardDocumentStamp;});
 const before=await iframe.locator('#panel-kpi-total [data-test-subj="visualizationLoader"]').getAttribute('data-rendering-count');
 await expect.poll(()=>iframe.locator('#panel-kpi-total [data-test-subj="visualizationLoader"]').getAttribute('data-rendering-count'),{timeout:25000}).not.toBe(before);
 expect(await nativeFrame.evaluate(()=>(window as any).__dashboardDocumentStamp)).toBe(stamp);
 expect(errors).toEqual([]);
 await page.getByRole('button',{name:'Đăng xuất'}).click();
 await expect(page.getByRole('heading',{name:'Đăng nhập quản trị'})).toBeVisible();
 expect((await page.request.get('/kibana/api/status')).status()).toBe(401);
 fs.unlinkSync(authFile);
});
