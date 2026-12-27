import asyncio
import logging
import time
import uuid
from collections import defaultdict
from . import db, cricket, auth, ai, config
from fastapi import HTTPException

log=logging.getLogger(__name__)
lock=asyncio.Lock()

class Hub:
    """Each consumer has its own bounded queue; a slow client cannot block producers."""
    def __init__(self):
        self.rooms=defaultdict(set)
    def subscribe(self,match_id):
        queue=asyncio.Queue(maxsize=512)
        self.rooms[match_id].add(queue)
        return queue
    def remove(self,match_id,queue):
        self.rooms[match_id].discard(queue)
    def publish(self,match_id,event):
        for queue in tuple(self.rooms[match_id]):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                self.remove(match_id,queue)
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait(None) # close and replay from client cursor

hub=Hub()
background=set()
_commentary_batches=defaultdict(list)
_batch_timers={}

def spawn(coro):
    task=asyncio.create_task(coro)
    background.add(task)
    task.add_done_callback(background.discard)
    return task

def init():
    with db.connect() as c:
        c.execute("INSERT OR IGNORE INTO matches VALUES (?,?)",("demo",db.encode(cricket.initial_state())))

def validate_match(match_id):
    if match_id!="demo":
        raise HTTPException(404,"Match not found")

def state(c,match_id="demo"):
    validate_match(match_id)
    row=c.execute("SELECT state FROM matches WHERE id=?",(match_id,)).fetchone()
    return db.decode(row["state"])

def match_snapshot(match_id="demo"):
    with db.connect() as c:
        return cricket.snapshot(state(c,match_id))

def replay(match_id,since):
    validate_match(match_id)
    with db.connect() as c:
        return [db.decode(r["payload"]) for r in c.execute("SELECT payload FROM balls WHERE match_id=? AND seq>? ORDER BY seq",(match_id,since))]

def replay_page(match_id,since,through,limit=256):
    """Read immutable delivery history in bounded chunks without holding the event lock."""
    with db.connect() as c:
        return [(r["seq"],r["payload"]) for r in c.execute(
            "SELECT seq,payload FROM balls WHERE match_id=? AND seq>? AND seq<=? ORDER BY seq LIMIT ?",
            (match_id,since,through,limit))]

def recent(match_id,limit=50):
    validate_match(match_id)
    with db.connect() as c:
        return [db.decode(r["payload"]) for r in c.execute("SELECT payload FROM balls WHERE match_id=? ORDER BY seq DESC LIMIT ?",(match_id,limit))]

def leaderboard(match_id):
    validate_match(match_id)
    with db.connect() as c:
        rows=c.execute("""SELECT u.id as userId,u.name,SUM(COALESCE(p.points,0)) AS points,
            COUNT(CASE WHEN p.points IS NOT NULL THEN 1 END) AS scored,
            COUNT(CASE WHEN p.points=10 THEN 1 END) AS correct
            FROM predictions p JOIN users u ON u.id=p.user_id WHERE p.match_id=?
            GROUP BY u.id,u.name ORDER BY points DESC,correct DESC,u.name ASC,u.id ASC LIMIT 100""",(match_id,)).fetchall()
    return [{"rank":i+1,**dict(r)} for i,r in enumerate(rows)]

def predictions(match_id,user_id):
    validate_match(match_id)
    with db.connect() as c:
        rows=c.execute("""SELECT id,cycle,innings,over_no AS "over",bucket,points,actual_runs AS actualRuns,
                        created_at AS createdAt FROM predictions WHERE match_id=? AND user_id=? ORDER BY cycle DESC,innings DESC,over_no DESC LIMIT 50""",(match_id,user_id)).fetchall()
    return [dict(r) for r in rows]

async def predict(match_id,user,innings,over,bucket):
    validate_match(match_id)
    async with lock:
        with db.connect() as c:
            target=cricket.prediction_target(state(c,match_id))
            if (innings,over)!=(target["innings"],target["over"]):
                raise HTTPException(409,"Prediction is locked or not for the next over")
            pid=str(uuid.uuid4())
            try:
                c.execute("INSERT INTO predictions VALUES (?,?,?,?,?,?,?,?,?,?)",
                          (pid,match_id,user["id"],target["cycle"],innings,over,bucket,None,None,auth.now()))
            except __import__("sqlite3").IntegrityError:
                raise HTTPException(409,"You already predicted this over")
        hub.publish(match_id,{"type":"leaderboard","leaderboard":leaderboard(match_id)})
        return {"id":pid,**target,"bucket":bucket,"points":None}

async def enrich_batch(match_id,events):
    if not events:
        return
    try:
        results=await ai.commentary_batch(events)
        published=[]
        async with lock:
            with db.connect() as c:
                for event,(commentary,source) in zip(events,results):
                    row=c.execute("SELECT payload FROM balls WHERE match_id=? AND seq=?",(match_id,event["seq"])).fetchone()
                    if not row:
                        continue
                    payload=db.decode(row["payload"])
                    payload.update(commentary=commentary,commentarySource=source)
                    c.execute("UPDATE balls SET payload=? WHERE match_id=? AND seq=?",(db.encode(payload),match_id,event["seq"]))
                    published.append({"type":"commentary","seq":event["seq"],"commentary":commentary,"source":source})
            for msg in published:
                hub.publish(match_id,msg)
    except Exception:
        log.exception("Commentary batch worker failed")

async def enrich(match_id,event):
    await enrich_batch(match_id,[event])

async def _flush_commentary_later(match_id):
    try:
        await asyncio.sleep(config.AI_BATCH_WINDOW)
    except asyncio.CancelledError:
        _batch_timers.pop(match_id,None)
        _commentary_batches.pop(match_id,None)
        return
    _batch_timers.pop(match_id,None)
    batch=_commentary_batches.pop(match_id,[])
    if batch:
        await enrich_batch(match_id,batch)

def enqueue_commentary(match_id,event):
    queue=_commentary_batches[match_id]
    queue.append(event)
    if len(queue)>=config.AI_BATCH_SIZE:
        batch=queue[:]
        queue.clear()
        timer=_batch_timers.pop(match_id,None)
        if timer and not timer.done():
            timer.cancel()
        spawn(enrich_batch(match_id,batch))
    elif match_id not in _batch_timers or _batch_timers[match_id].done():
        _batch_timers[match_id]=spawn(_flush_commentary_later(match_id))

async def summarize(match_id,event,score):
    highlights,source=await ai.innings_summary(score)
    payload={"type":"innings_summary","cycle":event["cycle"],"innings":event["innings"],"highlights":highlights,"source":source}
    async with lock:
        with db.connect() as c:
            c.execute("INSERT OR REPLACE INTO summaries VALUES (?,?,?,?)",(match_id,event["cycle"],event["innings"],db.encode(payload)))
        hub.publish(match_id,payload)

async def simulate(match_id, result=None):
    validate_match(match_id)
    async with lock:
        with db.connect() as c:
            s,event,completed_over,completed_innings=cricket.apply_ball(state(c,match_id),result or cricket.outcome())
            event["createdAt"]=auth.now()
            event["commentary"]=ai.variants(event)[0]
            event["commentarySource"]="pending" if config.AI_API_KEY else "offline"
            c.execute("INSERT INTO balls VALUES (?,?,?,?,?,?)",
                      (match_id,event["seq"],event["cycle"],event["innings"],event["over"],db.encode(event)))
            c.execute("UPDATE matches SET state=? WHERE id=?",(db.encode(s),match_id))
            if completed_over:
                cycle,inn,over,runs=completed_over
                rows=c.execute("SELECT id,bucket FROM predictions WHERE match_id=? AND cycle=? AND innings=? AND over_no=? AND actual_runs IS NULL",(match_id,cycle,inn,over)).fetchall()
                for row in rows:
                    c.execute("UPDATE predictions SET points=?,actual_runs=? WHERE id=?",(cricket.points(row["bucket"],runs),runs,row["id"]))
            if completed_innings:
                # An innings may finish before six legal deliveries; unfinished predictions are void.
                c.execute("UPDATE predictions SET actual_runs=-1 WHERE match_id=? AND cycle=? AND innings=? AND actual_runs IS NULL",(match_id,event["cycle"],event["innings"]))
        # Committed delivery is delivered immediately. AI and summaries never gate the live feed.
        hub.publish(match_id,event)
        if completed_over or completed_innings:
            hub.publish(match_id,{"type":"leaderboard","leaderboard":leaderboard(match_id)})
    if config.AI_API_KEY:
        enqueue_commentary(match_id,event)
    if completed_innings:
        spawn(summarize(match_id,event,completed_innings))
    return event

async def loop():
    while True:
        await asyncio.sleep(config.BALL_INTERVAL)
        try:
            await simulate("demo")
        except Exception:
            log.exception("Simulator failure; will retry")

def chat_history(match_id):
    validate_match(match_id)
    with db.connect() as c:
        rows=c.execute("""SELECT c.id,c.text,c.created_at AS createdAt,u.id AS userId,u.name,u.role
            FROM chat c JOIN users u ON u.id=c.user_id WHERE c.match_id=? ORDER BY c.created_at DESC LIMIT 100""",(match_id,)).fetchall()
    return [dict(r) for r in reversed(rows)]

async def post_chat(match_id,user,text):
    validate_match(match_id)
    text=text.strip()
    if not text:
        raise HTTPException(422,"Message cannot be empty")
    async with lock:
        now=time.time()
        with db.connect() as c:
            c.execute("DELETE FROM chat_attempts WHERE ts<?",(now-10,))
            count=c.execute("SELECT COUNT(*) FROM chat_attempts WHERE user_id=?",(user["id"],)).fetchone()[0]
            if count>=5:
                raise HTTPException(429,"Slow down: maximum 5 messages per 10 seconds",headers={"Retry-After":"10"})
            c.execute("INSERT INTO chat_attempts VALUES (?,?)",(user["id"],now))
    verdict=await ai.moderate(text)
    if verdict is None:
        raise HTTPException(503,"Moderation temporarily unavailable. Please retry.")
    if not verdict:
        raise HTTPException(422,"Message blocked by community moderation")
    message={"id":str(uuid.uuid4()),"text":text,"createdAt":auth.now(),"userId":user["id"],"name":user["name"],"role":user["role"]}
    async with lock:
        with db.connect() as c:
            c.execute("INSERT INTO chat VALUES (?,?,?,?,?)",(message["id"],match_id,user["id"],text,message["createdAt"]))
        hub.publish(match_id,{"type":"chat","message":message})
    return message

def summaries(match_id):
    validate_match(match_id)
    with db.connect() as c:
        return [db.decode(r["payload"]) for r in c.execute("SELECT payload FROM summaries WHERE match_id=? ORDER BY cycle DESC,innings DESC LIMIT 10",(match_id,))]
