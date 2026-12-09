"""Launch one finite desktop flow using Microsoft's registered run URL handler."""
import os
from urllib.parse import urlencode
from uuid import UUID


class PadLauncher:
    def __init__(self, config, opener=None):
        self.config=config
        self.opener=opener or getattr(os,'startfile',None)
        self.attempted=None

    def tick(self, runtime):
        batch=runtime.meta('batch')
        if not batch or batch['state']!='RUNNING' or batch.get('pad_started') or batch['batch_id']==self.attempted:
            return
        self.attempted=batch['batch_id']
        if not self.config.pad_auto_launch:return
        if not self.opener:
            runtime.set_meta('launcher_error','PAD_LAUNCH_UNAVAILABLE');return
        key='workflowId' if self.config.pad_flow_id else 'workflowName'
        value=self.config.pad_flow_id or self.config.pad_flow_name
        try:
            self.opener('ms-powerautomate:/console/flow/run?'+urlencode({key:value,'runId':str(UUID(batch['batch_id']))}))
        except OSError:
            runtime.set_meta('launcher_error','PAD_LAUNCH_FAILED')
