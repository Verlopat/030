"""Single entry point for reproducible technical runs and gated study operation."""
import argparse, csv, json, os, platform, resource, statistics, subprocess, sys, time
from pathlib import Path
from datetime import datetime, timezone
from importlib.metadata import version
from corpus import load_or_create,schedules
from semantics import Request,extract,render,digest
def write_csv(path, rows):
    if rows:
        with path.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def output_dir():
    root=Path('output');root.mkdir(exist_ok=True)
    i=1
    while True:
        p=root/f'test{i}'
        try:p.mkdir();return p
        except FileExistsError:i+=1
def run():
    out=output_dir(); start=time.monotonic(); utc=datetime.now(timezone.utc).isoformat(); rows=load_or_create()
    checks=[]
    for row in rows:
        observed=extract(Request.model_validate(row['request']))
        for key,expected in row['expected'].items():
            checks.append(dict(scenario=row['id'],family=row['request']['family'],field=key,expected=str(expected),observed=str(observed[key]),match=expected==observed[key],reference_status=row['reference_status']))
        for c in ('B1','B2','P1','A1','A2'):render(Request.model_validate(row['request']),c)
    write_csv(out/'semantic_validation.csv',checks)
    e2=[r for r in rows if r['set']=='E2']; benchmark=[]
    for batch in range(33):
        t=time.perf_counter_ns()
        for row in e2:
            request=Request.model_validate(row['request'])
            for c in ('B1','B2','P1'):render(request,c)
        if batch>=3:benchmark.append(dict(batch=batch-2,seconds=(time.perf_counter_ns()-t)/1e9,process_peak_rss_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024))
    write_csv(out/'benchmark_runs.csv',benchmark)
    durations=[b['seconds'] for b in benchmark]
    env={'utc_start':utc,'python':sys.version,'platform':platform.platform(),'cpu':platform.processor(),'affinity':sorted(os.sched_getaffinity(0)),'ram_bytes':os.sysconf('SC_PAGE_SIZE')*os.sysconf('SC_PHYS_PAGES'),'thread_limits':{k:os.getenv(k) for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')},'power_profile':'not controlled in hosted environment','dependencies':{p:version(p) for p in ('pydantic','fastapi','uvicorn','numpy','pandas','matplotlib','pyarrow')},'corpus_hash':digest(rows)}
    try:env['git_commit']=subprocess.check_output(['git','rev-parse','HEAD'],stderr=subprocess.DEVNULL,text=True).strip()
    except subprocess.CalledProcessError:env['git_commit']=None
    (out/'environment.json').write_text(json.dumps(env,indent=2))
    (out/'schedules.json').write_text(json.dumps({e:schedules(rows,e) for e in ('E2','E3')},indent=2))
    summary={'fixture_count':len(rows),'fields_checked':len(checks),'mismatches':sum(not c['match'] for c in checks),'benchmark_batches':len(benchmark),'median_seconds':statistics.median(durations),'iqr_seconds':statistics.quantiles(durations,n=4)[2]-statistics.quantiles(durations,n=4)[0],'peak_rss_mb':max(b['process_peak_rss_mb'] for b in benchmark),'reference_status':'author-authored, not independently reviewed','E2':'not run: human data required','E3':'not run: human data required','E4':'not run: human follow-up required'}
    summary['elapsed_seconds']=time.monotonic()-start
    (out/'experiment_summary.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))
    if summary['mismatches']:raise SystemExit('Semantic validation failed')
    return out
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--legacy-study',action='store_true');parser.add_argument('--reps',type=int,default=100);parser.add_argument('--power',action='store_true');parser.add_argument('--serve',action='store_true');parser.add_argument('--collect',action='store_true');parser.add_argument('--analyze',action='store_true');parser.add_argument('--db',type=Path,default=Path('private/study.sqlite'));parser.add_argument('--port',type=int,default=8000)
    args=parser.parse_args()
    for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ.setdefault(k,'4')
    if args.collect and not args.serve:parser.error('--collect requires --serve')
    if args.serve:
        if args.collect and (os.environ.get('STUDY_REVIEW_APPROVED')!='yes' or not os.environ.get('STUDY_INVITE_HASHES')):
            parser.error('Collection requires applicable ethics determination, reviewed frozen corpus, and configured study invitations')
        import uvicorn
        from study import create_app
        uvicorn.run(create_app(args.db,args.collect),host='127.0.0.1',port=args.port,access_log=False)
    elif args.legacy_study or args.power or args.analyze:
        out=run()
        if args.power:
            from power import simulate
            print(f'{simulate(out/"planning_power.csv")} planning configurations')
        if args.analyze:
            if not args.db.is_file():parser.error('No study database; refusing fabricated observations')
            from analysis import analyze
            print(analyze(args.db,out/'analysis'))
    else:
        if args.reps<1:parser.error('reps must be positive')
        from technical_eval import run as technical_run
        root=Path('output');root.mkdir(exist_ok=True)
        i=1
        while True:
            out=root/f'technical{i}'
            try:out.mkdir();break
            except FileExistsError:i+=1
        technical_run(out,args.reps)
if __name__=='__main__':main()
