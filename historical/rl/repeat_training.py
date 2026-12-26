"""Localized exact-repeat supervision over captured, verified token identities."""
from dataclasses import replace
from repeat_failure_detector import detect, merge_penalty_spans
from repeat_token_alignment import raw_token_spans
from functools import lru_cache
@lru_cache(maxsize=1)
def get_tokenizer():
    import os
    from pathlib import Path
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(str(Path(os.environ['RL_MODEL_FILE']).parent),local_files_only=True,use_fast=True)

def token_targets(sample, tokenizer, stop_reason):
    """Return full-sample boolean target mask; uncertain token alignment is never guessed."""
    mask=[0]*len(sample.input_ids)
    events=merge_penalty_spans(detect(sample.messages,stop_reason))
    spans={x['message_index']:x for x in sample.node_spans}
    raw_cache={}
    special_ids=set(getattr(tokenizer,'all_special_ids',()))
    skipped=0
    for event in events:
        node=spans.get(event['message_index'])
        if node is None or not node['target']:continue
        content=sample.messages[event['message_index']].get('content')
        if not isinstance(content,str):skipped+=1;continue
        if 'decoded_text' in node or 'text_byte_offsets' in node:
            message_index=event['message_index']
            if message_index not in raw_cache:
                raw_cache[message_index]=raw_token_spans(node,content)
            aligned=raw_cache[message_index]
            if aligned is None or node['end']>len(sample.input_ids):
                skipped+=1;continue
            left=len(content[:event['start']].encode('utf-8'))
            right=len(content[:event['end']].encode('utf-8'))
            for k,start,end in aligned:
                if start>=left and end<=right and end>start and sample.input_ids[k] not in special_ids:
                    if sample.loss_mask[k]!=1:raise ValueError('target is not sampled')
                    mask[k]=1
            continue
        # Compatibility with older captures that have no native text offsets.
        # This path still requires exact token identity and never guesses.
        enc=tokenizer(content,add_special_tokens=False,return_offsets_mapping=True)
        ids=enc['input_ids'];a=node['sampled_start'];b=node['end']
        sampled=sample.input_ids[a:b]
        # Generation may end in EOS/template tokens, but raw text must match its prefix exactly.
        if not ids or sampled[:len(ids)]!=ids:
            skipped+=1;continue
        for k,(start,end) in enumerate(enc['offset_mapping']):
            # A boundary token may also contain normal text. Prefer omitting that token
            # over applying a penalty outside the verified repetition interval.
            if start>=event['start'] and end<=event['end'] and end>start:
                if sample.loss_mask[a+k]!=1:raise ValueError('target is not sampled')
                mask[a+k]=1
    return mask,skipped

def compose_localized(outcomes, native_compose, tokenizer, **kwargs):
    """Preserve graded siblings, exclude ungraded baselines, train failed repeats locally."""
    kept=[];per_sample=[];graded=[];skipped=0
    for outcome in outcomes:
        is_graded=outcome.stop_reason=='complete'
        targets=[]
        for sample in outcome.samples:
            mask,n=token_targets(sample,tokenizer,outcome.stop_reason) if not is_graded else ([0]*len(sample.input_ids),0)
            targets.append(mask);skipped+=n
        has_repeat=any(any(m) for m in targets)
        # Only the local repeat samples are rescued; infrastructure/ungraded failures stay masked.
        rescued=is_graded or has_repeat
        samples=[];row_targets=[]
        for sample,mask in zip(outcome.samples,targets):
            if not any(sample.loss_mask):continue
            first=sample.loss_mask.index(1)
            row_targets.append(mask[first:])
            samples.append(sample if is_graded else replace(sample,loss_mask=mask))
        kept.append(replace(outcome,samples=samples,stop_reason='complete' if rescued else 'context_length'))
        per_sample.append(row_targets);graded.append(is_graded)
    out=native_compose(kept,**kwargs)
    # Compose can change the split point for rescued rows; align to actual captured suffixes.
    masks=[];valid=[];row=0
    for original,modified,is_graded in zip(outcomes,kept,graded):
        emitted=[s for s in modified.samples if any(s.loss_mask)]
        if not emitted:
            masks.append([0]*len(out['response_ids'][row]));valid.append(is_graded);row+=1;continue
        for sample in emitted:
            full,_=token_targets(sample,tokenizer,original.stop_reason) if not is_graded else ([0]*len(sample.input_ids),0)
            first=sample.loss_mask.index(1)
            target=full[first:]
            assert len(target)==len(out['response_ids'][row])
            masks.append(target);valid.append(is_graded);row+=1
    assert row==len(out['response_ids'])
    out['repeat_masks']=masks;out['graded_rows']=valid
    out['rollout_metrics']['repeat/alignment_skipped']=skipped
    out['rollout_metrics']['repeat/target_tokens']=sum(map(sum,masks))
    return out

def install_metadata(data, output):
    if 'repeat_masks' not in output:return
    width=data['response_mask'].shape[1]
    masks=output['repeat_masks']
    if any(len(m)>width for m in masks):raise ValueError('repeat targets exceed training width')
    # Native response tensors are right-aligned (LEFT padded), not right padded.
    data.metadata['repeat_masks']=[[0]*(width-len(m))+list(m) for m in masks]
    data.metadata['graded_rows']=output['graded_rows']

def localized_advantages(trainer,data,ppo_utils,np):
    """Use one group gate for task GRPO and scale-linked local repetition shaping.

    Only graded, final trajectory rows define the baseline and scale. Groups
    need at least two distinct finite scores. All rows of other groups are
    loss-masked, including repetition targets. No batch/history fallback.
    """
    import torch
    if 'repeat_masks' not in data.metadata:return None
    if trainer.cfg.trainer.algorithm.advantage_estimator!='grpo':raise ValueError('localized repeat path requires GRPO')
    device=data['response_mask'].device
    targets=torch.tensor(data.metadata['repeat_masks'],device=device,dtype=torch.bool)
    if len(targets)<len(data['response_mask']):
        targets=torch.cat([targets,torch.zeros_like(data['response_mask'][len(targets):],dtype=torch.bool)])
    last=torch.tensor(data.metadata['is_last_step'],device=device,dtype=torch.bool)
    flags=torch.tensor(data.metadata['graded_rows'],device=device,dtype=torch.bool)
    # Padding must not become a fabricated graded observation.
    if len(flags)<len(last):flags=torch.cat([flags,torch.zeros(len(last)-len(flags),device=device,dtype=torch.bool)])
    if torch.any(targets & flags.unsqueeze(-1)):raise ValueError('graded trajectory has repetition-only targets')
    selected=last & flags
    from collections import defaultdict
    uids=data.metadata['uids'];positions=defaultdict(list)
    for i in torch.where(selected)[0].tolist():positions[uids[i]].append(i)
    scales={};summary=[]
    for uid in dict.fromkeys(uids):
        rows=positions[uid]
        scores=data['rewards'][rows].sum(dim=-1).float()
        if not torch.isfinite(scores).all():raise ValueError('non-finite graded task reward')
        active=len(rows)>=2 and bool(torch.any(scores!=scores[0]))
        # Match native torch.std / GRPO's sample standard deviation convention.
        sigma=scores.std(correction=1) if active else scores.new_tensor(0.)
        if active and (not torch.isfinite(sigma) or sigma<=0):raise ValueError('invalid group reward scale')
        if active:scales[uid]=sigma
        summary.append({'uid':str(uid),'graded_trajectories':len(rows),'active':active,
                        'sigma':float(sigma),'scores':scores.tolist()})
    active_rows=torch.tensor([uid in scales for uid in uids],device=device,dtype=torch.bool)
    selected &= active_rows
    # A zero-advantage group must not dilute token_mean's denominator either.
    data['loss_mask'][~active_rows]=0
    targets &= active_rows.unsqueeze(-1)
    adv=torch.zeros_like(data['rewards']);returns=torch.zeros_like(adv)
    if selected.any():
        idx=np.asarray(data.metadata['uids']);take=selected.cpu().numpy()
        a,r=ppo_utils.compute_advantages_and_returns(token_level_rewards=data['rewards'][selected],response_mask=torch.ones_like(data['response_mask'][selected],dtype=torch.float),index=idx[take],adv_estimator='grpo',values=None,config=trainer.cfg.trainer.algorithm,gamma=trainer.cfg.trainer.algorithm.gamma,lambd=trainer.cfg.trainer.algorithm.lambd,grpo_norm_by_std=trainer.cfg.trainer.algorithm.grpo_norm_by_std)
        traj=(torch.cat([torch.tensor([False],device=device),last[:-1]]).int().cumsum(0))
        for j,position in enumerate(torch.where(selected)[0]):
            rows=(traj==traj[position]) & flags
            adv[rows]=a[j]*data['response_mask'][rows];returns[rows]=r[j]*data['response_mask'][rows]
    if torch.any(targets & ~data['loss_mask'].bool()):raise ValueError('repeat target masked out')
    penalties=adv.new_zeros(len(uids))
    for i,uid in enumerate(uids):
        if uid in scales:
            scale=1. if trainer.cfg.trainer.algorithm.grpo_norm_by_std else scales[uid]
            penalties[i]=-0.05*scale
    adv[targets]=penalties.unsqueeze(-1).expand_as(adv)[targets]
    data.metadata['repeat_masks']=targets[:len(data.metadata['repeat_masks'])].cpu().tolist()
    data.metadata['repeat_penalties']=penalties.cpu().tolist()
    data.metadata['grpo_active_rows']=active_rows.cpu().tolist()
    data.metadata['grpo_group_summary']=summary
    if hasattr(trainer,'all_metrics'):
        trainer.all_metrics.update({'repeat/applied_tokens':int(targets.sum()),
            'grpo/active_groups':len(scales),'grpo/masked_groups':len(summary)-len(scales),
            'repeat/penalty_abs_max':float(penalties.abs().max()) if len(penalties) else 0.})
    data['advantages']=adv;data['returns']=returns
    return data
