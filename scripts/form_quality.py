"""Shared conservative freshness gate; no forecast weight changes."""
from datetime import date

MAX_AGE_DAYS=21
MIN_GAMES=5

def form_status(team,cutoff):
    result={"state":"missing","age_days":None,"sample_size":None}
    try:
        n=team["last5"]["n"]
        if type(n) is not int or n<0:return {**result,"state":"invalid"}
        result["sample_size"]=n
        last=team.get("last_match_date")
        if not n and last is None:return result
        age=(date.fromisoformat(cutoff)-date.fromisoformat(last)).days
        result["age_days"]=age
        if age<=0 or n==0:result["state"]="invalid"
        elif age>MAX_AGE_DAYS:result["state"]="stale"
        elif n<MIN_GAMES:result["state"]="insufficient"
        else:result["state"]="current"
    except (ValueError,TypeError,KeyError,AttributeError):result["state"]="invalid"
    return result

def fresh_form(team,cutoff):
    return form_status(team,cutoff)["state"]=="current"
