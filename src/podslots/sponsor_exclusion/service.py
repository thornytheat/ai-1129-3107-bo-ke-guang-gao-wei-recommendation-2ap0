from collections import Counter
from .contracts import PlacementDecision, Eligibility
from .rules import screen,collection_requirements


def assemble(catalog, candidates):
    by_ref={ad_slot.key:ad_slot for ad_slot in catalog.rows}
    counts=Counter(match.key for match in candidates.results)
    duplicates=sorted(ref for ref,n in counts.items() if n>1)
    missing=sorted(counts.keys()-by_ref.keys())
    if duplicates:
        raise ValueError('重复候选 '+', '.join(duplicates))
    if missing:
        raise ValueError('候选未出现在快照 '+', '.join(missing))
    return [(by_ref[match.key],match) for match in candidates.results]


def inspect(source,match,domain_request):
    checked={**match.evidence}
    raw=source.business_row()
    signals=screen(raw,domain_request,checked)
    if signals:
        checked['review_requirements']=collection_requirements(raw,domain_request,checked)
    return PlacementDecision(source.key,source.title,source.revision,source.group,tuple(dict.fromkeys(signals)),match.relevance,raw,checked)


def assess(request,view,recall):
    collection=[inspect(record,match,request.campaign_brief) for record,match in assemble(view,recall)]
    return Eligibility(tuple(value for value in collection if value.allowed),tuple(value for value in collection if not value.allowed))


def rejection_summary(collection):
    blocked=collection.rejected
    primary=Counter(reason[0] for reason in (value.reasons for value in blocked))
    by_reason=Counter()
    for value in blocked:
        by_reason.update(value.reasons)
    return dict(candidate_count=collection.considered,passed_count=len(collection.admitted),rejected_count=len(blocked),
                first_cause=dict(primary),all_causes=dict(by_reason))


def compatible_ids(collection):
    return tuple(map(lambda verdict:verdict.key,collection.admitted))

REVIEW_DIMENSIONS = {'广告冲突': ['同集竞品冲突', '频次触顶'], '投放可用性': ['目标听众未覆盖', '首播错过投放窗', '超节奏预算']}


def review_matrix(batch):
    groups={}
    dimensions={reason:dimension for dimension,reasons in REVIEW_DIMENSIONS.items() for reason in reasons}
    for outcome in batch.rejected:
        if not outcome.reasons:
            continue
        for reason in outcome.reasons:
            category=dimensions.get(reason,'需人工复核')
            record=groups.setdefault(category,{'records':set(),'reasons':set(),'critical':[]})
            record['records'].add(outcome.key)
            record['reasons'].add(reason)
            if reason==outcome.reasons[0]:
                record['critical'].append(outcome.key)
    return [{'domain':name,'candidate_ids':sorted(evidence['records']),'reasons':sorted(evidence['reasons']),
             'primary_count':len(evidence['critical']),
             'related_count':len(evidence['records']),
             'needs_joint_review':len(evidence['reasons'])>1,
             'all_records_blocked':len(evidence['critical'])==len(evidence['records']),
             'first_blocked_ids':sorted(evidence['critical'])} for name,evidence in sorted(groups.items())]
