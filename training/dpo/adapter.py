"""Pretokenized trajectory adapter; DPO loss/reference scoring remain native TRL."""
from dataclasses import dataclass
import torch
from torch.nn.utils.rnn import pad_sequence
from trl import DPOTrainer

REQUIRED={'chosen_input_ids','rejected_input_ids','chosen_score_mask','rejected_score_mask','prompt_length'}

class TrajectoryDPOTrainer(DPOTrainer):
    def _prepare_dataset(self,dataset,processing_class,args,dataset_name):
        missing=REQUIRED-set(dataset.column_names)
        if missing:raise ValueError(f'Missing pretokenized trajectory columns: {missing}')
        # Native preparation re-tokenizes and appends EOS to unfinished negatives.
        # Return the frozen dataset directly. No loss/forward/reference overrides.
        return dataset

@dataclass
class TrajectoryCollator:
    pad_token_id:int
    max_length:int=32768
    def __call__(self,examples):
        ids=[];masks=[]
        for side in ['chosen','rejected']:
            for row in examples:
                seq=row[side+'_input_ids'];score=row[side+'_score_mask'];pn=row['prompt_length']
                if len(seq)!=len(score) or len(seq)>self.max_length:raise ValueError('Length mismatch or truncation would be required')
                if any(score[:pn]) or any(x not in [0,1] for x in score):raise ValueError('Invalid score mask')
                if sum(score[1:])<=0:raise ValueError('No scored targets')
                if row['chosen_input_ids'][:pn]!=row['rejected_input_ids'][:pn]:raise ValueError('Different shared prefixes')
                if sum(row['chosen_score_mask'][1:])!=sum(row['rejected_score_mask'][1:]):raise ValueError('Pair scored lengths differ')
                ids.append(torch.tensor(seq,dtype=torch.long));masks.append(torch.tensor(score,dtype=torch.long))
        batch={'input_ids':pad_sequence(ids,batch_first=True,padding_value=self.pad_token_id),
               'attention_mask':pad_sequence([torch.ones_like(x) for x in ids],batch_first=True,padding_value=0),
               'completion_mask':pad_sequence(masks,batch_first=True,padding_value=0)}
        for k in ['ref_chosen_logps','ref_rejected_logps']:
            if k in examples[0]:batch[k]=torch.tensor([r[k] for r in examples],dtype=torch.float32)
        return batch
