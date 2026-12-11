"""Run isolated search checks inside Docker without publishing Elasticsearch ports."""
import os
from pathlib import Path
import subprocess
from urllib.parse import quote
from dotenv import dotenv_values

ROOT=Path(__file__).resolve().parents[1]


def main():
    values=dotenv_values(ROOT/'.env')
    if values.get('APP_ENV')!='development':raise RuntimeError('Local development checks only')
    env=os.environ.copy()
    env['TEST_MONGO_URI']='mongodb://'+quote(values['MONGO_ROOT_USERNAME'],safe='')+':'+quote(values['MONGO_ROOT_PASSWORD'],safe='')+'@mongo:27017/?authSource=admin'
    env['VINAFOOD_RUN_SEARCH_INTEGRATION']='1'
    command=['docker','compose','run','--rm','-T','--no-deps',
             '-v',str(ROOT/'backend/tests')+':/app/tests:ro',
             '-v',str(ROOT/'backend')+':/app/backend:ro',
             '-v',str(ROOT/'pyproject.toml')+':/app/pyproject.toml:ro',
             '-e','TEST_MONGO_URI','-e','VINAFOOD_RUN_SEARCH_INTEGRATION',
             'search-worker','python','-m','pytest','/app/tests/test_search_integration.py','-q','--tb=short','-p','no:cacheprovider']
    return subprocess.call(command,cwd=ROOT,env=env)


if __name__=='__main__':raise SystemExit(main())
