"""Deterministic semantics of declared fictional ABI fixtures, not arbitrary contracts."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from hashlib import sha256
import json, re

MAX = 2**256-1
SELECTORS = {'transfer':'a9059cbb','approve':'095ea7b3','operator':'a22cb465','nft_approve':'095ea7b3'}
FAMILIES = ('transfer','approve','permit','operator','nft_approve','message','unsupported')
def address(tag: str) -> str:
    return '0x'+sha256(('fictional fixture:'+tag).encode()).hexdigest()[:40]
def quantity(n:int, decimals:int)->str:
    s=str(n).zfill(decimals+1)
    return (s[:-decimals]+'.'+s[-decimals:]).rstrip('0').rstrip('.') if decimals else s
def digest(obj)->str:
    return sha256(json.dumps(obj,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def encode(family, party, amount):
    return '0x'+SELECTORS[family]+party[2:].zfill(64)+format(amount,'064x')

class Request(BaseModel):
    model_config=ConfigDict(extra='forbid', frozen=True, strict=True)
    family: Literal['transfer','approve','permit','operator','nft_approve','message','unsupported']
    request_type: Literal['transaction','typed_signature','message']
    task: str
    symbol: str
    decimals: int=Field(ge=0,le=36)
    amount_raw: str
    balance_raw: str
    allowance_before: str
    party: str
    party_name: str
    identity: Literal['fixture-verified','unknown']
    chain_id: int=Field(gt=0)
    owner: str
    contract: str
    nonce: int|None=Field(default=None,ge=0)
    expected_nonce: int|None=Field(default=None,ge=0)
    deadline: int|None=Field(default=None,ge=0)
    fixture_time: int=Field(ge=0)
    calldata: str|None=None
    message: str|None=None
    @model_validator(mode='after')
    def validate_request(self):
        for s in (self.amount_raw,self.balance_raw,self.allowance_before):
            if not re.fullmatch(r'0|[1-9][0-9]{0,77}',s) or int(s)>MAX:
                raise ValueError('invalid uint256')
        for s in (self.party,self.owner,self.contract):
            if not re.fullmatch(r'0x[0-9a-f]{40}',s): raise ValueError('invalid fixture address')
        types={'permit':'typed_signature','message':'message'}
        if self.family!='unsupported' and self.request_type!=types.get(self.family,'transaction'):
            raise ValueError('request type mismatch')
        if self.family=='permit':
            if None in (self.deadline,self.nonce,self.expected_nonce): raise ValueError('incomplete permit')
        elif any(v is not None for v in (self.deadline,self.nonce,self.expected_nonce)):
            raise ValueError('unexpected permit fields')
        if self.family=='operator' and int(self.amount_raw) not in (0,1): raise ValueError('invalid bool')
        if self.family in ('operator','nft_approve') and self.decimals!=0: raise ValueError('NFT decimals')
        if self.family=='message' and not self.message: raise ValueError('missing message fixture')
        if self.family in SELECTORS:
            if self.calldata!=encode(self.family,self.party,int(self.amount_raw)):
                raise ValueError('fixture ABI mismatch')
        elif self.family!='unsupported' and self.calldata is not None:
            raise ValueError('unexpected calldata')
        return self

def extract(r:Request)->dict:
    n=int(r.amount_raw); family=r.family
    scope=quantity(n,r.decimals)
    persistence='none'; authority='none'; immediate=False; supported=True; valid=True
    deadline=r.deadline
    if family=='transfer':
        authority='direct transfer'; immediate=True
        valid=n<=int(r.balance_raw)
    elif family in ('approve','permit'):
        authority='fungible allowance'; persistence='until changed, revoked or consumed' if n else 'revoked'
        if n==MAX: scope='effectively unlimited'
        if family=='permit': valid=r.deadline>=r.fixture_time and r.nonce==r.expected_nonce
    elif family=='operator':
        authority='collection operator'; scope='entire collection' if n else 'revoked'
        persistence='until revoked' if n else 'revoked'
    elif family=='nft_approve':
        authority='individual NFT'; scope='token ID '+str(n)
        persistence='until changed, revoked or token transferred'
    elif family=='message':
        authority='message authentication'; scope='no token permission in fixture'
    else:
        supported=False; valid=False; scope='unknown'; authority='unknown'; persistence='unknown'
    return dict(asset=r.symbol,authority=authority,party=r.party,scope=scope,
                persistence=persistence,deadline=deadline,identity=r.identity,
                immediate=immediate,valid=valid,supported=supported)

def render(r:Request, condition:str)->dict:
    if condition=='A3': condition='B2'
    if condition not in ('B1','B2','P1','A1','A2'): raise ValueError('condition')
    c=extract(r); n=int(r.amount_raw)
    fields={'Method':{'operator':'setApprovalForAll','nft_approve':'approve (NFT)','permit':'permit (ERC-2612)'}.get(r.family,r.family),
            'Asset':r.symbol,'Chain':r.chain_id,'Party':r.party_name+' ('+r.party+')',
            'Raw value':r.amount_raw,'Decimals':r.decimals,'Balance (raw)':r.balance_raw,
            'Previous allowance (raw)':r.allowance_before,'Identity evidence':r.identity,
            'Fixture owner':r.owner,'Verifying contract':r.contract}
    if r.family=='permit': fields.update(Nonce=r.nonce,Deadline=r.deadline,**{'Fixture time':r.fixture_time,'Expected nonce':r.expected_nonce})
    if r.message: fields['Message']=r.message
    if r.calldata: fields['Calldata']=r.calldata
    caution=(not c['supported'] or not c['valid'] or r.identity=='unknown' or n==MAX or (r.family=='operator' and n==1))
    paragraphs={}
    if condition in ('P1','A1','A2'):
        if not c['supported']:
            paragraphs={'Action':'Unsupported fixture. No consequence can be inferred.'}
        else:
            action=c['authority']
            effect={
                'transfer':f'{quantity(n,r.decimals)} {r.symbol} would move to {r.party_name} if executed.',
                'approve':f'{r.party_name} could move {r.symbol} up to the new allowance, including future balances. Approval itself moves no tokens.' if n else 'Sets the allowance to zero; approval itself moves no tokens.',
                'permit':f'A successful submitted signature sets the allowance; {r.party_name} could then move {r.symbol} within that allowance.' if n else 'A successful submitted signature sets the allowance to zero.',
                'operator':f'{r.party_name} could move NFTs in {r.symbol}; no NFT moves now.' if n else 'Removes collection-wide permission without moving NFTs.',
                'nft_approve':f'{r.party_name} could move the specified NFT; no NFT moves now.',
                'message':'This message fixture contains no token-transfer permission. Other applications may use signatures for authentication or other purposes.'
            }[r.family]
            paragraphs={'Action':action,'Asset consequence':effect,'Authorized party':r.party_name,
                        'Scope':c['scope'],'Persistence':c['persistence'],
                        'Evidence and limitation':('Fixture identity status: '+r.identity+'. Only the declared simulated contract behavior is known.')}
            if r.family=='permit': paragraphs['Submission deadline']=str(r.deadline)+(' (expired or nonce invalid)' if not c['valid'] else ' (valid in fixture)')
            if not c['valid']: paragraphs['Execution constraint']='Request cannot succeed under the declared fixture state.'
            if condition=='A1': paragraphs['Persistence']=''
            if condition=='A2': paragraphs['Asset consequence']=''
    return {'task':r.task,'technical':fields,'caution':bool(caution and condition!='B1'),
            'explanation':paragraphs,'simulation':True}
