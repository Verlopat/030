"""Conditional schedule-randomization sensitivity, preserving subsets and realized blocks."""
import numpy as np
def schedule_sensitivity(metrics,trials,metric,left,right,seed=202603,resamples=99999,batch=256):
    labels=['B1','B2','P1'] if trials.experiment.iloc[0]=='E2' else ['P1','A1','A2']
    pivot=metrics.pivot(index='pid',columns='condition',values=metric).reindex(columns=labels).dropna()
    if pivot.empty:return {'schedule_n':0}
    assignment=trials[['pid','schedule','block']].drop_duplicates().set_index('pid').loc[pivot.index]
    rotation=assignment.schedule.to_numpy()%3
    subsets=assignment.schedule.to_numpy()//3
    blocks=assignment.block.to_numpy()
    values=pivot.to_numpy(); li=labels.index(left);ri=labels.index(right)
    # Under a cyclic schedule reassignment the old condition remains attached to the observed scenario.
    candidates=np.stack([values[np.arange(len(values)),(li-(new-rotation))%3]-values[np.arange(len(values)),(ri-(new-rotation))%3] for new in range(3)],axis=1)
    observed=candidates[np.arange(len(values)),rotation].mean()
    groups=[np.flatnonzero((blocks==b)&(subsets==s)) for b,s in sorted(set(zip(blocks,subsets)))]
    rng=np.random.default_rng(seed);hits=0
    for start in range(0,resamples,batch):
        k=min(batch,resamples-start)
        assigned=np.broadcast_to(rotation,(k,len(rotation))).copy()
        for idx in groups:
            order=np.argsort(rng.random((k,len(idx))),axis=1)
            assigned[:,idx]=rotation[idx][order]
        diffs=candidates[np.arange(len(values))[None,:],assigned].mean(axis=1)
        hits+=np.count_nonzero(np.abs(diffs)>=abs(observed)-1e-12)
    return dict(schedule_n=len(values),schedule_p=(hits+1)/(resamples+1),
                schedule_blocks=len(groups),schedule_test='conditional on observed subset, complete-case membership and realized block counts')
