import asyncio
from contextlib import asynccontextmanager
from typing import Literal, Optional
import anyio
from fastapi import FastAPI, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from . import config, auth, db, service, ai

@asynccontextmanager
async def lifespan(app):
    auth.SECRET=db.init_db()
    service.init()
    auth.seed_admin()
    task=asyncio.create_task(service.loop()) if config.AUTO_SIMULATE else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        pending=list(service.background)
        for item in pending:
            item.cancel()
        await asyncio.gather(*pending,return_exceptions=True)

app=FastAPI(title="Krikbuzz Live API",version="1.0.0",lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=config.CORS_ORIGINS,allow_credentials=False,allow_methods=["*"],allow_headers=["*"])

class Signup(BaseModel):
    email: str=Field(min_length=3,max_length=254)
    password: str=Field(min_length=8,max_length=128)
    name: str=Field(min_length=1,max_length=60)

class Login(BaseModel):
    email: str=Field(min_length=3,max_length=254)
    password: str=Field(min_length=1,max_length=128)

class Prediction(BaseModel):
    innings: int=Field(ge=1,le=2)
    over: int=Field(ge=1,le=20)
    bucket: Literal["0-5","6-10","11+"]

class Chat(BaseModel):
    text: str=Field(min_length=1,max_length=300)

class Ask(BaseModel):
    question: str=Field(min_length=1,max_length=400)

class Simulation(BaseModel):
    result: Literal["0","1","2","3","4","6","W","WD","NB"]|None=None

@app.get("/api/health")
def health():
    return {"status":"ok"}

@app.post("/api/auth/signup",status_code=201)
def signup(body:Signup):
    return auth.signup(body.email,body.password,body.name)

@app.post("/api/auth/login")
def login(body:Login):
    return auth.login(body.email,body.password)

@app.get("/api/auth/me")
async def me(user=Depends(auth.current_user)):
    return user

@app.get("/api/matches")
async def matches():
    return {"matches":[service.match_snapshot()]}

@app.get("/api/matches/{match_id}")
async def match(match_id:str):
    return service.match_snapshot(match_id)

@app.get("/api/matches/{match_id}/balls")
def balls(match_id:str,since:int=Query(0,ge=0),limit:Optional[int]=Query(None,ge=1,le=500)):
    records=service.recent(match_id,limit) if limit is not None else service.replay(match_id,since)
    return {"balls":[b for b in records if b["seq"]>since]}

@app.get("/api/matches/{match_id}/leaderboard")
async def leaderboard(match_id:str):
    return {"leaderboard":service.leaderboard(match_id)}

@app.get("/api/matches/{match_id}/predictions")
async def predictions(match_id:str,user=Depends(auth.current_user)):
    return {"predictions":service.predictions(match_id,user["id"])}

@app.post("/api/matches/{match_id}/predictions",status_code=201)
async def prediction(match_id:str,body:Prediction,user=Depends(auth.current_user)):
    return await service.predict(match_id,user,body.innings,body.over,body.bucket)

@app.get("/api/matches/{match_id}/chat")
async def chat_history(match_id:str):
    return {"messages":service.chat_history(match_id)}

@app.post("/api/matches/{match_id}/chat",status_code=201)
async def chat(match_id:str,body:Chat,user=Depends(auth.current_user)):
    return await service.post_chat(match_id,user,body.text)

@app.post("/api/matches/{match_id}/ask")
async def ask(match_id:str,body:Ask):
    if not body.question.strip():
        raise HTTPException(422,"Question cannot be empty")
    match=service.match_snapshot(match_id)
    recent=service.recent(match_id,1)
    answer,source=await ai.answer(body.question,match,recent[0] if recent else None)
    return {"answer":answer,"source":source,"asOfSeq":match["seq"]}

@app.get("/api/matches/{match_id}/summaries")
async def summaries(match_id:str):
    return {"summaries":service.summaries(match_id)}

@app.get("/api/config")
async def public_config():
    return {"aiMode":ai.mode(),"autoSimulate":config.AUTO_SIMULATE,"ballInterval":config.BALL_INTERVAL}

@app.post("/api/matches/{match_id}/simulate")
async def simulate(match_id:str,body:Simulation|None=None,user=Depends(auth.admin_user)):
    return await service.simulate(match_id,body.result if body else None)

@app.websocket("/ws")
async def websocket(ws:WebSocket,matchId:str="demo",since:int=0):
    if matchId!="demo" or since<0:
        await ws.close(code=1008)
        return
    await ws.accept()
    # Register and capture history atomically relative to writes. Queue holds only newer events.
    async with service.lock:
        barrier=service.match_snapshot(matchId)["seq"]
        queue=service.hub.subscribe(matchId)
    async def sender():
        cursor=since
        while cursor < barrier:
            history=await asyncio.to_thread(service.replay_page,matchId,cursor,barrier)
            if not history:
                break
            for seq,payload in history:
                await ws.send_text(payload)
                cursor=seq
        while True:
            event=await queue.get()
            if event is None:
                await ws.close(code=1013)
                return
            await ws.send_json(event)
    try:
        async with anyio.create_task_group() as tg:
            async def run_sender():
                try:
                    await sender()
                finally:
                    tg.cancel_scope.cancel()
            async def run_receiver():
                try:
                    while True:
                        await ws.receive_text()
                except WebSocketDisconnect:
                    pass
                finally:
                    tg.cancel_scope.cancel()
            tg.start_soon(run_sender)
            tg.start_soon(run_receiver)
    finally:
        service.hub.remove(matchId,queue)

@app.get("/api/{unknown:path}",include_in_schema=False)
async def invalid_api(unknown:str):
    raise HTTPException(404,"API endpoint not found")

if config.FRONTEND_DIST.exists():
    assets=config.FRONTEND_DIST/"assets"
    if assets.exists():
        app.mount("/assets",StaticFiles(directory=assets),name="assets")
    @app.get("/{path:path}",include_in_schema=False)
    async def frontend(path:str):
        root=config.FRONTEND_DIST.resolve()
        file=(root/path).resolve()
        if file.is_relative_to(root) and file.is_file():
            return FileResponse(file)
        return FileResponse(root/"index.html")
