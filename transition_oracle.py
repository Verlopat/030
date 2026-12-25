""" separately implemented ledger-style reference; no import of the evaluator.

The generator passes decoded semantic facts, not the untrusted envelope. This model
is authored for this study from ERC20/ERC721/ERC2612 and OpenZeppelin v5.4.0
test behavior, not an independently maintained EVM.
"""
from copy import deepcopy
LIMIT=(1<<256)-1; NULL='0x'+'0'*40
def reference(s,action,party,value,deadline=None,nonce=None):
    state={'accounts':{s.owner:s.balance},'permissions':{(s.owner,party):s.allowance},
           'approvals':{s.token_id:s.token_approved},'operators':{(s.owner,party):s.operator},
           'nonces':{s.owner:s.nonce}}
    if party!=s.owner:state['accounts'][party]=s.recipient_balance
    before=deepcopy(state)
    key=(s.owner,party); conditional=action=='permit'
    if action=='transfer':
        if party==NULL or state['accounts'][s.owner]<value:return None
        if party!=s.owner and state['accounts'][party]+value>LIMIT:return None
        state['accounts'][s.owner]-=value;state['accounts'][party]+=value
    elif action in ('approve','permit'):
        if party==NULL:return None
        if conditional:
            if nonce!=state['nonces'][s.owner] or deadline<s.timestamp or state['nonces'][s.owner]==LIMIT:return None
            state['nonces'][s.owner]+=1
        state['permissions'][key]=value
    elif action=='operator':
        if party==NULL:return None
        state['operators'][key]=value==1
    elif action=='nft_approve':
        if value not in state['approvals'] or s.token_owner!=s.owner:return None
        state['approvals'][value]=party
    else:raise ValueError(action)
    scope='none'
    if action in ('approve','permit') and state['permissions'][key]:scope='maximum' if state['permissions'][key]==LIMIT else 'bounded'
    if action=='operator' and state['operators'][key]:scope='collection'
    if action=='nft_approve' and state['approvals'][s.token_id]!=NULL:scope='token'
    return {'action':action,'party':party,'value':value,'owner_balance':state['accounts'][s.owner],
            'recipient_balance':state['accounts'][party] if party!=s.owner else s.recipient_balance,
            'allowance':state['permissions'][key],'token_approved':state['approvals'][s.token_id],
            'operator':state['operators'][key],'nonce':state['nonces'][s.owner],
            'immediate_transfer':before['accounts'][s.owner]-state['accounts'][s.owner],
            'durable_scope':scope,'submission_deadline':deadline,'conditional_on_signature':conditional}
