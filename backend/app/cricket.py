"""Deterministic cricket rules; the simulator only supplies delivery outcomes."""
import random
from copy import deepcopy
from . import config

TEAMS = [
 {"id":"BLR","name":"Bangalore Bolts","short":"BLR","color":"#f97364","players":["A. Sharma","R. Mehta","D. Kapoor","V. Patel","S. Rao","N. Shah","K. Singh","M. Kumar","T. Jain","P. Yadav","J. Verma"]},
 {"id":"MUM","name":"Mumbai Waves","short":"MUM","color":"#68a9ff","players":["I. Khan","S. Desai","A. Iyer","R. Naik","K. Joshi","P. Nair","M. Menon","D. Shah","U. Rane","N. Das","H. Saini"]}
]
BUCKETS=["0-5","6-10","11+"]

def bucket(runs):
    return BUCKETS[0 if runs<=5 else 1 if runs<=10 else 2]

def points(predicted, actual):
    distance=abs(BUCKETS.index(predicted)-BUCKETS.index(bucket(actual)))
    return (10,3,0)[distance]

def empty_innings(n):
    batting=TEAMS[n-1]
    return {"innings":n,"runs":0,"wickets":0,"legalBalls":0,"deliveryCount":0,
            "overRuns":0,"overStarted":False,"striker":0,"nonStriker":1,"nextBatter":2,
            "stats":{p:{"runs":0,"balls":0,"fours":0,"sixes":0,"out":False} for p in batting["players"]},
            "recent":[]}

def initial_state():
    return {"cycle":1,"seq":0,"innings":1,"current":empty_innings(1),"previous":[],"lastResult":None,"maxOvers":config.OVERS}

def overs(legal_balls):
    return f"{legal_balls//6}.{legal_balls%6}"

def public_score(inn):
    n=inn["innings"]
    score={k:inn[k] for k in ("innings","runs","wickets","legalBalls","deliveryCount","overRuns","overStarted")}
    return {**score,"team":TEAMS[n-1]["id"],"teamName":TEAMS[n-1]["name"],
            "overs":overs(inn["legalBalls"]),"runRate":round(inn["runs"]*6/inn["legalBalls"],2) if inn["legalBalls"] else 0,
            "batters":[{"name":p,**stats,"strike":i==inn["striker"],"active":i in (inn["striker"],inn["nonStriker"]) and not stats["out"]}
                       for i,(p,stats) in enumerate(inn["stats"].items())],
            "recent":inn["recent"]}

def snapshot(s):
    score=public_score(s["current"])
    return {"id":"demo","name":"Bangalore Bolts vs Mumbai Waves","status":"live","simulated":True,"venue":"Krikbuzz Arena · Virtual","format":f"{s['maxOvers']}-over exhibition",
            "teams":[{k:v for k,v in t.items() if k!="players"} for t in TEAMS],"cycle":s["cycle"],"seq":s["seq"],"innings":s["innings"],"maxOvers":s["maxOvers"],
            "scoreboard":score,"previousInnings":s["previous"],"lastResult":s["lastResult"],
            "target":s["previous"][0]["runs"]+1 if s["innings"]==2 else None,
            "predictionTarget":prediction_target(s)}

def prediction_target(s):
    inn=s["current"]
    over=inn["legalBalls"]//6+1
    if inn["overStarted"]:
        over+=1
    n=s["innings"]
    cycle=s["cycle"]
    if over>s["maxOvers"]:
        n=2 if n==1 else 1
        cycle+=1 if n==1 else 0
        over=1
    return {"cycle":cycle,"innings":n,"over":over}

def outcome():
    return random.choices(["0","1","2","3","4","6","W","WD","NB"],weights=[22,29,13,2,15,8,6,4,1],k=1)[0]

def apply_ball(state, result):
    """Return next state, immutable event, completed over and innings (if any)."""
    s=deepcopy(state)
    inn=s["current"]
    innings=s["innings"]
    cycle=s["cycle"]
    over=inn["legalBalls"]//6+1
    ball=inn["legalBalls"]%6+1
    batter=TEAMS[innings-1]["players"][inn["striker"]]
    bowler=TEAMS[2-innings]["players"][6+(over-1)%5]
    legal=result not in ("WD","NB")
    wicket=result=="W"
    runs=1 if not legal else 0 if wicket else int(result)
    extra=1 if not legal else 0
    bat_runs=runs-extra
    inn["overStarted"]=True
    inn["deliveryCount"]+=1
    inn["runs"]+=runs
    inn["overRuns"]+=runs
    stat=inn["stats"][batter]
    if legal:
        inn["legalBalls"]+=1
        stat["balls"]+=1
    stat["runs"]+=bat_runs
    stat["fours"]+=int(bat_runs==4)
    stat["sixes"]+=int(bat_runs==6)
    if wicket:
        stat["out"]=True
        inn["wickets"]+=1
        if inn["nextBatter"]<=10:
            inn["striker"]=inn["nextBatter"]
            inn["nextBatter"]+=1
    elif legal and bat_runs%2:
        inn["striker"],inn["nonStriker"]=inn["nonStriker"],inn["striker"]
    inn["recent"]=(inn["recent"]+[result])[-12:]
    s["seq"]+=1
    ended=inn["wickets"]>=10 or inn["legalBalls"]>=s["maxOvers"]*6 or (innings==2 and inn["runs"]>s["previous"][0]["runs"])
    over_done=legal and inn["legalBalls"]%6==0
    completed_over=(cycle,innings,over,inn["overRuns"]) if over_done else None
    event={"type":"ball","matchId":"demo","seq":s["seq"],"cycle":cycle,"innings":innings,"over":over,"ball":ball,
           "legal":legal,"runs":runs,"batRuns":bat_runs,"extras":extra,"extraType":result if not legal else None,
           "wicket":wicket,"result":result,"batter":batter,"bowler":bowler,"scoreboard":public_score(inn),
           "overCompleted":over_done,"inningsCompleted":ended}
    completed_innings=None
    if ended:
        completed_innings=public_score(inn)
        s["previous"].append(completed_innings)
        if innings==1:
            s["innings"]=2
            s["current"]=empty_innings(2)
        else:
            first,second=s["previous"]
            if first["runs"]==second["runs"]:
                text="Match tied"
            elif second["runs"]>first["runs"]:
                text=f"{TEAMS[1]['name']} won by {10-second['wickets']} wickets"
            else:
                text=f"{TEAMS[0]['name']} won by {first['runs']-second['runs']} runs"
            s["lastResult"]={"cycle":cycle,"text":text,"innings":s["previous"]}
            s["cycle"]+=1
            s["innings"]=1
            s["previous"]=[]
            s["current"]=empty_innings(1)
    elif over_done:
        inn["overRuns"]=0
        inn["overStarted"]=False
        inn["striker"],inn["nonStriker"]=inn["nonStriker"],inn["striker"]
    event["match"]=snapshot(s)
    return s,event,completed_over,completed_innings
