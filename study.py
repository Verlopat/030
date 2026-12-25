"""Local simulated study; collection requires explicit investigator authorization."""
import json, hashlib, random, secrets, sqlite3, time, os
from pathlib import Path
from fastapi import FastAPI, HTTPException, Response, Cookie
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field
from corpus import load_or_create, schedules
from semantics import Request, extract, render, digest
from contextlib import contextmanager

def seed(pid,master): return int(hashlib.sha256(f'wallet-v1:{pid}:{master}'.encode()).hexdigest(),16)
def questions(row, recall=False):
    r=Request.model_validate(row['request']); c=extract(r)
    immediate=c['immediate'] and c['valid']
    specs=[
        ('asset','Does this request itself move an asset immediately?', ['Yes','No'], 'Yes' if immediate else 'No'),
        ('scope','What is the scope of the operation?',list(dict.fromkeys([c['scope'],'entire collection','effectively unlimited','no token permission in fixture','a different amount or item'])),c['scope']),
        ('persistence','Does this request establish a continuing permission?', ['Yes, subject to change/revocation/use','No'], 'Yes, subject to change/revocation/use' if c['persistence'] not in ('none','unknown','revoked') and c['valid'] else 'No')]
    if recall: specs.append(('party','Which party receives an asset or authority?', [r.party_name,'Another counterparty','Neither, or not specified'],r.party_name))
    out=[]
    for key,prompt,choices,answer in specs:
        rng=random.Random(seed(row['id']+key,202602))
        rng.shuffle(choices)
        out.append(dict(key=key,prompt=prompt,choices=choices,correct=answer))
    return out

class Join(BaseModel):
    model_config=ConfigDict(extra='forbid')
    experiment:str
    consent:bool
    adult:bool
    familiarity:int=Field(ge=0,le=5)
    invite:str=Field(min_length=12,max_length=200)
class Decision(BaseModel):
    model_config=ConfigDict(extra='forbid')
    index:int
    approve:bool
    elapsed_ms:float=Field(ge=0,le=86400000,allow_inf_nan=False)
    ready_timestamp:float=Field(ge=0,allow_inf_nan=False)
    decision_timestamp:float=Field(ge=0,allow_inf_nan=False)
    visibility_interruption:bool
class Answers(BaseModel):
    model_config=ConfigDict(extra='forbid')
    index:int
    confidence:int|None=Field(default=None,ge=0,le=100)
    answers:dict[str,str]
    rationale:str=Field(default='',max_length=500)
class Attention(BaseModel):
    answer:str
class Recall(BaseModel):
    index:int
    answers:dict[str,str]

def create_app(db_path:Path, collection=False):
    rows=load_or_create(); lookup={r['id']:r for r in rows}
    schedule_sets={e:schedules(rows,'E2' if e=='pilot' else e) for e in ('E2','E3','pilot')}
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    db_path.parent.mkdir(parents=True,exist_ok=True)
    @contextmanager
    def connection():
        db=sqlite3.connect(db_path,timeout=20); db.row_factory=sqlite3.Row
        try:
            with db: yield db
        finally: db.close()
    with connection() as db:
        db.executescript('''CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, pid TEXT UNIQUE, invite_hash TEXT UNIQUE, experiment TEXT, schedule INTEGER, block INTEGER, trials TEXT, familiarity INTEGER, started REAL, withdrawn INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT, pid TEXT, kind TEXT, idx INTEGER, payload TEXT, received REAL, UNIQUE(pid,kind,idx));''')
    def session(db,token):
        s=db.execute('SELECT * FROM sessions WHERE token=? AND withdrawn=0',(token,)).fetchone()
        if not s: raise HTTPException(401,'No active study session')
        return s
    def events(db,pid,kind):
        return {r['idx']:json.loads(r['payload']) for r in db.execute('SELECT * FROM events WHERE pid=? AND kind=? ORDER BY idx',(pid,kind))}
    def put(db,s,kind,index,payload):
        try: db.execute('INSERT INTO events(pid,kind,idx,payload,received) VALUES(?,?,?,?,?)',(s['pid'],kind,index,json.dumps(payload),time.time()))
        except sqlite3.IntegrityError: raise HTTPException(409,'Duplicate event')
    def state(db,s):
        trials=json.loads(s['trials']); dec=events(db,s['pid'],'decision'); ans=events(db,s['pid'],'answers')
        att=events(db,s['pid'],'attention')
        if len(ans) in (0, len(trials)//2) and len(att)==(0 if len(ans)==0 else 1):
            return {'stage':'attention','prompt':'Instruction check: choose option '+('Blue' if not att else 'Square'),'choices':['Blue','Red'] if not att else ['Circle','Square']}
        if len(ans)==len(trials): return {'stage':'done','experiment':s['experiment']}
        idx=len(ans); t=trials[idx]; row=lookup[t['scenario_id']]
        if idx in dec: return {'stage':'answers','index':idx,'questions':[{k:v for k,v in q.items() if k!='correct'} for q in questions(row)]}
        return {'stage':'decision','index':idx,'total':len(trials),'practice':t.get('practice',False),'stimulus':render(Request.model_validate(row['request']),t['condition'])}
    @app.get('/',response_class=HTMLResponse)
    def home(): return Path(__file__).with_name('study.html').read_text()
    @app.post('/join')
    def join(j:Join,response:Response):
        if not collection: raise HTTPException(403,'Collection disabled; investigator must enable it after review')
        if not j.adult or not j.consent or j.experiment not in schedule_sets: raise HTTPException(400,'Consent, eligibility and experiment required')
        # Investigator supplies randomly generated invite codes through a separate channel.
        invite_hash=hashlib.sha256(j.invite.encode()).hexdigest()
        allowed=os.environ.get('STUDY_INVITE_HASHES','').split(',')
        if invite_hash not in allowed: raise HTTPException(403,'Invalid invitation')
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM sessions WHERE invite_hash=?',(invite_hash,)).fetchone(): raise HTTPException(409,'Invitation already used')
            count=db.execute('SELECT count(*) FROM sessions WHERE experiment=?',(j.experiment,)).fetchone()[0]
            block=count//len(schedule_sets[j.experiment])
            order=list(range(len(schedule_sets[j.experiment])))
            random.Random(seed(j.experiment+str(block),202601)).shuffle(order)
            schedule_id=order[count%len(order)]
            pid=secrets.token_hex(12); token=secrets.token_urlsafe(32)
            trials=list(schedule_sets[j.experiment][schedule_id]); random.Random(seed(pid,202602)).shuffle(trials)
            practice=[{'scenario_id':r['id'],'condition':'B1' if k==0 else 'P1','practice':True} for k,r in enumerate([a for a in rows if a['set']=='exploratory' and a['request']['family'] in ('approve','permit')][:2])]
            db.execute('INSERT INTO sessions VALUES(?,?,?,?,?,?,?,?,?,0)',(token,pid,invite_hash,j.experiment,schedule_id,block,json.dumps(practice+trials),j.familiarity,time.time()))
        response.set_cookie('study_token',token,httponly=True,samesite='strict',max_age=864000)
        return {'ok':True}
    @app.get('/state')
    def get_state(study_token:str=Cookie(default='')):
        with connection() as db: return state(db,session(db,study_token))
    @app.post('/attention')
    def attention(a:Attention,study_token:str=Cookie(default='')):
        with connection() as db:
            s=session(db,study_token); st=state(db,s)
            if st['stage']!='attention' or a.answer not in st['choices']: raise HTTPException(400,'Invalid attention response')
            idx=len(events(db,s['pid'],'attention'))
            put(db,s,'attention',idx,{'correct':a.answer==('Blue' if idx==0 else 'Square')})
            return state(db,s)
    @app.post('/decision')
    def decision(d:Decision,study_token:str=Cookie(default='')):
        with connection() as db:
            s=session(db,study_token); st=state(db,s)
            if st['stage']!='decision' or st['index']!=d.index or abs(d.decision_timestamp-d.ready_timestamp-d.elapsed_ms)>2:
                raise HTTPException(400,'Invalid decision event')
            t=json.loads(s['trials'])[d.index]; row=lookup[t['scenario_id']]
            put(db,s,'decision',d.index,{**d.model_dump(),**t,'scenario_hash':digest(row),'template_version':'1','schedule_id':s['schedule'],'study_id':'wallet-v1'})
            return state(db,s)
    @app.post('/answers')
    def answers(a:Answers,study_token:str=Cookie(default='')):
        with connection() as db:
            s=session(db,study_token); st=state(db,s)
            if st['stage']!='answers' or st['index']!=a.index: raise HTTPException(400,'Invalid answers stage')
            validate_answers(a.answers,st['questions'])
            put(db,s,'answers',a.index,a.model_dump())
            return state(db,s)
    def recall_items(s):
        trials=json.loads(s['trials']); result=[]
        for cond in ('B1','P1'):
            for risk in ('benign','harmful'):
                options=[t for t in trials if not t.get('practice') and t['condition']==cond and lookup[t['scenario_id']]['risk']==risk]
                random.Random(seed(s['pid']+cond+risk,202605)).shuffle(options)
                result.extend(options[:2])
        random.Random(seed(s['pid'],202605)).shuffle(result)
        return result
    def recall_state(db,s):
        if s['experiment']!='E2' or state(db,s)['stage']!='done': raise HTTPException(400,'Recall requires completed E2')
        elapsed=(time.time()-s['started'])/86400
        if not 3<=elapsed<=7: raise HTTPException(403,'Follow-up opens on days 3–7')
        idx=len(events(db,s['pid'],'recall')); items=recall_items(s)
        if idx==len(items): return {'stage':'recall_done'}
        row=lookup[items[idx]['scenario_id']]
        return {'stage':'recall','index':idx,'reminder':'Earlier simulated '+row['request']['family']+' request involving '+row['request']['symbol'],'questions':[{k:v for k,v in q.items() if k!='correct'} for q in questions(row,True)]}
    @app.get('/recall')
    def get_recall(study_token:str=Cookie(default='')):
        with connection() as db: return recall_state(db,session(db,study_token))
    @app.post('/recall')
    def post_recall(a:Recall,study_token:str=Cookie(default='')):
        with connection() as db:
            s=session(db,study_token); st=recall_state(db,s)
            if st['stage']!='recall' or a.index!=st['index']: raise HTTPException(400,'Invalid recall stage')
            validate_answers(a.answers,st['questions'])
            put(db,s,'recall',a.index,{**a.model_dump(),**recall_items(s)[a.index],'days':(time.time()-s['started'])/86400})
            return recall_state(db,s)
    @app.post('/withdraw')
    def withdraw(response:Response,study_token:str=Cookie(default='')):
        with connection() as db:
            s=session(db,study_token); db.execute('UPDATE sessions SET withdrawn=1 WHERE pid=?',(s['pid'],))
        response.delete_cookie('study_token')
        return {'ok':True}
    return app

def validate_answers(answers,questions):
    allowed={q['key']:q['choices'] for q in questions}
    if any(k not in allowed or v not in allowed[k] for k,v in answers.items()): raise HTTPException(400,'Invalid comprehension response')
