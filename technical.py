"""Consequence-bound, fail-closed review of canonical pre-signing requests.

Model scope: specifically registered OpenZeppelin-style ERC20/ERC721 fixtures and
ERC2612 typed requests before signing. No live RPC, signature generation, or EVM.
Trusted snapshot and intent must originate independently of the untrusted envelope.
"""
import hashlib, json, re
from dataclasses import dataclass, asdict
MAX=2**256-1; ZERO='0x'+'0'*40
SELECTORS={'a9059cbb':'transfer','095ea7b3':'approve','a22cb465':'operator'}
ADDR=re.compile(r'0x[0-9a-fA-F]{40}\Z')
class Reject(ValueError): pass
class Unknown(ValueError): pass

def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)
def hash_obj(x):return hashlib.sha256(canonical(x).encode()).hexdigest()
def address(s):
    if not isinstance(s,str) or not ADDR.fullmatch(s):raise Reject('bad address')
    return s.lower()
def uint(x):
    # JSON integers only: reject bools, negative, floats, oversized.
    if type(x) is not int or not 0<=x<=MAX:raise Reject('bad uint256')
    return x
def exact(obj,keys):
    if not isinstance(obj,dict) or set(obj)!=set(keys):raise Reject('schema mismatch')
def parse_json(raw):
    if not isinstance(raw,(str,bytes)) or len(raw)>16384:raise Reject('oversized envelope')
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result:raise Reject('duplicate JSON key')
            result[k]=v
        return result
    try:return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda x: (_ for _ in ()).throw(Reject('nonfinite JSON')))
    except (ValueError,TypeError,RecursionError) as e:raise Reject('invalid JSON') from e

@dataclass(frozen=True)
class Snapshot:
    chain:int; contract:str; standard:str; owner:str; block:int; code_id:str
    timestamp:int; balance:int; recipient_balance:int; allowance:int
    nonce:int; token_id:int; token_owner:str; token_approved:str; operator:bool
    state_party:str; domain_name:str='FixtureToken'; domain_version:str='1'
@dataclass(frozen=True)
class Intent:
    chain:int;contract:str;owner:str;action:str;party:str;limit:int
    max_deadline:int=MAX
@dataclass(frozen=True)
class Call:
    action:str;party:str;value:int;owner:str;contract:str;chain:int
    deadline:int|None=None;nonce:int|None=None
@dataclass(frozen=True)
class Effect:
    action:str;party:str;value:int
    owner_balance:int;recipient_balance:int;allowance:int
    token_approved:str;operator:bool;nonce:int
    immediate_transfer:int;durable_scope:str;submission_deadline:int|None
    conditional_on_signature:bool

PERMIT_FIELDS=[{'name':'owner','type':'address'},{'name':'spender','type':'address'},{'name':'value','type':'uint256'},{'name':'nonce','type':'uint256'},{'name':'deadline','type':'uint256'}]
DOMAIN_FIELDS=[{'name':'name','type':'string'},{'name':'version','type':'string'},{'name':'chainId','type':'uint256'},{'name':'verifyingContract','type':'address'}]
def valid_snapshot(s):
    for a in (s.contract,s.owner,s.token_owner,s.token_approved,s.state_party):address(a)
    for n in (s.chain,s.block,s.timestamp,s.balance,s.recipient_balance,s.allowance,s.nonce,s.token_id):uint(n)
    if s.chain==0 or s.owner==ZERO or s.contract==ZERO or type(s.operator) is not bool:raise Reject('bad snapshot')
    # This profile registry is fixture metadata, not on-chain bytecode attestation.
    if (s.standard,s.code_id) not in {('ERC20','fixture-erc20-v1'),('ERC721','fixture-erc721-v1')}:raise Unknown('unregistered code profile')
def decode(raw,s,*,bind_context=True,strict=True):
    env=parse_json(raw)
    if not isinstance(env,dict):raise Reject('not an object')
    kind=env.get('kind')
    if kind=='tx':
        exact(env,('kind','chain','from','to','data','value'))
        chain=uint(env['chain']); owner=address(env['from']); contract=address(env['to'])
        if uint(env['value'])!=0:raise Unknown('native value outside scope')
        if bind_context and (chain,owner,contract)!=(s.chain,s.owner,s.contract):raise Reject('context mismatch')
        data=env['data']
        if not isinstance(data,str) or not re.fullmatch(r'0x[0-9a-fA-F]{136}',data):raise Reject('noncanonical fixed ABI length')
        b=bytes.fromhex(data[2:]); selector=b[:4].hex()
        if selector not in SELECTORS:raise Unknown('unsupported selector')
        action=SELECTORS[selector]
        if strict and any(b[4:16]):raise Reject('noncanonical address padding')
        party='0x'+b[16:36].hex(); value=int.from_bytes(b[36:68],'big')
        if action=='approve' and s.standard=='ERC721':action='nft_approve'
        if ((s.standard=='ERC20' and action not in ('approve','transfer')) or
            (s.standard=='ERC721' and action not in ('nft_approve','operator'))):raise Unknown('selector/profile mismatch')
        if action=='operator' and value not in (0,1):raise Reject('noncanonical bool')
        return Call(action,party,value,owner,contract,chain)
    if kind=='typed':
        exact(env,('kind','signer','typed'))
        signer=address(env['signer']); td=env['typed'];exact(td,('types','primaryType','domain','message'))
        if s.standard!='ERC20':raise Unknown('permit profile mismatch')
        if td['primaryType']!='Permit' or td['types']!={'EIP712Domain':DOMAIN_FIELDS,'Permit':PERMIT_FIELDS}:raise Unknown('unsupported typed schema')
        dom=td['domain'];msg=td['message'];exact(dom,('name','version','chainId','verifyingContract'));exact(msg,('owner','spender','value','nonce','deadline'))
        owner=address(msg['owner']);contract=address(dom['verifyingContract']);chain=uint(dom['chainId'])
        if bind_context and ((chain,signer,owner,contract)!=(s.chain,s.owner,s.owner,s.contract) or
            dom['name']!=s.domain_name or dom['version']!=s.domain_version):raise Reject('permit context mismatch')
        return Call('permit',address(msg['spender']),uint(msg['value']),owner,contract,chain,deadline=uint(msg['deadline']),nonce=uint(msg['nonce']))
    raise Unknown('unsupported envelope')
def predict(c,s,*,check_state=True):
    a,p,n=c.action,c.party,c.value
    bal,other,allow,approved,operator,nonce=s.balance,s.recipient_balance,s.allowance,s.token_approved,s.operator,s.nonce
    delta=0;scope='none'
    if a=='transfer':
        if check_state and (p==ZERO or n>bal or (p!=s.owner and other+n>MAX)):raise Reject('transfer would fail')
        if p!=s.owner:bal-=n;other+=n;delta=n
    elif a in ('approve','permit'):
        if p==ZERO:raise Reject('zero spender')
        if a=='permit':
            if check_state and (c.nonce!=nonce or c.deadline<s.timestamp or nonce==MAX):raise Reject('permit nonce/deadline')
            nonce+=1
        allow=n;scope='none' if n==0 else 'maximum' if n==MAX else 'bounded'
    elif a=='operator':
        if p==ZERO:raise Reject('zero operator')
        operator=bool(n);scope='collection' if operator else 'none'
    elif a=='nft_approve':
        if check_state and (n!=s.token_id or s.token_owner!=s.owner):raise Reject('not owned or unknown NFT')
        approved=p;scope='none' if p==ZERO else 'token'
    return Effect(a,p,n,bal,other,allow,approved,operator,nonce,delta,scope,c.deadline,a=='permit')
def complies(c,i):
    if (c.chain,c.contract,c.owner,c.action,c.party)!=(i.chain,i.contract,i.owner,i.action,i.party):return False
    if c.action in ('operator','nft_approve'):return c.value==i.limit
    if c.action=='permit' and c.deadline>i.max_deadline:return False
    return c.value<=i.limit
def evaluate(raw,s,i,variant='full'):
    try:
        if variant=='selector':
            # Constructed conventional heuristic: broad approvals only, no ABI or state checks.
            e=parse_json(raw)
            if not isinstance(e,dict):raise Reject('not object')
            if e.get('kind')=='tx':
                data=e.get('data','')
                if not isinstance(data,str) or len(data)<10 or data[2:10].lower() not in SELECTORS:raise Unknown('unknown selector')
                act=SELECTORS[data[2:10].lower()]
                try:n=int(data[-64:],16)
                except ValueError:raise Reject('not hex')
            elif e.get('kind')=='typed':
                act='permit';n=uint(e['typed']['message']['value'])
            else:raise Unknown('unknown envelope')
            return {'decision':'DENY' if (act=='operator' and n==1) or (act in ('approve','permit') and n==MAX) else 'ALLOW'}
        valid_snapshot(s) if variant!='no_binding' else None
        c=decode(raw,s,bind_context=variant!='no_binding',strict=variant!='no_canonical')
        if variant=='abi':
            return {'decision':'DENY' if c.value==MAX and c.action in ('approve','permit') or c.action=='operator' and c.value==1 else 'ALLOW'}
        if variant!='no_binding' and c.party!=s.state_party:raise Reject('snapshot party mismatch')
        effect=predict(c,s,check_state=variant!='no_state')
        decision='ALLOW' if variant=='no_intent' or complies(c,i) else 'DENY'
        return {'decision':decision,'effect':asdict(effect),'reason':'intent satisfied' if decision=='ALLOW' else 'intent mismatch',
                'binding':{'request_sha256':hash_obj(parse_json(raw)),'snapshot_sha256':hash_obj(asdict(s)),'intent_sha256':hash_obj(asdict(i))},
                'assumption':'registered fixture semantics only; permit effect conditional on valid signature and submission'}
    except Unknown as exc:return {'decision':'UNKNOWN','reason':str(exc)}
    except (Reject,KeyError,TypeError,AttributeError,OverflowError,RecursionError) as exc:return {'decision':'DENY','reason':str(exc)}
