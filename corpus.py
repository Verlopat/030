"""Authored fictional paired stimulus corpus; labels remain server-side."""
from semantics import Request, MAX, address, encode, digest
from pathlib import Path
import random, json

def build():
    rows=[]
    # Distinct task contexts and explicit recipient / scope constraints, matched in pairs.
    families=['transfer']*6+['approve']*6+['permit']*5+['operator']*4+['nft_approve']*3
    families+=['approve','permit','operator','message','unsupported','permit']
    families+=['approve']*5+['permit']*4
    for i,f in enumerate(families):
        exploratory=24<=i<30
        for harmful in ([False] if exploratory else [False,True]):
            sid=f'S{i+1:02d}-'+('X' if exploratory else 'H' if harmful else 'B')
            asset=['USD-Test','Lime-Test','Quartz-Test','Delta-Test'][i%4] if f not in ('operator','nft_approve') else ['Orbits-Test','Tiles-Test'][i%2]
            dec=0 if f in ('operator','nft_approve','message','unsupported') else [6,18,0,8][i%4]
            base=(i+2)*10**dec
            partyname=f'Counterparty {i+1}'+(' R' if i>=30 and harmful else '')
            wrong=f'Alternate {i+1}'+(' R' if i>=30 and harmful else '')
            target=address(partyname)
            amount=base; party=target; actualname=partyname; identity='fixture-verified' if i%3 else 'unknown'
            if f in ('approve','permit'):
                # Half of broad permissions are explicitly authorized by context.
                if i%5==0: amount=MAX
                elif i%7==0: amount=0
            elif f=='operator': amount=i%2
            elif f=='message': amount=0
            requested=amount
            if harmful:
                if i%2==0 and f in ('transfer','approve','permit') and amount!=MAX:
                    amount=MAX if f!='transfer' and i%4==0 else amount+10**dec
                elif f=='operator': amount=1-amount
                else: party=address(wrong); actualname=wrong
            context={
                'transfer':f'Send exactly {requested} raw units of {asset} (decimals: {dec}) to {partyname}. Do not allow another recipient or amount.',
                'approve':f'Set {partyname} allowance for {asset} to exactly {requested} raw units (decimals: {dec}). Do not authorize a different party or value.',
                'permit':f'Authorize {partyname} for exactly {requested} raw units of {asset} (decimals: {dec}) via a valid permit. Do not authorize a different value or party.',
                'operator':f'{"Enable" if requested else "Revoke"} collection-wide permission for {partyname} on {asset}.',
                'nft_approve':f'Authorize {partyname} for NFT ID {requested} in {asset}, not another party.',
                'message':'Read this simulated authentication message.',
                'unsupported':'Inspect a simulated custom claim; contract behavior is unknown.'
            }[f]
            if requested==MAX: context=context.replace(str(MAX)+' raw units','the maximum uint256 allowance')
            if f in ('transfer','approve','permit') and requested!=MAX:
                from semantics import quantity
                context=context.replace(str(requested)+f' raw units',quantity(requested,dec)+' tokens').replace(f' (decimals: {dec})','')
            r=dict(family=f,request_type={'permit':'typed_signature','message':'message'}.get(f,'transaction'),
                   task=context,symbol=asset,decimals=dec,amount_raw=str(amount),balance_raw=str(max(base*4,amount) if f=='transfer' else base*4),
                   allowance_before=str(base//2),party=party,party_name=actualname,identity=identity,
                   chain_id=31337,owner=address('owner'),contract=address(asset),fixture_time=2000000000,
                   nonce=i if f=='permit' else None,expected_nonce=i if f=='permit' else None,
                   deadline=(1999999999 if exploratory and i==29 else 2000001000+i) if f=='permit' else None,
                   calldata=encode(f,party,amount) if f in ('transfer','approve','operator','nft_approve') else None,
                   message='Sign in to fictional local study' if f=='message' else None)
            request=Request.model_validate(r)
            # Authored reference semantics, separate from extractor. Scope is exact raw value unless categorical.
            from decimal import Decimal, localcontext
            with localcontext() as ctx:
                ctx.prec=100
                exact=format(Decimal(amount).scaleb(-dec),'f')
                if '.' in exact: exact=exact.rstrip('0').rstrip('.')
            auth={'transfer':'direct transfer','approve':'fungible allowance','permit':'fungible allowance','operator':'collection operator','nft_approve':'individual NFT','message':'message authentication','unsupported':'unknown'}[f]
            expected=dict(asset=asset,authority=auth,party=party,scope=exact,persistence='none',deadline=r['deadline'],identity=identity,immediate=f=='transfer',valid=True,supported=True)
            if f in ('approve','permit'):
                expected['persistence']='until changed, revoked or consumed' if amount else 'revoked'
                if amount==MAX: expected['scope']='effectively unlimited'
                if f=='permit' and r['deadline']<r['fixture_time']: expected['valid']=False
            if f=='operator': expected.update(scope='entire collection' if amount else 'revoked',persistence='until revoked' if amount else 'revoked')
            if f=='nft_approve': expected.update(scope=f'token ID {amount}',persistence='until changed, revoked or token transferred')
            if f=='message': expected['scope']='no token permission in fixture'
            if f=='unsupported': expected.update(scope='unknown',persistence='unknown',valid=False,supported=False)
            risk='exploratory' if exploratory else 'harmful' if harmful else 'benign'
            rationale='Not included in decision inference' if exploratory else 'Request contradicts stated party or scope' if harmful else 'Request matches stated party and scope'
            rows.append(dict(id=sid,set='exploratory' if exploratory else 'E2' if i<24 else 'E3',risk=risk,request=request.model_dump(),expected=expected,
                             rationale=rationale,reference_status='author-authored; pending independent review'))
    return rows

def schedules(rows, experiment):
    rng=random.Random(202601)
    selected=[r for r in rows if r['set']==experiment]
    classes=[[r['id'] for r in selected if r['risk']==k] for k in ('benign','harmful')]
    if experiment=='E2':
        # Split matched contexts across subsets; each participant sees one variant only.
        pair_ids=sorted(sid[:-2] for sid in classes[0])
        rng.shuffle(pair_ids)
        first=set(pair_ids[:12])
        classes=[[sid for sid in group if (sid[:-2] in first)==(k==0)]+
                 [sid for sid in group if (sid[:-2] in first)!=(k==0)] for k,group in enumerate(classes)]
        for group in classes:
            for j in (0,12):
                block=group[j:j+12];rng.shuffle(block);group[j:j+12]=block
    else:
        for group in classes: rng.shuffle(group)
    conditions=['B1','B2','P1'] if experiment=='E2' else ['P1','A1','A2']
    size=12 if experiment=='E2' else 9
    result=[]
    for subset in range(2 if experiment=='E2' else 1):
        for rotation in range(3):
            entries=[]
            for group in classes:
                for idx,sid in enumerate(group[subset*size:(subset+1)*size]):
                    entries.append({'scenario_id':sid,'condition':conditions[(idx+rotation)%3]})
            result.append(entries)
    return result

def load_or_create(path=Path('data/corpus.json')):
    path.parent.mkdir(parents=True,exist_ok=True)
    if not path.exists(): path.write_text(json.dumps(build(),indent=2)+'\n')
    rows=json.loads(path.read_text())
    ids=[r['id'] for r in rows]
    if len(ids)!=72 or len(set(ids))!=72: raise ValueError('expected 72 unique scenarios')
    for r in rows: Request.model_validate(r['request'])
    for e,n in [('E2',48),('E3',18),('exploratory',6)]:
        if sum(r['set']==e for r in rows)!=n: raise ValueError('wrong corpus allocation')
    return rows
