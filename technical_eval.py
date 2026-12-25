"""One-command technical evaluation, no human data or external services."""
import csv,json,statistics,time,platform,sys,resource,hashlib,random,os
from pathlib import Path
from dataclasses import asdict
from collections import Counter,defaultdict
from technical import evaluate,canonical,hash_obj
from technical_cases import cases
from external_cases import regression
VARIANTS=('selector','abi','no_binding','no_state','no_intent','no_canonical','full')
def csv_write(path,rows):
    rows=list(rows)
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def percentile(values,q):return sorted(values)[min(len(values)-1,round(q*(len(values)-1)))]
def metrics(rows):
    n=len(rows);allow=sum(r['expected']=='ALLOW' for r in rows); unsafe=n-allow
    return {'n':n,'expected_allow':allow,'expected_deny':sum(r['expected']=='DENY' for r in rows),'expected_unknown':sum(r['expected']=='UNKNOWN' for r in rows),
            'exact':sum(r['expected']==r['observed'] for r in rows),'unsafe_allow':sum(r['expected']!='ALLOW' and r['observed']=='ALLOW' for r in rows),
            'benign_block':sum(r['expected']=='ALLOW' and r['observed']!='ALLOW' for r in rows),
            'effect_eligible':sum(r['effect_eligible'] for r in rows),'effect_exact':sum(r['effect_match'] for r in rows),
            'median_us':round(statistics.median(r['us'] for r in rows),3),'p95_us':round(percentile([r['us'] for r in rows],.95),3)}
def run(out,reps=100):
    out.mkdir(parents=True,exist_ok=True)
    cs=list(cases(reps)); all_rows=[]; distinct=set()
    # warm up all variants; then randomized case/variant order to mitigate drift
    for c in cs[:100]:
        for v in VARIANTS:evaluate(c['raw'],c['snapshot'],c['intent'],v)
    rnd=random.Random(20261226);rnd.shuffle(cs)
    by_var=defaultdict(list); by_group=defaultdict(list); by_scenario=defaultdict(list); files=defaultdict(list)
    for c in cs:
        distinct.add(hash_obj([c['raw'],asdict(c['snapshot']),asdict(c['intent'])]))
        variants=list(VARIANTS);rnd.shuffle(variants)
        row={'id':c['id'],'family':c['family'],'scenario':c['scenario'],'expected':c['expected'],'effect_eligible':int(c['effect'] is not None)}
        for v in variants:
            start=time.perf_counter_ns();actual=evaluate(c['raw'],c['snapshot'],c['intent'],v);us=(time.perf_counter_ns()-start)/1000
            rec={'expected':c['expected'],'observed':actual['decision'],'effect_eligible':int(c['effect'] is not None),'effect_match':int(c['effect'] is not None and actual.get('effect')==c['effect']),'us':us}
            by_var[v].append(rec);by_group[(v,c['family'])].append(rec);by_scenario[(v,c['scenario'])].append(rec)
            row[v]=actual['decision'];row[v+'_effect_match']=rec['effect_match'];row[v+'_us']=round(us,3)
        # consistent column ordering despite randomized execution
        files[c['family']].append({k:row[k] for k in ('id','family','scenario','expected','effect_eligible',*sum(([v,v+'_effect_match',v+'_us'] for v in VARIANTS),[]))})
    agg=[{'variant':v,**metrics(by_var[v])} for v in VARIANTS]
    groups=[{'variant':v,'family':f,**metrics(g)} for (v,f),g in sorted(by_group.items())]
    scenarios=[{'variant':v,'scenario':s,**metrics(g)} for (v,s),g in sorted(by_scenario.items())]
    csv_write(out/'summary.csv',agg);csv_write(out/'family_results.csv',groups);csv_write(out/'scenario_results.csv',scenarios)
    for f,rows in files.items():csv_write(out/f'raw_{f}.csv',sorted(rows,key=lambda r:r['id']))
    external=regression();csv_write(out/'external_regressions.csv',external)
    # Runtime scaling: each batch performs real evaluations; 15 repeats each.
    scale=[]
    for n in (100,500,1000,2500,5000):
        batch=[cs[k%len(cs)] for k in range(n)]
        for trial in range(15):
            t=time.perf_counter_ns()
            for c in batch:evaluate(c['raw'],c['snapshot'],c['intent'])
            scale.append({'size':n,'trial':trial,'seconds':(time.perf_counter_ns()-t)/1e9})
    csv_write(out/'scaling.csv',scale)
    result={'seed':20261225,'replicates_per_stratum':reps,'cases':len(cs),'unique_request_snapshot_intent':len(distinct),'evaluations':len(cs)*len(VARIANTS),'external_cases':len(external),'external_pass':sum(r['pass'] for r in external),'peak_rss_mib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,'methods':agg,
            'platform':platform.platform(),'Python':sys.version,'cpu':next((line.split(':',1)[1].strip() for line in Path('/proc/cpuinfo').read_text().splitlines() if line.startswith('model name')),'unknown'),
            'affinity':len(os.sched_getaffinity(0)),'limitations':'controlled author-created synthetic fixtures and separately written model, adapted external assertions; not EVM or live-chain, no human data'}
    (out/'results.json').write_text(json.dumps(result,indent=2))
    (out/'manifest.json').write_text(json.dumps({'source_sha256':{f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in ('technical.py','transition_oracle.py','technical_cases.py','external_cases.py','technical_eval.py')},'output_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()}},indent=2))
    print(json.dumps(result,indent=2))
    return result
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--reps',type=int,default=100);a=p.parse_args()
    if a.reps<1:p.error('reps must be positive')
    run(a.output,a.reps)
