let csrf = '';
export function setCSRF(token: string) { csrf = token; }
const messages: Record<string,string> = {
 AUTH_REQUIRED:'Phiên đăng nhập đã hết hạn.', INVALID_CREDENTIALS:'Tên đăng nhập hoặc mật khẩu không đúng.',
 RATE_LIMITED:'Bạn thao tác quá nhanh. Vui lòng thử lại sau.', DATABASE_UNAVAILABLE:'Database tạm thời chưa sẵn sàng.',
 CURRENT_PASSWORD_INVALID:'Mật khẩu hiện tại không đúng.', CSRF_REQUIRED:'Phiên làm việc không hợp lệ. Hãy đăng nhập lại.',
 INVALID_SCHEMA:'Dữ liệu chưa đúng định dạng.', INVALID_DATE_RANGE:'Ngày kết thúc phải sau ngày bắt đầu.'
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
