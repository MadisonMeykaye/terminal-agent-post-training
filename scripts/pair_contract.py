"""Dependency-free checks for frozen trajectory preference rows."""
def validate_pair(row, max_length=32768):
    pn=row.get('prompt_length')
    if not isinstance(pn,int) or isinstance(pn,bool) or pn<1:
        raise ValueError('prompt_length must be a positive integer')
    counts=[]
    for side in ('chosen','rejected'):
        ids=row.get(side+'_input_ids');mask=row.get(side+'_score_mask')
        if not isinstance(ids,list) or not isinstance(mask,list) or len(ids)!=len(mask):
            raise ValueError(side+': input/mask lengths differ')
        if pn>=len(ids) or len(ids)>max_length:
            raise ValueError(side+': invalid full sequence length')
        if any(not isinstance(t,int) or isinstance(t,bool) or t<0 for t in ids):
            raise ValueError(side+': invalid token ID')
        if any(v not in (0,1) for v in mask) or any(mask[:pn]):
            raise ValueError(side+': invalid mask or scored prompt')
        counts.append(sum(mask[1:]))
    if row['chosen_input_ids'][:pn]!=row['rejected_input_ids'][:pn]:
        raise ValueError('shared prefixes differ')
    if counts[0]<=0 or counts[0]!=counts[1]:
        raise ValueError('scored target token counts differ or are empty')
    return {'scored_tokens':counts[0], 'chosen_full_tokens':len(row['chosen_input_ids']),
            'rejected_full_tokens':len(row['rejected_input_ids'])}
