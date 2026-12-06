"""V59: descriptive chronological Elo and opposition-adjusted form.
Fixed parameters; no backfilled pre-close forecasts or production changes."""
from collections import defaultdict
from datetime import date
import math

START=1500.
K=20.
HOME_ADV=60.
MIN_COVERAGE=.95
MIN_GAMES=8

def expected(h,a):
    return 1/(1+10**((a-h-HOME_ADV)/400))

def build_strength(group,day):
    due=group["due"];known=group["known"];conflicts=group["conflicts"];teams=group["teams"]
    keys=[k for k in due if k[0]<day.isoformat()]
    usable=[k for k in keys if k in known and k not in conflicts]
    coverage=len(usable)/len(keys) if keys else 0
    ratings={t:START for t in teams};logs=defaultdict(list);by=defaultdict(list)
    for k in usable:by[k[0]].append(k)
    for d,ks in sorted(by.items()):
        # All same-date fixtures use start-of-day ratings; unknown kickoffs cannot
        # leak later same-day results into an earlier match.
        delta=defaultdict(float)
        for k in sorted(ks):
            _,h,a=k
            if h not in ratings or a not in ratings or h==a:raise ValueError("invalid club")
            hg,ag=known[k]
            result=1. if hg>ag else .5 if hg==ag else 0.
            p=expected(ratings[h],ratings[a]);res=result-p
            delta[h]+=K*res;delta[a]-=K*res
            logs[h].append({"key":k,"opponent":a,"opponent_rating":ratings[a],"expected_score":p,"actual_score":result,"residual":res})
            logs[a].append({"key":k,"opponent":h,"opponent_rating":ratings[h],"expected_score":1-p,"actual_score":1-result,"residual":-res})
        for t,v in delta.items():ratings[t]+=v
    enough=coverage>=MIN_COVERAGE and all(len(logs[t])>=MIN_GAMES for t in teams)
    output={}
    for t in sorted(teams):
        scheduled=sorted([k for k in keys if t in k[1:]],reverse=True)[:5]
        ix={m["key"]:m for m in logs[t]}
        fresh=bool(scheduled and 0<(day-date.fromisoformat(scheduled[0][0])).days<=21)
        complete=len(scheduled)==5 and all(k in ix for k in scheduled) and fresh
        last=[ix[k] for k in scheduled] if enough and complete else []
        output[t]={"rating":round(ratings[t],2) if enough else None,"played":len(logs[t]),
                   "recent_adjusted_form":round(sum(m["residual"] for m in last)/5,4) if last else None,
                   "recent_expected_score":round(sum(m["expected_score"] for m in last)/5,4) if last else None,
                   "recent_actual_score":round(sum(m["actual_score"] for m in last)/5,4) if last else None,
                   "recent_opponent_rating":round(sum(m["opponent_rating"] for m in last)/5,2) if last else None,
                   "recent_matches":len(last)}
    return {"scheduled":len(keys),"usable":len(usable),"coverage":coverage,"rating_eligible":enough,"teams":output,
            "model_effect":0,"warning":"Season-local Elo, fixed parameters; ratings cannot be compared across leagues. Expected score is not a win probability."}
