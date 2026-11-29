def screen(ad_slot,request,context):
    total=request['spent']+request['budget']
    accrued=max(0,min(100,request['percent']+12))*total//100
    legal=max(0,min(request['budget'],accrued-request['spent']))
    context['paced_limit_cents']=legal
    checks=[(bool(context['matched_audience']),'目标听众未覆盖'),(request['category'] not in ad_slot['neighbors'],'同集竞品冲突'),
            (ad_slot['frequency']<request['max_repeats'],'频次触顶'),(ad_slot['hours']<=request['hours'],'首播错过投放窗'),
            (context['charge_cents']<=legal,'超节奏预算')]
    return [reason for allowed,reason in checks if not allowed]


def collection_requirements(ad_slot, campaign_brief, context):
    return {'stage_budget_gap_cents':max(0,context['charge_cents']-context['paced_limit_cents']),
            'adjacent_categories':ad_slot['neighbors'],'frequency_today':ad_slot['frequency'],
            'launch_wait_hours':ad_slot['hours'],'completion_samples':ad_slot['samples']}
