"""Measure real fan-out. Run against your own deployment, not someone else's site."""
import argparse, asyncio, json, statistics, time
from urllib.parse import urlparse
from datetime import datetime
import httpx, websockets

async def run(url,clients,samples):
    async with httpx.AsyncClient(timeout=20,trust_env=False) as http:
        match=(await http.get(url+"/api/matches/demo")).json()
        cursor=match["seq"]
    p=urlparse(url);ws=("wss" if p.scheme=="https" else "ws")+"://"+p.netloc+f"/ws?matchId=demo&since={cursor}"
    sockets=await asyncio.gather(*(websockets.connect(ws,open_timeout=20,max_size=2**22,proxy=None) for _ in range(clients)))
    async def collect(socket):
        last=cursor
        values={}
        while len(values)<samples:
            event=json.loads(await asyncio.wait_for(socket.recv(),timeout=15))
            if event.get("type")!="ball":continue
            seq=event["seq"]
            if seq!=last+1:raise AssertionError(f"Missing or duplicate ball: expected {last+1}, got {seq}")
            lag=(time.time()-datetime.fromisoformat(event["createdAt"]).timestamp())*1000
            values[seq]=lag;last=seq
        return values
    try:
        results=await asyncio.gather(*(collect(s) for s in sockets))
    finally:
        await asyncio.gather(*(s.close() for s in sockets))
    expected=set(results[0]);assert all(set(r)==expected for r in results)
    all_lags=[lag for r in results for lag in r.values()]
    report={"clients":clients,"balls_per_client":samples,"total_deliveries":len(all_lags),"mean_ms":round(statistics.mean(all_lags),2),"max_ms":round(max(all_lags),2),"all_sequences_identical":True,"under_one_second":max(all_lags)<1000}
    print(json.dumps(report,indent=2))
    # reconnect after skipping at least one ball
    last=max(expected);await asyncio.sleep(4)
    async with websockets.connect(ws.split("&since=")[0]+f"&since={last}",proxy=None) as reconnect:
        event=json.loads(await asyncio.wait_for(reconnect.recv(),timeout=15))
        assert event["type"]=="ball" and event["seq"]==last+1,"Reconnect replay failed"
    print("Reconnect replay: PASS")
    if not report["under_one_second"]:raise SystemExit(1)
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--url",default="http://localhost:8000")
    parser.add_argument("--clients",type=int,default=50)
    parser.add_argument("--samples",type=int,default=4)
    args=parser.parse_args()
    asyncio.run(run(args.url.rstrip("/"),args.clients,args.samples))
