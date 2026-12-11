// Applied only to the authenticated, same-origin dashboard iframe.
// Semantic Kibana selectors are covered by the browser integration checks.
export const analyticsTheme = `
:root { color-scheme: light; font-family: Inter, 'Segoe UI', sans-serif; }
html,body,#kibana-body { background:#FAF9F6 !important; }
body { margin:0; }
.application, .app-wrapper, .kbnAppWrapper, .dshDashboardViewportWrapper,
.dshDashboardViewport, .dshLayout--viewing, .kbnGridWrapper {
 background:#FAF9F6 !important; min-height:0 !important;
}
.dshDashboardViewport { padding:0 !important; }
.kbnGridWrapper { padding:0 !important; }
.kbnGrid {
 display:grid !important; grid-template-columns:repeat(12,minmax(0,1fr)) !important;
 grid-template-rows:none !important; grid-auto-rows:auto !important;
 gap:14px !important; padding:0 !important; height:auto !important;
}
.kbnGrid > .kbnGridSection, .kbnGrid > .kbnGridPanel--dragPreview,
.kbnGrid > .kbnGridSection--dragPreview { display:none !important; }
.kbnGrid > .kbnGridPanel {
 grid-area:auto !important; grid-column:span 4 !important;
 min-width:0 !important; min-height:0 !important; height:248px !important;
}
.kbnGrid > .kbnGridPanel:has([id^='panel-kpi-']) { grid-column:span 3 !important; height:144px !important; }
.kbnGrid > .kbnGridPanel:has(#panel-heatmap) { grid-column:span 5 !important; height:232px !important; }
.kbnGrid > .kbnGridPanel:has(#panel-senders) { grid-column:span 3 !important; height:232px !important; }
.kbnGrid > .kbnGridPanel:has(#panel-quality) { grid-column:span 4 !important; height:232px !important; }
.kbnGrid > .kbnGridPanel:has(#panel-attention) { grid-column:span 5 !important; height:156px !important; }
.kbnGrid > .kbnGridPanel:has(#panel-insights) { grid-column:span 3 !important; height:156px !important; }
.kbnGrid > .kbnGridPanel:has(#panel-issues) { grid-column:span 4 !important; height:156px !important; }
[data-test-subj='dashboardPanel'], .embPanel__hoverActionsAnchor { height:100% !important; min-width:0; }
[data-test-subj='embeddablePanel'] {
 background:#FFF !important; border:1px solid #EAE8E1 !important;
 border-radius:15px !important; box-shadow:0 2px 8px #28366A03 !important;
 overflow:hidden; padding:0 !important;
}
.embPanel__header { padding:15px 18px 0 !important; min-height:35px !important; height:35px !important; flex-shrink:0; }
[data-test-subj='embeddablePanelTitle'] { color:#101828 !important; font-size:13px !important; font-weight:550 !important; }
.embPanel__content { padding:7px 18px 13px !important; min-height:0 !important; }
.embPanel__content .visualization { padding:0 !important; }
.embPanel__hoverActions, .kbnGridPanel__resizeHandle, .kbnGridPanel__dragHandle { display:none !important; }
.vgaVis__controls:empty { display:none !important; }
#panel-trend [data-test-subj='embeddablePanel'] { position:relative; }
#panel-trend .vgaVis__controls { position:absolute; top:9px; right:18px; z-index:1; padding:0; margin:0; width:auto; background:white; font-size:11px; color:#64748B; }
#panel-trend .vega-bind { margin:0; padding:0; }
#panel-trend .vega-bind-name { display:none; }
#panel-trend .vega-bind label { width:auto; }
#panel-trend select { border:1px solid #E5E9F2; border-radius:6px; padding:3px 7px; font:inherit; color:#344054; outline-color:#3478F6; }
.vega-actions { display:none !important; }
.vega-tooltip { border:1px solid #EAE8E1 !important; box-shadow:0 4px 18px #10182812 !important; border-radius:9px !important; }
[data-test-subj='globalQueryBar'] { background:transparent !important; padding:0 !important; border:0 !important; }
[data-test-subj='globalQueryBar']:not(:has([data-test-subj^='filter-badge'])) { display:none !important; }
[data-test-subj='addFilter'], [data-test-subj='queryBarMenuPopover'] { display:none !important; }
[data-test-subj='security-notification'] { display:none !important; }
@media(min-width:1900px) {
 .kbnGrid > .kbnGridPanel:has([id^='panel-kpi-']) { height:166px !important; }
 .kbnGrid > .kbnGridPanel:has(#panel-groups), .kbnGrid > .kbnGridPanel:has(#panel-trend),
 .kbnGrid > .kbnGridPanel:has(#panel-classification) { height:300px !important; }
 .kbnGrid > .kbnGridPanel:has(#panel-heatmap), .kbnGrid > .kbnGridPanel:has(#panel-senders),
 .kbnGrid > .kbnGridPanel:has(#panel-quality) { height:280px !important; }
 .kbnGrid > .kbnGridPanel:has(#panel-attention), .kbnGrid > .kbnGridPanel:has(#panel-insights),
 .kbnGrid > .kbnGridPanel:has(#panel-issues) { height:182px !important; }
}
@media(max-width:1100px) {
 .kbnGrid { grid-template-columns:repeat(6,minmax(0,1fr)) !important; }
 .kbnGrid > .kbnGridPanel { grid-column:span 3 !important; }
 .kbnGrid > .kbnGridPanel:has(#panel-heatmap), .kbnGrid > .kbnGridPanel:has(#panel-attention) { grid-column:span 6 !important; }
 .kbnGrid > .kbnGridPanel:has(#panel-quality), .kbnGrid > .kbnGridPanel:has(#panel-issues) { grid-column:span 3 !important; }
}
@media(max-width:640px) {
 .kbnGrid { grid-template-columns:minmax(0,1fr) !important; }
 .kbnGrid > .kbnGridPanel { grid-column:1 !important; }
 .kbnGrid > .kbnGridPanel:has([id]), .kbnGrid > .kbnGridPanel:has([id^='panel-kpi-']) { grid-column:1 !important; }
 .kbnGrid > .kbnGridPanel:has(#panel-heatmap), .kbnGrid > .kbnGridPanel:has(#panel-senders),
 .kbnGrid > .kbnGridPanel:has(#panel-quality), .kbnGrid > .kbnGridPanel:has(#panel-attention),
 .kbnGrid > .kbnGridPanel:has(#panel-insights), .kbnGrid > .kbnGridPanel:has(#panel-issues) {
  grid-column:1 / -1 !important;
 }
}
`;
