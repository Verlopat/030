"""Small standards-derived regression suite adapted from public OZ v5.4.0 tests.
No upstream test source is copied or executed; addresses/snapshot are local fixtures.
"""
from dataclasses import replace
from technical_cases import make_case,envelope,O,P,Q
from technical import evaluate,canonical,Intent,MAX,ZERO
import random

def regression():
    r=random.Random(42); results=[]
    def check(name,path,c,decision,fields=None):
        out=evaluate(c['raw'],c['snapshot'],c['intent']); actual=out.get('effect',{})
        matches=out['decision']==decision and all(actual.get(k)==v for k,v in (fields or {}).items())
        results.append({'case':name,'source_path':path,'expected_decision':decision,'actual_decision':out['decision'],'expected_fields':str(fields or {}),'pass':matches})
    p20='test/token/ERC20/ERC20.behavior.js'; p721='test/token/ERC721/ERC721.behavior.js'; pp='test/token/ERC20/extensions/ERC20Permit.test.js'
    def adjust(c,**changes):
        a=c['family'];s=replace(c['snapshot'],**changes.pop('snapshot',{}));party=changes.get('party',P);n=changes.get('n',1)
        deadline=changes.get('deadline',1100);nonce=changes.get('nonce',s.nonce)
        s=replace(s,state_party=party);i=Intent(s.chain,s.contract,s.owner,a,party,n,MAX)
        return {**c,'snapshot':s,'intent':i,'raw':canonical(envelope(a,s,party,n,deadline,nonce))}
    c=make_case('transfer','match',r,'x')
    check('transfer all balance',p20,adjust(c,snapshot={'balance':100,'recipient_balance':5},n=100),'ALLOW',{'owner_balance':0,'recipient_balance':105,'immediate_transfer':100})
    check('transfer zero',p20,adjust(c,snapshot={'balance':100,'recipient_balance':5},n=0),'ALLOW',{'owner_balance':100,'recipient_balance':5})
    check('transfer exceeds balance',p20,adjust(c,snapshot={'balance':100},n=101),'DENY')
    check('transfer to zero',p20,adjust(c,party=ZERO,n=0),'DENY')
    c=make_case('approve','match',r,'x')
    check('approve replaces prior value',p20,adjust(c,snapshot={'balance':100,'allowance':99},n=42),'ALLOW',{'allowance':42,'owner_balance':100,'immediate_transfer':0})
    check('approval allowed above balance',p20,adjust(c,snapshot={'balance':1},n=42),'ALLOW',{'allowance':42,'owner_balance':1})
    check('approve zero spender',p20,adjust(c,party=ZERO,n=42),'DENY')
    c=make_case('nft_approve','match',r,'x')
    check('NFT approval set',p721,adjust(c,snapshot={'token_id':42,'token_approved':Q},n=42),'ALLOW',{'token_approved':P,'durable_scope':'token'})
    check('NFT approval cleared',p721,adjust(c,snapshot={'token_id':42,'token_approved':Q},party=ZERO,n=42),'ALLOW',{'token_approved':ZERO,'durable_scope':'none'})
    check('NFT approval requires ownership',p721,adjust(c,snapshot={'token_id':42,'token_owner':Q},n=42),'DENY')
    check('NFT unknown token',p721,adjust(c,snapshot={'token_id':42},n=43),'DENY')
    c=make_case('operator','match',r,'x')
    check('operator grant',p721,adjust(c,snapshot={'operator':False},n=1),'ALLOW',{'operator':True})
    check('operator revoke',p721,adjust(c,snapshot={'operator':True},n=0),'ALLOW',{'operator':False})
    check('operator zero address',p721,adjust(c,party=ZERO,n=1),'DENY')
    c=make_case('permit','match',r,'x')
    check('permit conditional allowance and nonce',pp,adjust(c,snapshot={'nonce':0},n=42,nonce=0,deadline=MAX),'ALLOW',{'allowance':42,'nonce':1,'conditional_on_signature':True})
    check('replayed nonce',pp,adjust(c,snapshot={'nonce':1},n=42,nonce=0,deadline=MAX),'DENY')
    check('expired permit',pp,adjust(c,snapshot={'timestamp':1000},n=42,deadline=999),'DENY')
    return results
