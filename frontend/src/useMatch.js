import {useEffect,useRef,useState} from 'react';
import {api,wsUrl,mergeBalls,addChat,readCache,saveCache} from './api.js';
const CACHE='krikbuzz-offline-v1';
export function useMatch(onWicket){
  const cached=useRef(readCache(CACHE,{})).current;
  const [match,setMatch]=useState(cached.match||null);
  const [balls,setBalls]=useState(cached.balls||[]);
  const [messages,setMessages]=useState([]);
  const [leaders,setLeaders]=useState([]);
  const [summaries,setSummaries]=useState([]);
  const [config,setConfig]=useState({aiMode:'offline'});
  const [connection,setConnection]=useState('connecting');
  const [error,setError]=useState('');
  const [loading,setLoading]=useState(!cached.match);
  const cursor=useRef(cached.balls?.[0]?.seq||0);
  const onWicketRef=useRef(onWicket);onWicketRef.current=onWicket;
  useEffect(()=>{if(match)saveCache(CACHE,{match,balls})},[match,balls]);
  useEffect(()=>{
    let alive=true,socket,timer,attempt=0,started=false;
    const ctl=new AbortController();
    function connect(){
      if(!alive)return;
      if(typeof navigator!=='undefined'&&navigator.onLine===false){
        setConnection('offline');setError('Connection lost. Reconnecting automatically…');
        return;
      }
      setConnection('connecting');
      socket=new WebSocket(wsUrl(cursor.current));
      socket.onopen=()=>{
        if(!alive)return;
        attempt=0;setConnection('live');setError('');
        // Chat/leaderboard and summaries can also change during disconnection.
        Promise.allSettled([api('/api/matches/demo/chat'),api('/api/matches/demo/leaderboard'),api('/api/matches/demo/summaries')]).then(([c,l,s])=>{
          if(!alive)return;
          if(c.status==='fulfilled')setMessages(old=>c.value.messages.reduce(addChat,old));
          if(l.status==='fulfilled')setLeaders(l.value.leaderboard);
          if(s.status==='fulfilled')setSummaries(s.value.summaries);
        });
      };
      socket.onmessage=e=>{
        if(!alive)return;
        let m;try{m=JSON.parse(e.data)}catch{return}
        if(m.type==='ball'&&Number.isInteger(m.seq)){
          if(m.seq<=cursor.current)return;
          if(m.seq!==cursor.current+1){socket.close();return}
          cursor.current=m.seq;setBalls(old=>mergeBalls(old,[m]));setMatch(old=>!old||m.match.seq>=old.seq?m.match:old);
          if(m.wicket&&started)onWicketRef.current?.(m);
          started=true;
        }else if(m.type==='commentary')setBalls(old=>old.map(b=>b.seq===m.seq?{...b,commentary:m.commentary,commentarySource:m.source}:b));
        else if(m.type==='chat')setMessages(old=>addChat(old,m.message));
        else if(m.type==='leaderboard')setLeaders(m.leaderboard);
        else if(m.type==='innings_summary')setSummaries(old=>[m,...old.filter(s=>s.cycle!==m.cycle||s.innings!==m.innings)].slice(0,10));
      };
      socket.onerror=()=>socket.close();
      socket.onclose=()=>{
        if(!alive)return;
        setConnection('offline');setError('Connection lost. Reconnecting automatically…');
        timer=setTimeout(connect,Math.min(12000,600*2**attempt++));
      };
    }
    async function init(){
      try{
        const [m,b,c]=await Promise.all([api('/api/matches/demo',{signal:ctl.signal}),api('/api/matches/demo/balls?limit=50',{signal:ctl.signal}),api('/api/config',{signal:ctl.signal})]);
        if(!alive)return;
        const newest=b.balls[0];
        setMatch(newest&&newest.seq>m.seq?newest.match:m);setBalls(b.balls);setConfig(c);cursor.current=newest?.seq||0;
      }catch(e){if(alive)setError('Live service unavailable. Showing any saved scorecard.')}
      finally{if(alive){setLoading(false);connect()}}
    }
    init();
    const recover=()=>{if(alive&&(!socket||socket.readyState===WebSocket.CLOSED)){clearTimeout(timer);connect()}};
    const drop=()=>{if(alive&&socket&&socket.readyState<=WebSocket.OPEN)socket.close()};
    window.addEventListener('online',recover);
    window.addEventListener('offline',drop);
    return()=>{alive=false;ctl.abort();clearTimeout(timer);window.removeEventListener('online',recover);window.removeEventListener('offline',drop);socket?.close()};
  },[]);
  return {match,balls,messages,leaders,summaries,config,connection,error,loading,setMessages,setLeaders};
}
