def utility(ad_slot,request,context):
    quality=context['audience_coverage']*context['conservative_completion']
    rate=quality*ad_slot['listeners']/max(1,context['charge_cents'])
    space=1-ad_slot['frequency']/max(1,request['max_repeats'])
    return .67*quality+.23*min(1,rate)+.10*space,{'cost_adjusted_reach':rate,'frequency_room':space}


def postprocess(ranked, request):
    chosen=[]
    used_shows=set()
    allowance=ranked[0].evidence['paced_limit_cents'] if ranked else 0
    available=allowance
    for promo in ranked:
        amount=promo.evidence['charge_cents']
        if amount>available or promo.group in used_shows:
            continue
        available-=amount
        used_shows.add(promo.group)
        chosen.append({'slot':promo.key,'show':promo.group,'charge_cents':amount})
    return {'allocation':chosen,'next_pacing_amount_cents':available,'initial_allocation_limit_cents':allowance,
            'spent_this_allocation_cents':allowance-available}
