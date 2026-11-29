from ..brief_parser.service import tokenize
from collections import Counter
from math import log1p,sqrt
from math import sqrt


def shingles(raw):
    boundary=' '.join(value.term for value in tokenize(raw) if value.end-value.start==1 or len(value.term)>2)
    compact=boundary.replace(' ','')
    return Counter(compact[j:j+3] for j in range(len(compact)-2))


def lexical(request, records):
    query_tokens=request.distinct_terms
    query_shingles=shingles(request.text)
    if not query_tokens:
        return {}
    results={}
    for record in records:
        listening_slot=shingles(record.index_text)
        terms={token.term for token in tokenize(record.title+' '+record.index_text)}
        common=query_tokens&terms
        overlap=sum((query_shingles&listening_slot).values())
        size=sqrt(sum(query_shingles.values())*sum(listening_slot.values()))
        similarity=overlap/size if size else 0
        result=.70*len(common)/len(query_tokens)+.30*similarity
        if result:
            results[record.key]=result
    return results


def wilson(completion,samples):
    if not samples:
        return 0.0
    z=1.96
    center=completion+z*z/(2*samples)
    margin=z*sqrt((completion*(1-completion)+z*z/(4*samples))/samples)
    return max(0,(center-margin)/(1+z*z/samples))


def signal(ad_slot,request,world):
    shared=set(ad_slot['topics']).intersection(request['audience'])
    ratio=len(shared)/max(1,len(set(request['audience'])))
    charge=(ad_slot['cpm']*ad_slot['listeners']+999)//1000
    return ratio*wilson(ad_slot['completion'],ad_slot['samples']),{'matched_audience':sorted(shared),'audience_coverage':ratio,
            'conservative_completion':wilson(ad_slot['completion'],ad_slot['samples']),'charge_cents':charge}
