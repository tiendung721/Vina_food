"""Presentation-only Vega saved objects. No message processing or AI inference."""
import json
from copy import deepcopy

BLUE = "#3478F6"
PURPLE = "#8B5CF6"
GREEN = "#12B981"
CYAN = "#22B8CF"
AMBER = "#F5B427"
RED = "#F36B62"
INK = "#101828"
MUTED = "#64748B"
PALETTE = [BLUE, PURPLE, GREEN, CYAN, AMBER, RED]
VERSION = "vinafood-premium-v1"
TZ = "Asia/Ho_Chi_Minh"


def text(value, x, y, size=12, color=MUTED, **extra):
    return {"type": "text", "encode": {"update": {
        "text": {"value": value}, "x": {"signal": str(x)}, "y": {"signal": str(y)},
        "fontSize": {"value": size}, "fill": {"value": color}, **extra}}}


def dynamic_text(expression, x, y, size=12, color=MUTED, **extra):
    mark = text("", x, y, size, color, **extra)
    mark["encode"]["update"]["text"] = {"signal": expression}
    return mark


def base():
    return {"$schema": "https://vega.github.io/schema/vega/v5.json",
            "autosize": {"type": "fit", "contains": "padding"}, "padding": 0,
            "config": {"kibana": {"renderer": "svg", "hideWarnings": True,
                                   "restoreSignalValuesOnRefresh": False},
                       "text": {"font": "Inter, Segoe UI, sans-serif"}, "background": "#FFFFFF",
                       "axis": {"labelColor": MUTED, "labelFontSize": 10, "title": None,
                                "domain": False, "ticks": False, "gridColor": "#EEF1F7"}},
            "signals": [], "data": [], "scales": [], "marks": []}


def source(alias, aggs, name="source", query=None):
    url = {"index": alias, "body": {"size": 0, "aggs": aggs}}
    if query is None:
        url.update({"%context%": True, "%timefield%": "collected_at"})
    else:
        url["body"]["query"] = query
    return {"name": name, "url": url, "format": {"property": "aggregations"}}


def buckets(parent, path, name="rows", extra=None):
    return {"name": name, "source": parent, "transform": [
        {"type": "flatten", "fields": [path], "as": ["bucket"]},
        {"type": "formula", "expr": "datum.bucket.key", "as": "key"},
        {"type": "formula", "expr": "datum.bucket.doc_count", "as": "count"},
        *(extra or [])]}


def no_data_mark(dataset="rows", label="Chưa có tin nhắn trong khoảng chọn"):
    return text(label, "width/2", "height/2", 12, MUTED,
                align={"value": "center"}, opacity={"signal": f"length(data('{dataset}')) ? 0 : 1"})


def empty(title, lines, color=PURPLE, compact=False):
    spec = base()
    y = 16 if compact else "height/2-42"
    spec["marks"] = [
        {"type": "rect", "encode": {"update": {
            "x": {"signal": "width/2-19"}, "y": {"signal": str(y)},
            "width": {"value": 38}, "height": {"value": 38}, "cornerRadius": {"value": 12},
            "fill": {"value": color}, "fillOpacity": {"value": .08}}}},
        text("✧", "width/2", f"({y})+26", 26, color, align={"value": "center"}),
        text(title, "width/2", f"({y})+61", 12, INK, align={"value": "center"}, fontWeight={"value": 500}),
        *[text(line, "width/2", f"({y})+82+{i*17}", 11, MUTED,
               align={"value": "center"}) for i, line in enumerate(lines)]]
    return spec


def metric(alias, kind, color):
    spec = base()
    if kind == "ai":
        spec["marks"] = [text("—", 0, 39, 34, INK, fontWeight={"value": 600}),
                         text("Chưa có dữ liệu phân loại", 0, 65, 11),
                         text("Chỉ hiển thị khi có kết quả AI", 0, 84, 10)]
    else:
        histogram = {"field": "collected_at", "calendar_interval": "day", "time_zone": TZ,
                     "min_doc_count": 0, "extended_bounds": {
                         "min": {"%timefilter%": "min"}, "max": {"%timefilter%": "max"}}}
        aggs = {"total": {"filter": {"match_all": {}}},
                "today": {"filter": {"range": {"collected_at": {"gte": "now/d", "lt": "now+1d/d", "time_zone": TZ}}}},
                "groups": {"cardinality": {"field": "group_id", "precision_threshold": 40000}},
                "history": {"date_histogram": histogram,
                            "aggs": {"groups": {"cardinality": {"field": "group_id", "precision_threshold": 40000}}}}}
        if kind == "today":
            # Real zero-count hours, bounded to today AND the dashboard time range.
            aggs["history"] = {"filter": deepcopy(aggs["today"]["filter"]), "aggs": {
                "hours": {"date_histogram": {"field": "collected_at", "fixed_interval": "1h", "time_zone": TZ,
                          "min_doc_count": 0, "extended_bounds": {"min": "now/d", "max": "now"}}}}}
        expr = {"total": "datum.total.doc_count", "today": "datum.today.doc_count", "groups": "datum.groups.value"}[kind]
        spec["data"] = [source(alias, aggs), buckets("source", "history.hours.buckets" if kind == "today" else "history.buckets",
            extra=[{"type": "formula", "expr": "datum.bucket.groups.value" if kind == "groups" else "datum.count", "as": "value"}])]
        spec["signals"] = [{"name": "value", "update": f"length(data('source')) ? {expr.replace('datum', 'data(\'source\')[0]')} : 0"}]
        spec["scales"] = [
            {"name": "x", "type": "time", "domain": {"data": "rows", "field": "key"}, "range": [2, {"signal": "width-2"}]},
            {"name": "y", "type": "linear", "domain": {"data": "rows", "field": "value"}, "zero": True,
             "range": [{"signal": "height-2"}, {"signal": "height-22"}]}]
        label = {"total": "Trong khoảng thời gian đã chọn", "today": "Hôm nay · theo bộ lọc hiện tại",
                 "groups": "Nhóm có tin trong khoảng chọn"}[kind]
        spec["marks"] = [dynamic_text("format(value, ',')", 0, 39, 34, INK, fontWeight={"value": 600}),
                         text(label, 0, 61, 11),
                         {"type": "area", "from": {"data": "rows"}, "encode": {"update": {
                             "x": {"scale": "x", "field": "key"}, "y": {"scale": "y", "field": "value"},
                             "y2": {"signal": "height"}, "fill": {"value": color}, "fillOpacity": {"value": .05}}}},
                         {"type": "line", "from": {"data": "rows"}, "encode": {"update": {
                             "x": {"scale": "x", "field": "key"}, "y": {"scale": "y", "field": "value"},
                             "stroke": {"value": color}, "strokeWidth": {"value": 1.8}, "interpolate": {"value": "linear"},
                             "tooltip": {"signal": "{'Thời gian': utcFormat(datum.key+25200000, '%d/%m %H:%M'), 'Số lượng': datum.value}"}}}}]
    icon = {"total": "M-9,-7H9V5H-1L-6,10V5H-9Z M-5,-2H5 M-5,1H2",
            "today": "M-8,-4L0,-9L8,-4V7H-8Z M0,-3V5 M-4,1L0,5L4,1",
            "groups": "M-8,8V5C-8,0,3,0,3,5V8 M-3,-2A4,4,0,1,0,-3,-10A4,4,0,1,0,-3,-2 M5,-7A3,3,0,0,1,5,-1 M6,2C10,2,11,5,11,8",
            "ai": "M0,-11L3,-3L11,0L3,3L0,11L-3,3L-11,0L-3,-3Z"}[kind]
    spec["marks"] += [
        {"type": "rect", "encode": {"update": {"x": {"signal": "width-44"}, "y": {"value": 0},
            "width": {"value": 42}, "height": {"value": 42}, "cornerRadius": {"value": 12},
            "fill": {"value": color}, "fillOpacity": {"value": .08}}}},
        {"type": "path", "encode": {"update": {"x": {"signal": "width-23"}, "y": {"value": 21},
            "path": {"value": icon}, "stroke": {"value": color}, "strokeWidth": {"value": 1.5},
            "strokeCap": {"value": "round"}, "strokeJoin": {"value": "round"}}}}]
    return spec


def group_donut(alias):
    spec = base()
    spec["data"] = [source(alias, {"total": {"filter": {"match_all": {}}},
        "groups": {"terms": {"field": "group_label", "size": 5}}}),
        buckets("source", "groups.buckets", extra=[
            {"type": "formula", "expr": "replace(datum.key, / \\[.*\\]$/, '')", "as": "label"},
            {"type": "window", "ops": ["row_number"], "as": ["row"]}]),
        {"name": "other", "source": "source", "transform": [
            {"type": "filter", "expr": "datum.groups.sum_other_doc_count > 0"},
            {"type": "formula", "expr": "'Các nhóm khác'", "as": "key"},
            {"type": "formula", "expr": "datum.key", "as": "label"},
            {"type": "formula", "expr": "datum.groups.sum_other_doc_count", "as": "count"},
            {"type": "formula", "expr": "6", "as": "row"}]},
        {"name": "all", "source": ["rows", "other"], "transform": [{"type": "pie", "field": "count", "sort": False}]}]
    spec["signals"] = [
        {"name": "total", "update": "length(data('source')) ? data('source')[0].total.doc_count : 0"},
        {"name": "radius", "update": "min(width*.205, height*.39, 82)"},
        {"name": "cx", "update": "radius+1"}, {"name": "cy", "update": "height/2-4"},
        {"name": "legendX", "update": "radius*2+23"},
        {"name": "clicked", "on": [{"events": "@slice:click, @legendName:click", "update":
            "datum.key !== 'Các nhóm khác' ? kibanaAddFilter({match_phrase:{group_label:datum.key}}, null, 'Nhóm: '+datum.label) : null"}]}]
    spec["scales"] = [{"name": "color", "type": "ordinal", "domain": {"data": "all", "field": "key"}, "range": PALETTE}]
    spec["marks"] = [
        {"name": "slice", "type": "arc", "from": {"data": "all"}, "encode": {
            "update": {"x": {"signal": "cx"}, "y": {"signal": "cy"}, "startAngle": {"field": "startAngle"},
                       "endAngle": {"field": "endAngle"}, "innerRadius": {"signal": "radius*.73"},
                       "outerRadius": {"signal": "radius"}, "padAngle": {"value": .012},
                       "fill": {"scale": "color", "field": "key"}, "cursor": {"value": "pointer"},
                       "tooltip": {"signal": "{'Nhóm': datum.key, 'Số tin': datum.count, 'Tỷ lệ': format(datum.count/total, '.1%')}"}},
            "hover": {"fillOpacity": {"value": .8}}}},
        dynamic_text("total ? format(total, ',') : '—'", "cx", "cy+1", 26, INK,
                     align={"value": "center"}, fontWeight={"value": 600}),
        text("Tin nhắn", "cx", "cy+23", 11, MUTED, align={"value": "center"}),
        {"type": "symbol", "from": {"data": "all"}, "encode": {"update": {
            "x": {"signal": "legendX"}, "y": {"signal": "height/2-(length(data('all'))-1)*17+(datum.row-1)*34-4"},
            "size": {"value": 45}, "fill": {"scale": "color", "field": "key"}}}},
        {"name": "legendName", "type": "text", "from": {"data": "all"}, "encode": {"update": {
            "x": {"signal": "legendX+12"}, "y": {"signal": "height/2-(length(data('all'))-1)*17+(datum.row-1)*34"},
            "text": {"field": "label"}, "limit": {"signal": "max(30,width-legendX-100)"}, "fontSize": {"value": 10},
            "fill": {"value": MUTED}, "cursor": {"value": "pointer"},
            "tooltip": {"signal": "{'Nhóm': datum.key, 'Số tin': datum.count, 'Tỷ lệ': format(datum.count/total, '.1%')}"}}}},
        {"type": "text", "from": {"data": "all"}, "encode": {"update": {
            "x": {"signal": "width-44"}, "y": {"signal": "height/2-(length(data('all'))-1)*17+(datum.row-1)*34"},
            "text": {"signal": "format(datum.count, ',')"}, "fontSize": {"value": 11}, "fontWeight": {"value": 600},
            "fill": {"value": INK}, "align": {"value": "right"}}}},
        {"type": "text", "from": {"data": "all"}, "encode": {"update": {
            "x": {"signal": "width"}, "y": {"signal": "height/2-(length(data('all'))-1)*17+(datum.row-1)*34"},
            "text": {"signal": "format(datum.count/total, '.0%')"}, "fontSize": {"value": 10},
            "fill": {"value": MUTED}, "align": {"value": "right"}}}},
        text("Nhấn vào nhóm để lọc dashboard", 0, "height-2", 10),
        text("Chưa có dữ liệu", "cx", "cy+43", 10, MUTED, align={"value": "center"},
             opacity={"signal": "total ? 0 : 1"})]
    return spec


def trend(alias):
    spec = base()
    # Only the user's interval selection should survive a new query. Restoring
    # data-derived KPI signals would incorrectly retain totals from old filters.
    spec["config"]["kibana"]["restoreSignalValuesOnRefresh"] = True
    spec["signals"] = [{"name": "interval", "value": "Giờ", "bind": {"input": "select", "options": ["Giờ", "Ngày", "Tuần", "Tháng"], "name": "Theo "}},
                       {"name": "picked", "on": [{"events": "@point:click", "update": "kibanaAddFilter({range:{collected_at:{gte:datum.key,lt:datum.end}}}, null, 'Khoảng thời gian '+utcFormat(datum.key+25200000,'%d/%m %H:%M'))"}]}]
    for label, name, unit in [("Giờ", "hours", "hour"), ("Ngày", "days", "day"), ("Tuần", "weeks", "week"), ("Tháng", "months", "month")]:
        spec["data"] += [source(alias, {"groups": {"terms": {"field": "group_label", "size": 6}, "aggs": {
            "history": {"date_histogram": {"field": "collected_at", "calendar_interval": unit,
                        "time_zone": TZ, "min_doc_count": 0}}}}}, name=name),
            {"name": name+"Rows", "source": name, "transform": [
                {"type": "flatten", "fields": ["groups.buckets"], "as": ["group"]},
                {"type": "flatten", "fields": ["group.history.buckets"], "as": ["bucket"]},
                {"type": "formula", "expr": "datum.group.key", "as": "group"},
                {"type": "formula", "expr": "replace(datum.group, / \\[.*\\]$/, '')", "as": "label"},
                {"type": "formula", "expr": "datum.bucket.key", "as": "key"},
                {"type": "formula", "expr": "datum.bucket.doc_count", "as": "count"},
                {"type": "formula", "expr": f"time(utcOffset('{dict(hour='hours', day='date').get(unit, unit)}', datum.key+25200000, 1))-25200000", "as": "end"},
                {"type": "filter", "expr": f"interval === '{label}'"}]}]
    spec["data"] += [{"name": "rows", "source": ["hoursRows", "daysRows", "weeksRows", "monthsRows"]}]
    spec["scales"] = [
        {"name": "x", "type": "time", "domain": {"signal": "length(data('rows')) ? [extent(pluck(data('rows'),'key'))[0]-3600000, extent(pluck(data('rows'),'end'))[1]] : [now()-86400000,now()]"},
         "range": [34, {"signal": "width-12"}]},
        {"name": "y", "type": "linear", "domain": {"signal": "[0, length(data('rows')) ? max(1,extent(pluck(data('rows'),'count'))[1]) : 1]"}, "zero": True, "nice": True,
         "range": [{"signal": "height-43"}, 14]},
        {"name": "color", "type": "ordinal", "domain": {"data": "rows", "field": "group"}, "range": PALETTE}]
    spec["axes"] = [
        {"scale": "x", "orient": "bottom", "offset": -32, "tickCount": 5, "labelPadding": 8,
         "encode": {"labels": {"update": {"text": {"signal": "utcFormat(toNumber(datum.value)+25200000, interval==='Giờ' ? '%H:%M' : '%d/%m')"}}}}},
        {"scale": "y", "orient": "left", "offset": -34, "grid": True, "tickCount": 4, "format": "~s", "labelPadding": 8}]
    spec["marks"] = [{"type": "group", "from": {"facet": {"name": "series", "data": "rows", "groupby": "group"}},
        "marks": [{"type": "line", "from": {"data": "series"}, "encode": {"update": {
            "x": {"scale": "x", "field": "key"}, "y": {"scale": "y", "field": "count"},
            "stroke": {"scale": "color", "field": "group"}, "strokeWidth": {"value": 2}, "interpolate": {"value": "linear"}}}}]},
        {"name": "point", "type": "symbol", "from": {"data": "rows"}, "encode": {
            "update": {"x": {"scale": "x", "field": "key"}, "y": {"scale": "y", "field": "count"},
                       "size": {"value": 32}, "fill": {"scale": "color", "field": "group"},
                       "stroke": {"value": "white"}, "strokeWidth": {"value": 1.5}, "cursor": {"value": "pointer"},
                       "tooltip": {"signal": "{'Nhóm':datum.label, 'Thời gian':utcFormat(datum.key+25200000,'%d/%m/%Y %H:%M'), 'Số tin':datum.count}"}},
            "hover": {"size": {"value": 85}}}}, no_data_mark()]
    spec["legends"] = [{"stroke": "color", "orient": "bottom", "direction": "horizontal", "title": None,
                        "labelFontSize": 10, "labelColor": MUTED, "labelLimit": 140, "symbolStrokeWidth": 2,
                        "encode": {"labels": {"update": {"text": {"signal": "replace(datum.label, / \\[.*\\]$/, '')"}}}}}]
    return spec


def heatmap(alias):
    spec = base()
    # Bucket scripts use an explicit UTC+7 zone, independent of browser/system zone.
    day = "doc['collected_at'].value.withZoneSameInstant(ZoneId.of('Asia/Ho_Chi_Minh')).getDayOfWeek().getValue()"
    hour = "doc['collected_at'].value.withZoneSameInstant(ZoneId.of('Asia/Ho_Chi_Minh')).getHour()"
    spec["data"] = [source(alias, {"days": {"terms": {"script": {"source": day}, "size": 7}, "aggs": {
        "hours": {"terms": {"script": {"source": hour}, "size": 24}}}}}),
        {"name": "counts", "source": "source", "transform": [
            {"type": "flatten", "fields": ["days.buckets"], "as": ["day"]},
            {"type": "flatten", "fields": ["day.hours.buckets"], "as": ["hour"]},
            {"type": "formula", "expr": "datum.day.key+'-'+datum.hour.key", "as": "cell"},
            {"type": "formula", "expr": "datum.hour.doc_count", "as": "count"}]},
        {"name": "rows", "transform": [{"type": "sequence", "start": 0, "stop": 168},
            {"type": "formula", "expr": "floor(datum.data/24)+1", "as": "day"},
            {"type": "formula", "expr": "datum.data%24", "as": "hour"},
            {"type": "formula", "expr": "datum.day+'-'+datum.hour", "as": "cell"},
            {"type": "lookup", "from": "counts", "key": "cell", "fields": ["cell"], "values": ["count"], "as": ["count"], "default": 0}]}]
    spec["scales"] = [
        {"name": "x", "type": "band", "domain": list(range(24)), "range": [29, {"signal": "width-3"}], "padding": .16},
        {"name": "y", "type": "band", "domain": list(range(1, 8)), "range": [5, {"signal": "height-49"}], "padding": .18},
        {"name": "color", "type": "linear", "domain": {"data": "rows", "field": "count"}, "zero": True,
         "range": ["#EEF1FC", "#5481EE", "#7356E9"]}]
    spec["axes"] = [
        {"scale": "x", "orient": "bottom", "offset": -43, "values": [0, 3, 6, 9, 12, 15, 18, 21, 23], "labelPadding": 5,
         "encode": {"labels": {"update": {"text": {"signal": "format(datum.value,'02')+'h'"}}}}},
        {"scale": "y", "orient": "left", "offset": -28, "labelPadding": 7,
         "encode": {"labels": {"update": {"text": {"signal": "['T2','T3','T4','T5','T6','T7','CN'][datum.value-1]"}}}}}]
    spec["signals"] = [{"name": "selected", "on": [{"events": "@cell:click", "update":
        "kibanaAddFilter({bool:{filter:[{script:{script:{source:\""+day+" == params.day\",params:{day:datum.day}}}},{script:{script:{source:\""+hour+" == params.hour\",params:{hour:datum.hour}}}}]}}, null, 'Khung giờ '+datum.hour+'h · '+['T2','T3','T4','T5','T6','T7','CN'][datum.day-1])"}]}]
    spec["marks"] = [{"name": "cell", "type": "rect", "from": {"data": "rows"}, "encode": {
        "update": {"x": {"scale": "x", "field": "hour"}, "y": {"scale": "y", "field": "day"},
                   "width": {"signal": "bandwidth('x')"}, "height": {"signal": "bandwidth('y')"},
                   "cornerRadius": {"value": 3}, "fill": {"scale": "color", "field": "count"},
                   "cursor": {"value": "pointer"}, "tooltip": {"signal":
                       "{'Ngày':['Thứ Hai','Thứ Ba','Thứ Tư','Thứ Năm','Thứ Sáu','Thứ Bảy','Chủ nhật'][datum.day-1], 'Giờ':format(datum.hour,'02')+'h', 'Số tin':datum.count}"}},
        "hover": {"stroke": {"value": BLUE}, "strokeWidth": {"value": 1}}}},
        text("Theo thời gian thu lần đầu · Giờ Việt Nam", 0, "height-3", 10),
        text("Ít", "width-130", "height-3", 10),
        *[{"type": "rect", "encode": {"update": {"x": {"signal": f"width-112+{i*12}"},
            "y": {"signal": "height-12"}, "width": {"value": 9}, "height": {"value": 9},
            "cornerRadius": {"value": 2}, "fill": {"value": c}}}}
          for i, c in enumerate(["#EEF1FC", "#C8D5FB", "#8FAAF4", "#5481EE", "#7356E9"])],
        text("Nhiều", "width", "height-3", 10, MUTED, align={"value": "right"}),
        no_data_mark("counts")]
    return spec


def senders(alias):
    spec = base()
    spec["data"] = [source(alias, {"senders": {"terms": {"field": "sender_name.keyword", "size": 5,
        "exclude": ""}}, "unknown": {"filter": {"bool": {"should": [
            {"bool": {"must_not": {"exists": {"field": "sender_name.keyword"}}}},
            {"term": {"sender_name.keyword": ""}}], "minimum_should_match": 1}}}}),
        buckets("source", "senders.buckets", extra=[{"type": "window", "ops": ["row_number"], "as": ["row"]}])]
    spec["scales"] = [{"name": "x", "type": "linear", "domain": {"data": "rows", "field": "count"},
                       "range": [0, {"signal": "max(10,width-153)"}], "zero": True}]
    spec["signals"] = [{"name": "clicked", "on": [{"events": "@bar:click, @sender:click", "update":
        "kibanaAddFilter({match_phrase:{'sender_name.keyword':datum.key}}, null, 'Người gửi: '+datum.key)"}]},
        {"name": "missingClicked", "on": [{"events": "@missing:click", "update":
            "kibanaAddFilter({bool:{should:[{bool:{must_not:{exists:{field:'sender_name.keyword'}}}},{term:{'sender_name.keyword':''}}],minimum_should_match:1}}, null, 'Chưa xác định người gửi')"}]}]
    spec["marks"] = [
        {"name": "sender", "type": "text", "from": {"data": "rows"}, "encode": {"update": {
            "x": {"value": 0}, "y": {"signal": "(datum.row-1)*28+19"}, "text": {"field": "key"},
            "fontSize": {"value": 11}, "fill": {"value": MUTED}, "limit": {"value": 106}, "cursor": {"value": "pointer"},
            "tooltip": {"signal": "{'Người gửi':datum.key,'Số tin':datum.count}"}}}},
        {"name": "bar", "type": "rect", "from": {"data": "rows"}, "encode": {
            "update": {"x": {"value": 114}, "y": {"signal": "(datum.row-1)*28+10"},
                       "width": {"scale": "x", "field": "count"}, "height": {"value": 9},
                       "cornerRadius": {"value": 5}, "fill": {"signal": "['#8B5CF6','#3478F6','#22B8CF','#12B981','#9AA6BA'][datum.row-1]"},
                       "cursor": {"value": "pointer"}, "tooltip": {"signal": "{'Người gửi':datum.key,'Số tin':datum.count}"}},
            "hover": {"fillOpacity": {"value": .75}}}},
        {"type": "text", "from": {"data": "rows"}, "encode": {"update": {
            "x": {"signal": "width-1"}, "y": {"signal": "(datum.row-1)*28+19"}, "text": {"signal": "format(datum.count,',')"},
            "fontSize": {"value": 11}, "fill": {"value": INK}, "fontWeight": {"value": 600}, "align": {"value": "right"}}}},
        {"type": "rule", "encode": {"update": {"x": {"value": 0}, "x2": {"signal": "width"},
            "y": {"signal": "height-29"}, "stroke": {"value": "#EEF1F7"}}}},
        text("Chưa xác định người gửi", 0, "height-10", 10),
        {**dynamic_text("length(data('source')) ? format(data('source')[0].unknown.doc_count,',')+' tin' : '—'", "width", "height-10", 11, AMBER,
                        align={"value": "right"}, cursor={"value": "pointer"}), "name": "missing"},
        no_data_mark(label="Chưa có tên người gửi")]
    return spec


def quality(alias):
    spec = base()
    spec["data"] = [source(alias, {"total": {"filter": {"match_all": {}}},
        "sender": {"filter": {"bool": {"filter": {"exists": {"field": "sender_name.keyword"}}, "must_not": {"term": {"sender_name.keyword": ""}}}}},
        "time": {"filter": {"exists": {"field": "sent_at_candidate"}}},
        "missing": {"filter": {"bool": {"should": [
            {"bool": {"must_not": {"exists": {"field": "sender_name.keyword"}}}},
            {"term": {"sender_name.keyword": ""}},
            {"bool": {"must_not": {"exists": {"field": "sent_at_candidate"}}}}], "minimum_should_match": 1}}}})]
    spec["signals"] = [{"name": "total", "update": "length(data('source')) ? data('source')[0].total.doc_count : 0"},
        {"name": "rate", "update": "total ? data('source')[0].sender.doc_count/total : 0"},
        {"name": "radius", "update": "min(width*.19, height*.35, 70)"}]
    spec["marks"] = [
        {"type": "arc", "encode": {"update": {"x": {"signal": "radius+1"}, "y": {"signal": "height/2-10"},
            "startAngle": {"value": 0}, "endAngle": {"signal": "2*PI"}, "innerRadius": {"signal": "radius*.8"},
            "outerRadius": {"signal": "radius"}, "fill": {"value": "#EFF3F8"}}}},
        {"type": "arc", "encode": {"update": {"x": {"signal": "radius+1"}, "y": {"signal": "height/2-10"},
            "startAngle": {"value": 0}, "endAngle": {"signal": "2*PI*rate"}, "innerRadius": {"signal": "radius*.8"},
            "outerRadius": {"signal": "radius"}, "cornerRadius": {"value": 4}, "fill": {"value": GREEN},
            "tooltip": {"signal": "{'Chỉ số':'Có tên người gửi','Tỷ lệ':total ? format(rate,'.1%') : 'Chưa có dữ liệu'}"}}}},
        dynamic_text("total ? format(rate,'.1%') : '—'", "radius+1", "height/2-9", 24, INK, align={"value": "center"}, fontWeight={"value": 600}),
        text("Có người gửi", "radius+1", "height/2+12", 10, MUTED, align={"value": "center"})]
    for i, (label, expr, color) in enumerate([
        ("Có tên người gửi", "total ? format(rate,'.1%') : '—'", GREEN),
        ("Có giờ gửi ứng viên", "total ? format(data('source')[0].time.doc_count/total,'.1%') : '—'", BLUE),
        ("Phân loại AI", "'Chưa có dữ liệu'", PURPLE)]):
        spec["marks"] += [text(label, "radius*2+20", f"height/2-40+{i*35}", 10),
            dynamic_text(expr, "width", f"height/2-24+{i*35}", 12, color, align={"value": "right"}, fontWeight={"value": 600})]
    spec["marks"] += [text("Thiếu người gửi hoặc giờ gửi", 0, "height-5", 10),
        dynamic_text("length(data('source')) ? format(data('source')[0].missing.doc_count,',')+' tin' : '—'", "width", "height-5", 11, AMBER, align={"value": "right"})]
    return spec


def premium_objects(alias, dashboard_id, view_id):
    objects = [{"type": "index-pattern", "id": view_id, "attributes": {
        "title": alias, "name": "Tin nhắn đang lưu", "timeFieldName": "collected_at"}, "references": []}]
    panels, refs = [], []
    definitions = [
        ("kpi-total", "Tổng số tin nhắn", metric(alias, "total", BLUE), 0, 0, 12, 6),
        ("kpi-today", "Tin nhắn thu thập hôm nay", metric(alias, "today", GREEN), 12, 0, 12, 6),
        ("kpi-groups", "Số nhóm đang hoạt động", metric(alias, "groups", CYAN), 24, 0, 12, 6),
        ("kpi-ai", "Tỷ lệ phân loại AI thành công", metric(alias, "ai", PURPLE), 36, 0, 12, 6),
        ("groups", "Phân bổ tin nhắn theo nhóm", group_donut(alias), 0, 6, 15, 10),
        ("trend", "Xu hướng tin nhắn theo thời gian", trend(alias), 15, 6, 18, 10),
        ("classification", "Phân loại nội dung bằng AI", empty("Chưa có dữ liệu phân loại", ["Kết quả phân loại sẽ xuất hiện tại đây", "khi hệ thống có dữ liệu AI."]), 33, 6, 15, 10),
        ("heatmap", "Mật độ hoạt động", heatmap(alias), 0, 16, 18, 9),
        ("senders", "Top người gửi tin nhắn", senders(alias), 18, 16, 14, 9),
        ("quality", "Chất lượng dữ liệu", quality(alias), 32, 16, 16, 9),
        ("attention", "Nội dung cần chú ý", empty("Chưa có dữ liệu mức độ ưu tiên", ["Nội dung cần chú ý sẽ hiển thị khi có thông tin ưu tiên."], AMBER, True), 0, 25, 22, 7),
        ("insights", "AI Insights", empty("Chưa có bản tổng hợp AI", ["Các bản tổng hợp có sẵn sẽ xuất hiện tại đây."], PURPLE, True), 22, 25, 14, 7),
        ("issues", "Các vấn đề cần xử lý", empty("Chưa có dữ liệu trạng thái xử lý", ["Chưa thể xác định các vấn đề còn mở."], BLUE, True), 36, 25, 12, 7)]
    for key, title, spec, x, y, w, h in definitions:
        vid = "vinafood-premium-" + key
        objects.append({"type": "visualization", "id": vid, "attributes": {
            "title": title, "description": VERSION + " · Dữ liệu thật từ Elasticsearch; theo thời gian thu lần đầu.",
            "visState": json.dumps({"title": title, "type": "vega", "params": {"spec": json.dumps(spec, ensure_ascii=False)}}, ensure_ascii=False),
            "uiStateJSON": "{}", "version": 1,
            "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps({"query": {"query": "", "language": "kuery"}, "filter": []})}}, "references": []})
        refs.append({"name": key, "type": "visualization", "id": vid})
        panels.append({"panelIndex": key, "type": "visualization", "panelRefName": key,
                       "embeddableConfig": {}, "gridData": {"x": x, "y": y, "w": w, "h": h, "i": key}})
    objects.append({"type": "dashboard", "id": dashboard_id, "attributes": {
        "title": "Tổng quan tin nhắn Zalo", "description": VERSION + " · Theo thời gian thu lần đầu, giờ Việt Nam. Số tin không phải số sự cố.",
        "panelsJSON": json.dumps(panels), "optionsJSON": json.dumps({"useMargins": True, "hidePanelTitles": False}),
        "version": 1, "timeRestore": True, "timeFrom": "now-30d", "timeTo": "now",
        "refreshInterval": {"pause": False, "value": 15000},
        "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps({"query": {"query": "", "language": "kuery"}, "filter": []})}},
        "references": refs})
    return objects
