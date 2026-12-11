import {describe,expect,it} from 'vitest';
import {dashboardUrl} from '../src/Analytics';

describe('Kibana filter URL state',()=>{
 it('preserves the migration document path and starts in view mode',()=>{
  const url=dashboardUrl('/kibana/app/dashboards/#/view/vinafood-messages-overview-premium-v1','30d',undefined,'',null,0);
  expect(url).toMatch(/^\/kibana\/app\/dashboards\/#\/view\/vinafood-messages-overview-premium-v1\?/);
  expect(decodeURIComponent(url)).toContain('viewMode:view');
 });
 it('updates global header filters without clearing native chart selections',()=>{
  const changed=dashboardUrl('/kibana/app/dashboards#/view/example','7d','group-1','Example',null);
  expect(changed).not.toContain('&_a=');
  expect(decodeURIComponent(changed)).toContain("'match_phrase':('group_id':'group-1')");
  expect(decodeURIComponent(changed)).toContain("'sender_name.folded':'Example'");
  expect(decodeURIComponent(changed)).toContain('now-7d');
 });
 it('treats punctuation in a sender name as a value instead of executable query syntax',()=>{
  const url=dashboardUrl('/kibana/app/dashboards#/view/example','30d',undefined,"A ' ! (name)",null);
  expect(decodeURIComponent(url)).toContain("'sender_name.folded':'A !' !! (name)'");
  expect(url).not.toContain('&_a=');
 });
 it('keeps a custom Vietnam date range and removes native filters on reset',()=>{
  const url=dashboardUrl('/kibana/app/dashboards#/view/example','custom',undefined,'',
   ['2026-12-01T00:00:00+07:00','2026-12-09T23:59:59.999+07:00']);
  const decoded=decodeURIComponent(url);
  expect(decoded).toContain('2026-12-01T00:00:00+07:00');
  expect(decoded).toContain('2026-12-09T23:59:59.999+07:00');
  expect(decoded).toContain("'pause':!f,'value':15000");
  const reset=dashboardUrl('/kibana/app/dashboards#/view/example','30d',undefined,'',null,2);
  expect(decodeURIComponent(reset)).toContain('_a=(filters:!(),query:');
  expect(reset).toContain('vfReset=2');
 });
});
