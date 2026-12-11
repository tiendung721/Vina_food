export const analyticsPanelIds=[
 'kpi-total','kpi-today','kpi-groups','kpi-ai','groups','trend',
 'classification','heatmap','senders','quality','attention','insights','issues'
] as const;

export function analyticsLayoutReady(root:ParentNode){
 const panels=root.querySelectorAll('[data-test-subj="dashboardPanel"]');
 return panels.length===analyticsPanelIds.length&&analyticsPanelIds.every(id=>
  Array.from(panels).some(panel=>panel.id==='panel-'+id));
}
