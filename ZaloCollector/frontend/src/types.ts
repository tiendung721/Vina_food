export interface ZaloMessage {
 id:string;event_id:string;group_id:string;group_name:string;collector_id:string;
 sender_name:string|null;sender_source:string;sent_at_candidate:string|null;
 timestamp_source:string;display_time:string|null;collected_at:string;received_at:string;last_collected_at?:string;
 content_raw:string;content_normalized:string;frame_id:string|null;qid_hash:string|null;
 identity_quality:string;has_quote:boolean|null;has_media:boolean|null;
}
export interface Collector {
 id:string;collector_id:string;status:string;last_heartbeat_at?:string;
 runtime?:{pad_state:string;last_pad_at?:string;last_scan_at?:string;reported_at?:string;next_run_at?:string;schedule_seconds?:number;launcher_error?:string};tracking_group_count?:number;
 heartbeat?:{pad_state:string;last_scan_at:string|null;outbox_pending:number;outbox_dead_letter:number;
 diagnostic_count:number;possible_gap:boolean;last_error_code:string|null;group_verified:boolean};
}
