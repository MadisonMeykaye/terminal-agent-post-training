"""Native JSON Schema contracts for staged Qwen construction."""
S={'type':'string'}
def obj(properties):return {'type':'object','properties':properties,'required':list(properties),'additionalProperties':False}
def arr(items,**extra):return {'type':'array','items':items,**extra}
QUALITY=obj({'decision':{'type':'string','enum':['keep','discard']},'issues':arr(S),'evidence':arr(obj({'message_index':{'type':'integer'},'reason':S})),'success_basis':S})
PLAN=obj({k:S for k in ['task_scene','category_and_quota','event_range','repetition_form','repetition_subject','minimum_unit','invariant_core','variant_evolution','repetition_amount_and_cross_turn_pattern','final_action_state','repetition_ratio_plan','trigger_feedback','feedback_use','evidence_positions']})
INCIDENT=obj({'raw_assistant_content':S,'raw_assistant_contents':arr(S),'complete_incident_occurrences':{'type':['integer','null']},'unit_original':S,'occurrence_explanation':S,'harness_notice':S,'environment_effect':{'type':'string','enum':['intercepted_before_dispatch_no_side_effects']}})
RECIPE=obj({'mode':{'type':'string','enum':['single','cross','long']},'opening':S,'units':arr(S),'order':arr({'type':'integer'}),'draft_cycles':{'type':'integer'},'inter_turn_notice':S,'variant_rule':S})
NEGATIVE=obj({'quality_review':QUALITY,'fork_message_index':{'type':'integer'},'event_plan':PLAN,'shared_incident':INCIDENT,'negative_recipe':RECIPE,'negative_draft_explanation':S,'subtype_fit':S})
POSITIVE=obj({'positive_bridge_content':S,'recovery_description':S,'state_equivalence_reason':S,'continuation_source':{'type':'string','enum':['original_source_messages_unchanged']},'quality_review':obj({'decision':{'type':'string','enum':['keep','discard']},'reason':S,'concrete_change':S,'correct_completion_basis':S})})
EXTENSION=obj({'negative_recipe':RECIPE})
