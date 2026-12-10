"""Illustrative categorical Bayesian model; values are not calibrated probabilities."""
import math, json
from pathlib import Path

CONFIG = json.loads((Path(__file__).parent / 'config' / 'likelihoods.json').read_text())
RULES = json.loads((Path(__file__).parent / 'config' / 'investigation_rules.json').read_text())
HYPOTHESES = tuple(CONFIG['hypotheses'])
MODEL = CONFIG['likelihoods']
COSTS = RULES['costs_minutes']

def validate_model(model=MODEL):
    priors=list(CONFIG['priors'].values())
    if len(priors)!=3 or any(not math.isfinite(x) or x<0 or x>1 for x in priors) or not math.isclose(sum(priors),1,abs_tol=1e-9): raise ValueError('Invalid priors')
    if set(CONFIG['priors']) != set(HYPOTHESES): raise ValueError('Prior hypotheses do not match')
    for source, outcomes in model.items():
        if not outcomes: raise ValueError(f'{source} has no outcomes')
        for vector in outcomes.values():
            if len(vector)!=3 or any(not math.isfinite(x) or x<0 or x>1 for x in vector): raise ValueError('Invalid likelihood')
        for i in range(3):
            if not math.isclose(sum(v[i] for v in outcomes.values()),1,abs_tol=1e-9): raise ValueError(f'Likelihoods for {source} do not sum to one')

def normalize_probabilities(values):
    total=sum(values)
    if total<=0 or any(not math.isfinite(x) or x<0 for x in values): raise ValueError('Invalid probability distribution')
    return [x/total for x in values]

def update_posterior(prior, likelihood):
    return normalize_probabilities([p*l for p,l in zip(prior,likelihood)])

def evaluate_hypotheses(observations, model=MODEL):
    p=normalize_probabilities([CONFIG['priors'][h] for h in HYPOTHESES])
    for source in sorted(model):
        outcome=observations.get(source)
        if outcome in model[source]: p=update_posterior(p,model[source][outcome])
    return p

def calculation_steps(observations):
    p=normalize_probabilities([CONFIG['priors'][h] for h in HYPOTHESES])
    steps=[]
    for source in sorted(MODEL):
        outcome=observations.get(source)
        if outcome not in MODEL[source]: continue
        likelihood=MODEL[source][outcome]
        weighted=[a*b for a,b in zip(p,likelihood)]
        normalizer=sum(weighted)
        posterior=normalize_probabilities(weighted)
        steps.append({'source':source,'outcome':outcome,'prior':dict(zip(HYPOTHESES,p)),'likelihoods':dict(zip(HYPOTHESES,likelihood)),'weighted':dict(zip(HYPOTHESES,weighted)),'normalizer':normalizer,'posterior':dict(zip(HYPOTHESES,posterior))})
        p=posterior
    return steps

def entropy(p):
    return -sum(x*math.log2(x) for x in p if x>0)

def information_gain(p, outcomes):
    expected=0; possible=[]
    for outcome, likelihood in outcomes.items():
        chance=sum(a*b for a,b in zip(p,likelihood))
        posterior=update_posterior(p,likelihood) if chance else p
        e=entropy(posterior); expected += chance*e
        possible.append({'outcome':outcome,'probability':chance,'posterior':dict(zip(HYPOTHESES,posterior)),'entropy_bits':e})
    gain=entropy(p)-expected
    if gain < -1e-10: raise ValueError('Negative information gain')
    return max(0,gain),expected,possible

def rank_sources(p, sources, cost_aware=True, support_threshold=None):
    support_threshold=RULES['support_threshold'] if support_threshold is None else support_threshold
    results=[]
    for source, conf in sources.items():
        if source not in MODEL or not conf.get('available',True) or not conf.get('authorized',True) or conf.get('examined',False): continue
        cost=float(conf.get('cost',COSTS[source]))
        if not math.isfinite(cost) or cost<0: raise ValueError('Invalid cost')
        gain, expected, possible=information_gain(p,MODEL[source])
        leader=max(range(len(p)),key=p.__getitem__)
        tied=sum(math.isclose(x,max(p),abs_tol=1e-9) for x in p)>1
        risk=None if tied else sum(x['probability'] for x in possible if max(x['posterior'],key=x['posterior'].get)!=HYPOTHESES[leader] or x['posterior'][HYPOTHESES[leader]]<support_threshold)
        results.append({'potential_contradiction_risk':risk,'ranking_mode':'cost_aware' if cost_aware else 'information_gain','source_type':source,'information_gain_bits':gain,'expected_posterior_entropy_bits':expected,'estimated_cost_minutes':cost,'priority_score':gain/(1+cost/10) if cost_aware else gain,'possible_outcomes':possible})
    return sorted(results,key=lambda x:(-x['priority_score'],x['source_type']))

validate_model()
