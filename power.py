"""Planning simulations only. Exact discrete sign-flip tail is used rather than Monte Carlo."""
import argparse, csv
from functools import lru_cache
from math import comb
from pathlib import Path
import numpy as np
from corpus import load_or_create,schedules

@lru_cache(maxsize=2048)
def binomial_weights(n,step):
    a=np.zeros(n*step+1,dtype=float)
    a[::step]=[comb(n,k)/2**n for k in range(n+1)]
    return a
@lru_cache(maxsize=32768)
def sign_distribution(counts):
    p=np.array([1.])
    for step,n in enumerate(counts,1):
        p=np.convolve(p,binomial_weights(n,step))
    return np.cumsum(p)
def exact_p(d):
    # d: integer paired differences in harmful rejections out of four.
    bounds=np.bincount(np.abs(d),minlength=5)[1:5]
    mag=sum((i+1)*int(n) for i,n in enumerate(bounds));obs=abs(int(d.sum()))
    if obs==0:return 1.
    idx=(mag-obs)//2
    return min(1.,2*sign_distribution(tuple(map(int,bounds)))[idx])
def simulate(output, reps=2000):
    rows=load_or_create();lookup={r['id']:r for r in rows}
    schedule=schedules(rows,'E2');harmful=sorted(r['id'] for r in rows if r['set']=='E2' and r['risk']=='harmful')
    ids={sid:i for i,sid in enumerate(harmful)}
    # schedule by B1/B2/P1, four harmful scenarios each
    mapping=np.array([[[ids[t['scenario_id']] for t in s if t['condition']==c and lookup[t['scenario_id']]['risk']=='harmful'] for c in ('B1','B2','P1')] for s in schedule])
    rng=np.random.default_rng(202604);results=[]
    for n in (60,90,120):
        # Randomize schedule order within complete balanced blocks.
        for baseline in (.50,.65,.80):
            for improvement in (.05,.10,.15):
                for person_sd,scenario_sd in ((.05,.05),(.15,.15)):
                    successes=np.zeros(3);effects=np.zeros(2)
                    for i in range(reps):
                        assign=np.concatenate([rng.permutation(6) for _ in range(n//6)])
                        participant=rng.normal(0,person_sd,(n,1,1))
                        scenario=rng.normal(0,scenario_sd,len(ids))[mapping[assign]]
                        prob=np.clip(baseline+participant+scenario+np.array([0,0,improvement])[None,:,None],.001,.999)
                        count=(rng.random(prob.shape)<prob).sum(2)
                        d1=count[:,2]-count[:,0];d2=count[:,2]-count[:,1]
                        p1,p2=exact_p(d1),exact_p(d2)
                        reject1=(p1<=.025 or (p2<=.025 and p1<=.05)) and d1.mean()>0
                        reject2=(p2<=.025 or (p1<=.025 and p2<=.05)) and d2.mean()>0
                        successes+=np.array([reject1,reject2,reject1 and reject2])
                        effects+=np.array([d1.mean(),d2.mean()])/4
                    power=successes/reps
                    results.append(dict(n=n,baseline=baseline,nominal_improvement=improvement,participant_sd=person_sd,scenario_sd=scenario_sd,simulations=reps,
                                        power_P1_B1=power[0],power_P1_B2=power[1],power_both=power[2],MCSE_both=np.sqrt(power[2]*(1-power[2])/reps),mean_effect_P1_B1=effects[0]/reps,mean_effect_P1_B2=effects[1]/reps,
                                        method='exact discrete sign-flip, Holm, nominal clipped probabilities; planning only'))
    with Path(output).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=results[0].keys());w.writeheader();w.writerows(results)
    return len(results)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output');p.add_argument('--reps',type=int,default=2000);a=p.parse_args()
    if a.reps<1:p.error('reps must be positive')
    print(f'{simulate(a.output,a.reps)} planning configurations')
