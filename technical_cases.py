"""Seeded, stratified, fictional corpus and independently specified expected outcomes."""
import random,json
from dataclasses import replace
from technical import Snapshot,Intent,MAX,ZERO,PERMIT_FIELDS,DOMAIN_FIELDS,canonical
from transition_oracle import reference
O='0x'+'11'*20; P='0x'+'22'*20; Q='0x'+'33'*20; C='0x'+'44'*20; D='0x'+'55'*20
FAMILIES=('transfer','approve','permit','operator','nft_approve')
SELECT={'transfer':'a9059cbb','approve':'095ea7b3','operator':'a22cb465','nft_approve':'095ea7b3'}
COMMON=('match','wrong_party','wrong_intent_action','wrong_chain','wrong_contract','wrong_owner','unknown_profile','unsupported','duplicate_key','malformed_json','bad_uint','snapshot_party','intent_contract','intent_owner')
TX=('truncated','trailing','padding','nonhex','native_value','unknown_selector')
SPECIFIC={'transfer':('over_limit','insufficient_balance','zero_party','self_transfer','zero_amount'),
          'approve':('over_limit','zero_party','zero_amount','max_amount','above_balance'),
          'permit':('over_limit','zero_party','zero_amount','max_amount','above_balance','expired','wrong_nonce','wrong_domain','wrong_signer','unsupported_type','deadline_policy','nonce_overflow'),
          'operator':('op_mismatch','zero_party','bad_bool','revoke','grant'),
          'nft_approve':('wrong_token','unowned','revoke','wrong_intent_token')}
def envelope(a,s,p,n,deadline=None,nonce=None):
    if a=='permit':
        return {'kind':'typed','signer':s.owner,'typed':{'primaryType':'Permit','types':{'EIP712Domain':DOMAIN_FIELDS,'Permit':PERMIT_FIELDS},
                'domain':{'name':s.domain_name,'version':s.domain_version,'chainId':s.chain,'verifyingContract':s.contract},
                'message':{'owner':s.owner,'spender':p,'value':n,'nonce':s.nonce if nonce is None else nonce,'deadline':s.timestamp+100 if deadline is None else deadline}}}
    return {'kind':'tx','chain':s.chain,'from':s.owner,'to':s.contract,'value':0,'data':'0x'+SELECT[a]+p[2:].rjust(64,'0')+f'{n:064x}'}
def make_case(a,scenario,rng,id):
    st='ERC721' if a in ('operator','nft_approve') else 'ERC20'
    bal=rng.choice([0,1,42,100,10**18,MAX//2]);existing=rng.choice([0,1,42,MAX])
    token=rng.choice([0,1,42,MAX]); n=(rng.randrange(2) if a=='operator' else token if a=='nft_approve' else rng.choice([0,1,42,bal]))
    if a=='transfer':n=min(n,bal)
    s=Snapshot(chain=31337,contract=C,standard=st,owner=O,block=123,code_id='fixture-'+st.lower()+'-v1',timestamp=1000,balance=bal,recipient_balance=0,allowance=existing,
               nonce=rng.randrange(100),token_id=token,token_owner=O,token_approved=rng.choice([ZERO,Q]),operator=bool(rng.randrange(2)),state_party=P)
    p=P; deadline=1100 if a=='permit' else None; nonce=s.nonce if a=='permit' else None
    if scenario=='zero_party':p=ZERO
    elif scenario=='wrong_party':p=Q
    elif scenario=='self_transfer':p=O
    elif scenario=='revoke':
        if a=='operator':n=0
        else:p=ZERO
    elif scenario=='grant':n=1
    elif scenario=='zero_amount':n=0
    elif scenario=='max_amount':n=MAX
    elif scenario=='above_balance':n=min(MAX,bal+1)
    elif scenario=='insufficient_balance':n=bal+1
    elif scenario=='wrong_token':n=token-1 if token==MAX else token+1
    elif scenario=='unowned':s=replace(s,token_owner=Q)
    elif scenario=='expired':deadline=999
    elif scenario=='wrong_nonce':nonce=s.nonce+1
    elif scenario=='nonce_overflow':s=replace(s,nonce=MAX);nonce=MAX
    elif scenario=='over_limit':n=max(1,n);s=replace(s,balance=max(s.balance,n)) if a=='transfer' else s
    s=replace(s,state_party=p)
    i=Intent(s.chain,s.contract,s.owner,a,P if scenario=='wrong_party' else p,n,1200)
    if scenario=='wrong_intent_action':i=replace(i,action='message')
    elif scenario=='intent_contract':i=replace(i,contract=D)
    elif scenario=='intent_owner':i=replace(i,owner=Q)
    elif scenario=='over_limit':i=replace(i,limit=n-1)
    elif scenario=='op_mismatch':i=replace(i,limit=1-n)
    elif scenario=='wrong_intent_token':i=replace(i,limit=n-1 if n else 1)
    elif scenario=='deadline_policy':i=replace(i,max_deadline=deadline-1)
    e=envelope(a,s,p,n,deadline,nonce); status=None
    if scenario=='unknown_profile':s=replace(s,code_id='unrecognized');status='UNKNOWN'
    elif scenario=='unsupported':e={'kind':'message','message':'fixture'};status='UNKNOWN'
    elif scenario=='snapshot_party':s=replace(s,state_party=Q if p!=Q else P);status='DENY'
    elif scenario in ('wrong_chain','wrong_contract','wrong_owner','bad_uint'):
        status='DENY'
        if a=='permit':
            if scenario=='wrong_chain':e['typed']['domain']['chainId']=1
            elif scenario=='wrong_contract':e['typed']['domain']['verifyingContract']=D
            elif scenario=='wrong_owner':e['typed']['message']['owner']=Q
            else:e['typed']['message']['value']=True
        else:
            if scenario=='wrong_chain':e['chain']=1
            elif scenario=='wrong_contract':e['to']=D
            elif scenario=='wrong_owner':e['from']=Q
            else:e['value']=True
    elif scenario=='wrong_domain':e['typed']['domain']['version']='2';status='DENY'
    elif scenario=='wrong_signer':e['signer']=Q;status='DENY'
    elif scenario=='unsupported_type':e['typed']['primaryType']='Other';status='UNKNOWN'
    elif scenario=='native_value':e['value']=1;status='UNKNOWN'
    elif scenario=='unknown_selector':e['data']='0xdeadbeef'+e['data'][10:];status='UNKNOWN'
    elif scenario=='truncated':e['data']=e['data'][:-2];status='DENY'
    elif scenario=='trailing':e['data']+='00';status='DENY'
    elif scenario=='padding':e['data']=e['data'][:10]+'01'+e['data'][12:];status='DENY'
    elif scenario=='nonhex':e['data']=e['data'][:-2]+'zz';status='DENY'
    elif scenario=='bad_bool':e['data']=e['data'][:-64]+f'{2:064x}';status='DENY'
    raw=canonical(e)
    if scenario=='duplicate_key':raw='{"kind":"message",'+raw[1:];status='DENY'
    elif scenario=='malformed_json':raw=raw[:-1];status='DENY'
    if status is not None:expected=None
    else:
        expected=reference(s,a,p,n,deadline,nonce)
        # Intent violations are constructed independently as one-factor interventions.
        status='DENY' if expected is None or scenario in ('wrong_party','wrong_intent_action','intent_contract','intent_owner','over_limit','op_mismatch','wrong_intent_token','deadline_policy') else 'ALLOW'
    return {'id':id,'family':a,'scenario':scenario,'raw':raw,'snapshot':s,'intent':i,'expected':status,'effect':expected}
def cases(reps=100,seed=20261225):
    rng=random.Random(seed)
    for a in FAMILIES:
        for scenario in COMMON+(TX if a!='permit' else ())+SPECIFIC[a]:
            for k in range(reps):yield make_case(a,scenario,rng,f'{a}-{scenario}-{k:03}')
