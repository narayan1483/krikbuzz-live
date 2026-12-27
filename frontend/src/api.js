const apiBase=(import.meta.env?.VITE_API_BASE||'').replace(/\/$/,'');
export async function api(path,{token,body,method='GET',signal}={}){
  const response=await fetch(apiBase+path,{method,signal,headers:{...(body!==undefined?{'Content-Type':'application/json'}:{}),...(token?{Authorization:'Bearer '+token}:{})},...(body!==undefined?{body:JSON.stringify(body)}:{})});
  let data={};
  try{data=await response.json()}catch{}
  if(!response.ok){
    const detail=Array.isArray(data.detail)?data.detail.map(e=>e.msg).join('; '):data.detail;
    const error=new Error(detail||'Request failed. Please try again.');
    error.status=response.status;
    throw error;
  }
  return data;
}
export function wsUrl(cursor){
  const base=apiBase?new URL(apiBase,window.location.origin):new URL(window.location.origin);
  base.protocol=base.protocol==='https:'?'wss:':'ws:';
  base.pathname='/ws';base.search=new URLSearchParams({matchId:'demo',since:String(cursor)}).toString();
  return base.toString();
}
export function mergeBalls(old,newBalls,limit=100){
  const map=new Map(old.map(b=>[b.seq,b]));
  for(const b of newBalls)map.set(b.seq,{...map.get(b.seq),...b});
  return [...map.values()].sort((a,b)=>b.seq-a.seq).slice(0,limit);
}
export function addChat(old,message){
  if(old.some(m=>m.id===message.id))return old;
  return [...old,message].sort((a,b)=>a.createdAt.localeCompare(b.createdAt)).slice(-100);
}
export function readCache(key,fallback){
  try{return JSON.parse(localStorage.getItem(key))||fallback}catch{return fallback}
}
export function saveCache(key,value){
  try{localStorage.setItem(key,JSON.stringify(value))}catch{}
}
