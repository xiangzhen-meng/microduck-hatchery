import copy
import json
import threading
from pathlib import Path
from adapters.runtime import probe, close_workers
from server.domain import ApiError
from adapters.source_revision import source_revision

class CatalogService:

    def __init__(self, workspaces):
        self.workspaces = workspaces
        self.fixture = json.loads((Path(__file__).resolve().parents[2] / 'fixtures/catalog.json').read_text())
        self.cache, self.lock = ({}, threading.RLock())
        self.workspace_locks = {}
        self.identities = {}
        self.repository = workspaces.repository

    def resource_lock(self, wid):
        with self.lock:
            return self.workspace_locks.setdefault(wid, threading.RLock())

    def ensure_source(self, wid, workspace):
        identity = source_revision(workspace['repo_path'])
        previous = self.identities.get(wid)
        if previous == identity:
            return identity
        if previous is not None:
            close_workers(workspace['repo_path'], 'catalog_probe.py')
            for key in list(self.cache):
                if key[0] == wid:
                    del self.cache[key]
        else:
            persisted = self.repository.read('catalog_cache', {}).get(wid, {})
            if persisted.get('identity') == identity:
                for name, data in persisted.get('entries', {}).items():
                    self.cache[wid, name] = data
        self.identities[wid] = identity
        return identity

    def persist(self, wid, identity):
        with self.repository.lock:
            data = self.repository.read('catalog_cache', {})
            data[wid] = {'identity': identity, 'entries': {
                name: value for (workspace_id, name), value in list(self.cache.items()) if workspace_id == wid}}
            self.repository.write('catalog_cache', data)

    def list(self, wid, refresh=False):
        w = self.workspaces.get(wid)
        if w['source'] == 'fixture':
            return {'workspace_id': wid, 'source': 'fixture', 'tasks': [{'task_id': x['task_id'], 'title': x['title']} for x in self.fixture], 'catalog_revision': 'fixture-v1'}
        key = (wid, 'catalog')
        with self.resource_lock(wid):
            identity = self.ensure_source(wid, w)
            if refresh:
                close_workers(w['repo_path'], 'catalog_probe.py')
                for k in list(self.cache):
                    if k[0] == wid:
                        del self.cache[k]
                self.persist(wid, identity)
            if key not in self.cache:
                self.cache[key] = probe(w, 'catalog_probe.py')
                self.persist(wid, identity)
            return dict(self.cache[key], workspace_id=wid)

    def config(self, wid, task_id):
        w = self.workspaces.get(wid)
        if w['source'] == 'fixture':
            for task in self.fixture:
                if task['task_id'] == task_id:
                    return dict(copy.deepcopy(task), workspace_id=wid, source='fixture')
            raise ApiError(404, 'task_missing', '任务未注册')
        with self.resource_lock(wid):
            identity = self.ensure_source(wid, w)
            if task_id not in [x['task_id'] for x in self.list(wid)['tasks']]:
                raise ApiError(404, 'task_missing', '任务未注册')
            key = (wid, task_id)
            if key not in self.cache:
                self.cache[key] = probe(w, 'catalog_probe.py', ['--task', task_id])
                self.persist(wid, identity)
            return dict(copy.deepcopy(self.cache[key]), workspace_id=wid)
