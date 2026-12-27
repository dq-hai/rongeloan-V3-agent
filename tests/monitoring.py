from pathlib import Path
import json,urllib.request,urllib.error,yaml
ROOT=Path(__file__).resolve().parents[1]
DEPLOY=ROOT/'deploy'
config=yaml.safe_load((DEPLOY/'prometheus.yml').read_text('utf8'))
job=config['scrape_configs'][0]
assert job['job_name']=='rong-api' and job['metrics_path']=='/internal/metrics'
assert 'X-Metrics-Key' in job['http_headers']
alerts=yaml.safe_load((DEPLOY/'alerts.yml').read_text('utf8'))['groups'][0]['rules']
panel=json.loads((DEPLOY/'boards/rong.json').read_text('utf8'))['panels']
ds=yaml.safe_load((DEPLOY/'grafana/datasources/main.yaml').read_text('utf8'))['datasources'][0]
assert len(alerts)==4 and len(panel)==6 and all(p['datasource']['uid']==ds['uid'] for p in panel)
client=urllib.request.build_opener(urllib.request.ProxyHandler({}))
for port,path in [(5188,'/api/v3/health'),(8001,'/health'),(8080,'/api/v3/health')]:
    with client.open(f'http://127.0.0.1:{port}'+path,timeout=4) as r:
        result=json.load(r)
        assert result['status']=='ok'
        if port==8080:assert result['businessReady']
url='http://127.0.0.1:8080'+job['metrics_path']
try:client.open(url,timeout=4)
except urllib.error.HTTPError as ex:assert ex.code==403
else:raise AssertionError('missing authentication')
key=(ROOT/'.local/deploy/metrics.key').read_text('ascii')
with client.open(urllib.request.Request(url,headers={'X-Metrics-Key':key}),timeout=6) as res:
    metrics=res.read().decode()
for m in ['jvm_memory_used_bytes','jvm_memory_max_bytes','jvm_threads_live_threads','hikaricp_connections_acquire_seconds_sum',
          'hikaricp_connections_timeout_total','http_server_requests_seconds_count']:
    assert m in metrics,m
print('Three health probes, 403, authorized scrape and 6 metric families OK. Configuration references: 6 panels, 4 alerts.')
