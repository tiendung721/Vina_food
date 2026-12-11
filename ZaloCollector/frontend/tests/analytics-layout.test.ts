import {describe,it,expect} from 'vitest';
import {JSDOM} from 'jsdom';
import {analyticsLayoutReady,analyticsPanelIds} from '../src/analyticsLayout';

describe('deployed dashboard layout',()=>{
 it('does not mark the four-panel legacy dashboard as ready',()=>{
  const {document}=new JSDOM('<div class="kbnGrid">'+[0,1,2,3].map(id=>
   `<div data-test-subj="dashboardPanel" id="panel-${id}"></div>`).join('')+'</div>').window;
  expect(analyticsLayoutReady(document)).toBe(false);
 });
 it('requires the deployed panels rather than accepting any thirteen panels',()=>{
  const {document}=new JSDOM(analyticsPanelIds.map(id=>
   `<div data-test-subj="dashboardPanel" id="panel-${id}"></div>`).join('')).window;
  expect(analyticsLayoutReady(document)).toBe(true);
  document.querySelector('#panel-quality')!.id='panel-stale-quality';
  expect(analyticsLayoutReady(document)).toBe(false);
 });
});
