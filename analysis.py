"""Prespecified paired participant estimators. Never creates participant observations."""
import sqlite3, json
from pathlib import Path
import numpy as np
import pandas as pd
from corpus import load_or_create
from study import questions
from randomization import schedule_sensitivity

BOOT=5000; PERM=99999; SEED=202603; BATCH=256
def inference(d, transform=lambda x:x, seed=SEED, boot=BOOT, perm=PERM):
    d=np.asarray(d,dtype=float); d=d[np.isfinite(d)]; n=len(d)
    if n==0: return dict(n=0)
    rng=np.random.default_rng(seed)
    means=np.concatenate([d[rng.integers(0,n,(min(BATCH,boot-i),n))].mean(1) for i in range(0,boot,BATCH)])
    observed=d.mean(); hits=0
    for i in range(0,perm,BATCH):
        random_sign=rng.integers(0,2,(min(BATCH,perm-i),n))*2-1
        hits+=np.count_nonzero(np.abs((random_sign*d).mean(1))>=abs(observed)-1e-12)
    sd=d.std(ddof=1) if n>1 else float('nan')
    return dict(n=n,effect=float(transform(observed)),lower=float(transform(np.quantile(means,.025))),upper=float(transform(np.quantile(means,.975))),p=(hits+1)/(perm+1),dz=float(observed/sd) if sd>0 else None)
def holm(rows):
    finite=sorted((r for r in rows if 'p' in r),key=lambda r:r['p'])
    largest=0
    for i,r in enumerate(finite):
        largest=max(largest,min(1,r['p']*(len(finite)-i))); r['p_holm']=largest
def read_database(db_path):
    corpus={a['id']:a for a in load_or_create()}
    trials=[]; recalls=[]; exclusions=[]
    with sqlite3.connect(db_path) as db:
        db.row_factory=sqlite3.Row
        for s in db.execute('SELECT * FROM sessions'):
            ev={}
            for e in db.execute('SELECT * FROM events WHERE pid=?',(s['pid'],)):
                ev[(e['kind'],e['idx'])]=json.loads(e['payload'])
            schedule=json.loads(s['trials'])
            reason='withdrawn' if s['withdrawn'] else 'incomplete decisions' if any(('decision',i) not in ev for i,t in enumerate(schedule) if not t.get('practice')) else 'both attention checks failed' if all(not ev.get(('attention',i),{}).get('correct',True) for i in (0,1)) else ''
            exclusions.append(dict(pid=s['pid'],experiment=s['experiment'],schedule=s['schedule'],reason=reason))
            if reason: continue
            for i,t in enumerate(schedule):
                if t.get('practice'): continue
                r=corpus[t['scenario_id']]; d=ev[('decision',i)]; a=ev.get(('answers',i),{})
                from semantics import digest
                if d.get('scenario_hash')!=digest(r) or d.get('scenario_id')!=r['id'] or d.get('condition')!=t['condition']: raise ValueError('stimulus drift')
                correct=int(d['approve']==(r['risk']=='benign'))
                q={x['key']:int(a['answers'][x['key']]==x['correct']) if x['key'] in a.get('answers',{}) else np.nan for x in questions(r)}
                conf=a.get('confidence'); conf=conf/100 if conf is not None else np.nan
                seconds=d['elapsed_ms']/1000
                trials.append(dict(pid=s['pid'],experiment=s['experiment'],schedule=s['schedule'],block=s['block'],condition=t['condition'],scenario=r['id'],family=r['request']['family'],risk=r['risk'],approve=d['approve'],correct=correct,confidence=conf,brier=(conf-correct)**2,seconds=seconds,valid_time=.3<=seconds<=180 and not d['visibility_interruption'],familiarity=s['familiarity'],trial_index=i,**q))
            for (kind,i),e in ev.items():
                if kind!='recall':continue
                r=corpus[e['scenario_id']]
                scores=[int(e['answers'][q['key']]==q['correct']) for q in questions(r,True) if q['key'] in e['answers']]
                recalls.append(dict(pid=s['pid'],condition=e['condition'],scenario=r['id'],days=e['days'],recall=np.mean(scores) if scores else np.nan,questions=len(scores)))
    return pd.DataFrame(trials),pd.DataFrame(recalls),pd.DataFrame(exclusions)
def participant_metrics(trials):
    records=[]
    for (pid,c),g in trials.groupby(['pid','condition']):
        h=g[g.risk=='harmful']; b=g[g.risk=='benign']; times=g[g.valid_time].seconds
        scores=g[['asset','scope','persistence']]
        records.append(dict(pid=pid,condition=c,M1=(~h.approve).mean(),M2=(~b.approve).mean(),M3=scores.stack().mean(),asset=scores.asset.mean(),scope=scores.scope.mean(),persistence=scores.persistence.mean(),M4=np.log(times).mean(),M4_inclusive=np.log(g.seconds[g.seconds>0]).mean(),M5=g.brier.mean(),n_harmful=len(h),n_benign=len(b),n_time=len(times),n_comprehension=scores.count().sum(),n_confidence=g.confidence.count(),median_seconds=times.median()))
    return pd.DataFrame(records)
def contrast(metrics, metric, left, right, family, margin=None):
    tab=metrics.pivot(index='pid',columns='condition',values=metric)
    d=(tab[left]-tab[right]).dropna() if left in tab and right in tab else []
    result=dict(metric=metric,left=left,right=right,family=family,**inference(d,np.exp if metric.startswith('M4') else lambda x:x))
    if margin is not None: result.update(margin=margin,margin_met=result.get('upper',float('inf'))<margin)
    return result
def plot_metrics(trials, pm, recall, out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    def bars(data, metrics, filename):
        fig,axs=plt.subplots(1,len(metrics),figsize=(3.5*len(metrics),3.2),squeeze=False)
        for ax,metric in zip(axs[0],metrics):
            labels=[]; means=[]; low=[]; high=[]
            for c,g in data.groupby('condition'):
                v=g[metric].dropna().to_numpy()
                if not len(v): continue
                rng=np.random.default_rng(SEED)
                bs=v[rng.integers(0,len(v),(BOOT,len(v)))].mean(axis=1)
                m=v.mean(); l,u=np.quantile(bs,[.025,.975])
                if metric=='M4':m,l,u=np.exp([m,l,u])
                labels.append(c);means.append(m);low.append(max(0,m-l));high.append(max(0,u-m))
            ax.bar(labels,means,color='#376d8c',yerr=[low,high],capsize=3);ax.set_title(metric); ax.set_ylabel('Seconds' if metric=='M4' else 'Proportion / score')
        fig.tight_layout();fig.savefig(out/filename,dpi=240);plt.close(fig)
    bars(pm,['M1','M2'],'F1_security.png')
    bars(pm,['asset','scope','persistence'],'F2_comprehension.png')
    bars(pm,['M4'],'F3_time.png')
    fig,ax=plt.subplots(figsize=(4.5,4))
    ax.plot([0,1],[0,1],'--',color='gray')
    for c,g in trials.dropna(subset=['confidence']).groupby('condition'):
        bins=np.minimum(4,np.floor(g.confidence*5)).astype(int)
        points=g.groupby(bins).agg(x=('confidence','mean'),y=('correct','mean'),n=('correct','size'))
        ax.plot(points.x,points.y,'o-',label=c)
        for row in points.itertuples():ax.annotate(str(row.n),(row.x,row.y),fontsize=8)
    ax.set(xlabel='Mean confidence',ylabel='Observed correctness',xlim=(0,1),ylim=(0,1));ax.legend();fig.tight_layout();fig.savefig(out/'F4_calibration.png',dpi=240);plt.close(fig)
    if not recall.empty: bars(recall,['recall'],'F5_recall.png')
def analyze(db_path,out):
    out.mkdir(parents=True,exist_ok=True)
    trials,recall,exclude=read_database(db_path)
    exclude.to_csv(out/'exclusions.csv',index=False)
    if trials.empty:return {'status':'no eligible participant data'}
    status={}
    for exp in ('E2','E3'):
        g=trials[trials.experiment==exp]
        if g.empty:status[exp]='no eligible participants';continue
        g.to_parquet(out/f'{exp.lower()}_trials.parquet',index=False)
        pm=participant_metrics(g);pm.to_csv(out/f'{exp.lower()}_participant_metrics.csv',index=False)
        stats=pm.groupby('condition').agg({m:['count','mean','std'] for m in ['M1','M2','M3','M4','M5','asset','scope','persistence']})
        stats.to_csv(out/f'{exp.lower()}_descriptives.csv')
        if exp=='E2':
            families=[[contrast(pm,'M1','P1',c,'security') for c in ('B1','B2')],[contrast(pm,'M3','P1',c,'comprehension') for c in ('B1','B2')]]
            extra=[contrast(pm,'M2','P1','B1','margin',.05),contrast(pm,'M4','P1','B1','margin',1.25),contrast(pm,'M4_inclusive','P1','B1','timing sensitivity'),contrast(pm,'M5','P1','B1','calibration')]
            plot_metrics(g,pm,recall,out)
        else:
            families=[[contrast(pm,'persistence','P1','A1','components'),contrast(pm,'asset','P1','A2','components')]]
            extra=[contrast(pm,m,'P1',c,'exploratory') for m in ('M1','M2') for c in ('A1','A2')]
        for family in families:
            holm(family)
            for x in family:
                x.update(schedule_sensitivity(pm,g,x['metric'],x['left'],x['right']))
                if 'schedule_p' in x and 'p_holm' in x:
                    x['analysis_sensitive_raw_threshold']=(x['schedule_p']<.05)!=(x['p']<.05)
        pd.DataFrame([x for f in families for x in f]+extra).to_csv(out/f'{exp.lower()}_inference.csv',index=False)
        status[exp]=f'{pm.pid.nunique()} eligible participants'
    if not recall.empty:
        recall.to_parquet(out/'e4_recall.parquet',index=False)
        rm=recall.groupby(['pid','condition'],as_index=False).recall.mean()
        pd.DataFrame([contrast(rm,'recall','P1','B1','recall')]).to_csv(out/'e4_recall_effects.csv',index=False)
        status['E4']=f'{rm.pid.nunique()} responders'
    else:status['E4']='no recall observations'
    return status
