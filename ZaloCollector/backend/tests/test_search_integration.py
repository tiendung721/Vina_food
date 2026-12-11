"""Real Mongo CDC/Elasticsearch tests in randomly named, disposable stores."""
import os
from datetime import timedelta
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.search import Search, SearchUnavailable, projection
from backend.app.search_worker import consume
from shared.models import Message, utcnow

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.getenv('VINAFOOD_RUN_SEARCH_INTEGRATION') != '1', reason='Run scripts/verify_search.py with local Docker')]


@pytest.fixture
def stack(monkeypatch):
    from pymongo import MongoClient
    from backend.app import search_worker
    monkeypatch.setattr(search_worker, 'provision', lambda *args: None)
    suffix = uuid4().hex
    name = 'vinafood_search_test_' + suffix
    index = 'vinafood-search-test-' + suffix
    settings = Settings(mongo_uri=os.environ['TEST_MONGO_URI'], mongo_db=name, env='development',
                        admin_password='synthetic-password-' + suffix, collector_token='synthetic-token-' + suffix,
                        cookie_secure=False, search_enabled=True, elasticsearch_index=index,
                        elasticsearch_alias=index+'-read')
    mongo = MongoClient(settings.mongo_uri, tz_aware=True)
    search = Search(settings)
    try:
        with TestClient(create_app(settings), base_url=settings.base_url) as web:
            response=web.post('/api/v1/auth/login',json={'username':settings.admin_username,'password':settings.admin_password})
            assert response.status_code==200
            web.headers['X-CSRF-Token']=response.json()['csrf_token']
            yield web, mongo[name], search, settings
    finally:
        assert name.startswith('vinafood_search_test_') and index.startswith('vinafood-search-test-')
        mongo.drop_database(name)
        response=search.http.delete('/'+index)
        assert response.status_code in (200,404)
        search.close();mongo.close()


def sample(settings, text='SYNTHETIC Máy in bị lỗi kết nối', n=1):
    return Message(event_id=uuid4(),group_id=settings.group_id,group_name='Nhóm giả lập',
                   frame_id='message-frame_synthetic_search_'+str(n),identity_quality='candidate_frame',
                   sender_name='Nguyễn Văn Thử',sender_source='displayed',timestamp_source='unknown',
                   collected_at=utcnow(),content_raw=text,content_normalized=text)


def sync(db, search):
    consume(db,search,once=True)
    search.request('POST','/'+search.index+'/_refresh')


def test_search_folded_phrase_filters_export_and_statistics(stack):
    web,db,search,settings=stack
    repo=web.app.state.repo
    m=sample(settings);mid=repo.ingest(m,settings.collector_id)[1]
    repo.ingest(sample(settings,'SYNTHETIC Máy đã chuyển sang khu in',2),settings.collector_id)
    assert web.get('/api/v1/messages',params={'q':'may in'}).status_code==503
    sync(db,search)
    result=web.get('/api/v1/messages',params={'q':'may in','search_mode':'all'}).json()
    assert result['total']==2 and result['search_engine']=='elasticsearch'
    phrase={'q':'may in','search_mode':'phrase','time_field':'collected_at'}
    result=web.get('/api/v1/messages',params=phrase).json()
    assert result['total']==1 and result['items'][0]['id']==mid
    assert web.get('/api/v1/messages',params={**phrase,'sender':'nguyen van thu'}).json()['total']==1
    assert web.get('/api/v1/messages',params={**phrase,'group_id':'nonexistent'}).json()['total']==0
    assert web.get('/api/v1/messages',params={**phrase,'date_from':'2099-01-01T00:00:00Z'}).json()['total']==0
    assert web.get('/api/v1/statistics/overview',params=phrase).json()['total']==1
    assert sum(x['count'] for x in web.get('/api/v1/statistics/timeline',params=phrase).json()['items'])==1
    exported=web.get('/api/v1/messages/export',params=phrase)
    assert exported.status_code==200 and 'SYNTHETIC Máy in' in exported.text
    assert len(exported.text.strip().splitlines())==1
    assert web.get('/api/v1/messages',params={'q':'may in','page':101,'page_size':100}).status_code==422
    assert web.get('/api/v1/messages',params={'q':'may in','search_mode':'literal'}).json()['total']==0
    # Looking at the same message again changes last seen, never the dashboard's first observation.
    later=m.model_copy(update={'last_collected_at':m.collected_at+timedelta(seconds=20)})
    assert repo.ingest(later,settings.collector_id)[0]=='duplicate'
    sync(db,search)
    indexed=search.request('GET','/'+search.index+'/_doc/'+mid)['_source']
    assert indexed['collected_at']==projection(db.messages.find_one({'event_id':str(m.event_id)}))['collected_at']
    assert indexed['last_collected_at']!=indexed['collected_at']
    assert search.request('GET','/'+search.alias+'/_count')['count']==2


def test_trash_restore_purge_and_replay_are_synchronized(stack):
    web,db,search,settings=stack
    m=sample(settings);mid=web.app.state.repo.ingest(m,settings.collector_id)[1]
    sync(db,search)
    assert web.post('/api/v1/messages/trash',json={'ids':[mid]}).status_code==200
    # API hydrates from Mongo: delayed index cannot reveal a deleted conversation.
    assert web.get('/api/v1/messages',params={'q':'may in'}).json()['items']==[]
    sync(db,search)
    assert search.request('GET','/'+search.alias+'/_count')['count']==0
    assert web.post('/api/v1/trash/messages/restore',json={'ids':[mid]}).json()['changed']==1
    sync(db,search)
    assert search.request('GET','/'+search.alias+'/_count')['count']==1
    web.post('/api/v1/messages/trash',json={'ids':[mid]})
    web.post('/api/v1/trash/messages/purge',json={'ids':[mid]})
    sync(db,search)
    assert search.request('GET','/'+search.alias+'/_count')['count']==0
    assert web.app.state.repo.ingest(m,settings.collector_id)[0]=='deleted'
    sync(db,search)
    assert search.request('GET','/'+search.alias+'/_count')['count']==0


def test_failed_bulk_preserves_checkpoint_and_recovery_removes_orphans(stack,monkeypatch):
    web,db,search,settings=stack
    repo=web.app.state.repo
    repo.ingest(sample(settings,n=1),settings.collector_id)
    sync(db,search)
    token=db.search_state.find_one({'_id':'messages-v1'})['resume_token']
    repo.ingest(sample(settings,n=2),settings.collector_id)
    original=search.bulk
    def fail(_): raise SearchUnavailable('SYNTHETIC_FAILURE')
    monkeypatch.setattr(search,'bulk',fail)
    with pytest.raises(SearchUnavailable):consume(db,search,once=True)
    assert db.search_state.find_one({'_id':'messages-v1'})['resume_token']==token
    monkeypatch.setattr(search,'bulk',original)
    sync(db,search)
    assert search.request('GET','/'+search.alias+'/_count')['count']==2
    ghost='0'*24
    search.bulk([(ghost,{'message_id':ghost,'content_normalized':'SYNTHETIC ORPHAN'})])
    db.search_state.update_one({'_id':'messages-v1'},{'$unset':{'resume_token':''}})
    sync(db,search)
    assert search.request('GET','/'+search.alias+'/_count')['count']==2
    # Recreating a lost index invalidates its old checkpoint and restores all current records.
    search.request('DELETE','/'+search.index)
    sync(db,search)
    assert search.request('GET','/'+search.alias+'/_count')['count']==2
