"""Run-scoped bounded replay with an atomic snapshot cursor."""
import copy
import json
import threading
import uuid
from collections import deque

class EventService:

    def __init__(self, runs):
        self.runs, self.lock = (runs, threading.RLock())
        self.epoch = uuid.uuid4().hex[:8]
        self.buffers = {}
        self.run_locks = {}

    def resource_lock(self, wid, rid):
        with self.lock:
            return self.run_locks.setdefault((wid, rid), threading.RLock())

    def snapshot(self, wid, rid):
        with self.resource_lock(wid, rid):
            data = self.runs.snapshot(wid, rid)
            key = (wid, rid)
            b = self.buffers.setdefault(key, {'seq': 0, 'signature': None, 'events': deque(maxlen=256)})
            signature = json.dumps({k: v for k, v in data.items() if k not in ('server_time', 'cursor')}, sort_keys=True)
            if signature != b['signature']:
                b['seq'] += 1
                b['signature'] = signature
                data['cursor'] = self.epoch + ':' + str(b['seq'])
                b['events'].append({'schema_version': 1, 'workspace_id': wid, 'run_id': rid, 'event_type': 'metrics_updated', 'cursor': data['cursor'], 'observed_at': data['server_time'], 'data': copy.deepcopy(data)})
            else:
                data['cursor'] = self.epoch + ':' + str(b['seq'])
            return data

    def after(self, wid, rid, cursor):
        snapshot = self.snapshot(wid, rid)
        with self.resource_lock(wid, rid):
            events = list(self.buffers[wid, rid]['events'])
            try:
                epoch, seq = cursor.split(':')
                seq = int(seq)
            except (ValueError, AttributeError):
                epoch, seq = ('', -1)
            if epoch != self.epoch or seq > int(snapshot['cursor'].split(':')[1]) or (events and seq < int(events[0]['cursor'].split(':')[1]) - 1):
                return [{'schema_version': 1, 'workspace_id': wid, 'run_id': rid, 'event_type': 'snapshot_required', 'cursor': snapshot['cursor'], 'observed_at': snapshot['server_time'], 'data': {}}]
            return [copy.deepcopy(e) for e in events if int(e['cursor'].split(':')[1]) > seq]
