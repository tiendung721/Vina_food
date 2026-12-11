"""Explicit search projection and Elasticsearch REST transport. Mongo remains authoritative."""
from __future__ import annotations

import json
from datetime import datetime
import httpx
from shared.models import iso

TIME_FIELDS = {"collected_at", "last_collected_at", "received_at", "sent_at_candidate"}
# A layout revision gets its own identity so Kibana cannot restore an older
# browser session's panel snapshot over the deployed dashboard.
LEGACY_DASHBOARD_ID = "vinafood-messages-overview"
DASHBOARD_ID = "vinafood-messages-overview-premium-v1"
DATA_VIEW_ID = "vinafood-messages-view"


def index_definition():
    return {
        "settings": {
            "number_of_shards": 1, "number_of_replicas": 0, "refresh_interval": "2s",
            "index.query.default_field": ["content_normalized.folded"],
            "analysis": {"analyzer": {
                "vi_literal": {"type": "custom", "tokenizer": "standard", "filter": ["lowercase"]},
                "vi_folded": {"type": "custom", "tokenizer": "standard", "filter": ["lowercase", "asciifolding"]},
            }},
        },
        "mappings": {"dynamic": "strict", "properties": {
            **{key: {"type": "keyword", "ignore_above": 1024} for key in
               ("message_id", "event_id", "group_id", "group_name", "group_label", "collector_id", "sender_source", "timestamp_source")},
            "content_normalized": {"type": "text", "analyzer": "vi_literal", "fields": {
                "folded": {"type": "text", "analyzer": "vi_folded"}}},
            "sender_name": {"type": "text", "analyzer": "vi_literal", "fields": {
                "folded": {"type": "text", "analyzer": "vi_folded"},
                "keyword": {"type": "keyword", "ignore_above": 1024}}},
            **{key: {"type": "date"} for key in TIME_FIELDS},
            "has_media": {"type": "boolean"}, "has_quote": {"type": "boolean"},
        }},
    }


def projection(document):
    # Deleted content is removed entirely from the search index (including Kibana).
    if not document or document.get("deleted_at") or document.get("permanent_deleting"):
        return None
    fields = index_definition()["mappings"]["properties"]
    result = {key: value for key, value in document.items() if key in fields and value is not None}
    result["message_id"] = str(document["_id"])
    result["group_label"] = document.get("group_name", document["group_id"]) + " [" + document["group_id"] + "]"
    for key in TIME_FIELDS:
        if isinstance(result.get(key), datetime): result[key] = iso(result[key])
    result.setdefault("last_collected_at", result.get("collected_at"))
    return result


def query_body(mongo_filter, params):
    """Reuse validated API metadata/range filters; never expose raw Elasticsearch DSL."""
    clauses = []
    for key in ("group_id", "collector_id"):
        if key in mongo_filter: clauses.append({"term": {key: mongo_filter[key]}})
    for key in TIME_FIELDS:
        if key in mongo_filter:
            clauses.append({"range": {key: {op[1:]: iso(v) for op, v in mongo_filter[key].items()}}})
    for param, field in (("q", "content_normalized"), ("sender", "sender_name")):
        text = (params.get(param) or "").strip()
        if text:
            if params.get("search_mode") == "phrase":
                clauses.append({"match_phrase": {field + ".folded": text}})
            else:
                clauses.append({"match": {field + ".folded": {"query": text, "operator": "and", "zero_terms_query": "none"}}})
    return {"bool": {"filter": clauses}} if clauses else {"match_all": {}}


class SearchUnavailable(RuntimeError):
    pass


class Search:
    def __init__(self, settings):
        self.settings = settings
        self.index = settings.elasticsearch_index
        self.alias = settings.elasticsearch_alias
        self.http = httpx.Client(base_url=settings.elasticsearch_url, timeout=15, trust_env=False)

    def close(self): self.http.close()

    def request(self, method, path, **kwargs):
        try:
            response = self.http.request(method, path, **kwargs)
            response.raise_for_status()
            return response.json() if response.content else {}
        except (httpx.HTTPError, ValueError) as exc:
            raise SearchUnavailable("SEARCH_UNAVAILABLE") from exc

    def initialize(self):
        response = self.http.head("/" + self.index)
        if response.status_code == 404:
            self.request("PUT", "/" + self.index, json=index_definition())
        else: response.raise_for_status()
        self.request("PUT", "/" + self.index + "/_mapping", json=index_definition()["mappings"])
        self.request("POST", "/_aliases", json={"actions": [{"add": {"index": self.index, "alias": self.alias}}]})

    def bulk(self, operations):
        if not operations: return
        lines = []
        for mid, document in operations:
            operation = "index" if document is not None else "delete"
            lines.append(json.dumps({operation: {"_index": self.index, "_id": str(mid)}}))
            if document is not None: lines.append(json.dumps(document, ensure_ascii=False))
        result = self.request("POST", "/_bulk", content="\n".join(lines) + "\n",
                              headers={"Content-Type": "application/x-ndjson"})
        for item in result.get("items", []):
            value = next(iter(item.values()))
            if value["status"] >= 300 and not ("delete" in item and value["status"] == 404):
                raise SearchUnavailable("SEARCH_BULK_FAILED")

    def find(self, query, sort, size=25, offset=0, after=None, pit=None):
        body = {"query": query, "size": size, "sort": sort, "track_total_hits": True,
                "_source": False, "timeout": "5s"}
        if after is not None: body["search_after"] = after
        else: body["from"] = offset
        path = "/" + self.alias + "/_search"
        if pit:
            body["pit"] = {"id": pit, "keep_alive": "1m"}
            path = "/_search"
        result = self.request("POST", path, json=body)
        if result.get("timed_out") or result.get("_shards", {}).get("failed", 0):
            raise SearchUnavailable("SEARCH_PARTIAL_RESULTS")
        return result

    def aggregate(self, query, aggs):
        result = self.request("POST", "/" + self.alias + "/_search", json={
            "query": query, "size": 0, "track_total_hits": True, "aggs": aggs, "timeout": "5s"})
        if result.get("timed_out") or result.get("_shards", {}).get("failed", 0):
            raise SearchUnavailable("SEARCH_PARTIAL_RESULTS")
        return result
