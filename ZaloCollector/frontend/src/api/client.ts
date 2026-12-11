let csrf = '';
export function setCSRF(token: string) { csrf = token; }
const messages: Record<string,string> = {
 AUTH_REQUIRED:'Phiên đăng nhập đã hết hạn.', INVALID_CREDENTIALS:'Tên đăng nhập hoặc mật khẩu không đúng.',
 RATE_LIMITED:'Bạn thao tác quá nhanh. Vui lòng thử lại sau.', DATABASE_UNAVAILABLE:'Database tạm thời chưa sẵn sàng.',
 CURRENT_PASSWORD_INVALID:'Mật khẩu hiện tại không đúng.', CSRF_REQUIRED:'Phiên làm việc không hợp lệ. Hãy đăng nhập lại.',
 INVALID_SCHEMA:'Dữ liệu chưa đúng định dạng.', INVALID_DATE_RANGE:'Ngày kết thúc phải sau ngày bắt đầu.',
 VERIFY_GROUP_FIRST:'Hãy kiểm tra và xác minh nhóm trước khi bật theo dõi.',
 PAUSE_BEFORE_EDIT:'Hãy tạm dừng theo dõi trước khi sửa thông tin nhóm.',
 PAUSE_BEFORE_VERIFY:'Hãy tạm dừng theo dõi trước khi kiểm tra lại nhóm.',
 CONFIG_CHANGED_RETRY:'Cấu hình vừa thay đổi. Hãy làm mới và thử lại.',COLLECTOR_NOT_FOUND:'Máy thu không tồn tại hoặc đang bị vô hiệu hóa.',
 GROUP_ALREADY_REGISTERED:'Nhóm Zalo này đã được đăng ký cho máy thu. Hãy sử dụng cấu hình nhóm đã có.',
 RECOVERY_ALREADY_PENDING:'Nhóm đang có yêu cầu thu lại. Hãy chờ yêu cầu hiện tại hoàn tất.',
 RECOVERY_SELECTION_CHANGED:'Danh sách tin đã thay đổi. Hãy làm mới và chọn lại.',
 SEARCH_UNAVAILABLE:'Dịch vụ tìm kiếm tạm thời chưa sẵn sàng. Hãy thử lại sau.',
 SEARCH_SYNC_PENDING:'Dữ liệu tìm kiếm đang đồng bộ. Hãy thử lại sau vài giây.',
 SEARCH_PAGE_LIMIT:'Hãy thu hẹp bộ lọc để xem kết quả trong 10.000 tin đầu.',
 INVALID_SEARCH_MODE:'Cách tìm kiếm chưa hợp lệ.'
};
export async function api<T=any>(path:string, options:RequestInit = {}):Promise<T> {
 const headers = new Headers(options.headers);
 if (options.body) headers.set('Content-Type','application/json');
 if (options.method && options.method !== 'GET') headers.set('X-CSRF-Token',csrf);
 const response = await fetch('/api/v1'+path,{...options,headers,credentials:'same-origin'});
 if (!response.ok) {
  let code='HTTP_'+response.status;
  try { code=(await response.json()).error?.code || code; } catch {}
  if(response.status===401 && path!=='/auth/login')window.dispatchEvent(new Event('session-expired'));
  throw new Error(messages[code] || 'Không thực hiện được yêu cầu ('+code+').');
 }
 return response.json();
}
export function query(params:Record<string,unknown>) {
 const p=new URLSearchParams();
 Object.entries(params).forEach(([k,v])=>{if(v!==undefined&&v!==null&&v!=='')p.set(k,String(v));});
 return p.toString();
}
export async function exportMessages(params:Record<string,unknown>) {
 const response=await fetch('/api/v1/messages/export?'+query(params),{credentials:'same-origin'});
 if(!response.ok)throw new Error('Không xuất được dữ liệu. Vui lòng thử lại.');
 const blob=await response.blob();const url=URL.createObjectURL(blob);
 const a=document.createElement('a');a.href=url;a.download='vinafood-messages.jsonl';a.click();URL.revokeObjectURL(url);
 return Number(response.headers.get('X-Matching-Count')||0)>Number(response.headers.get('X-Export-Limit')||10000);
}
