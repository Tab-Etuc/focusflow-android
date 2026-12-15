import { useEffect, useRef, useState } from "react";
import type { Seek } from "./media";
import { Feedback } from "./ui";

interface Player {
  getCurrentTime(): number;
  getPlaybackRate(): number;
  getPlayerState(): number;
  seekTo(seconds:number, allowSeekAhead:boolean):void;
  destroy():void;
}
interface PlayerEvent {target:Player;data:number}
interface YouTubeApi {
  Player:new (element:HTMLElement,options:{
    videoId:string;host:string;playerVars:Record<string,string|number>;
    events:{onReady:(event:PlayerEvent)=>void;onStateChange:(event:PlayerEvent)=>void;onError:(event:PlayerEvent)=>void}
  })=>Player;
}
const ytWindow=window as Window & {YT?:YouTubeApi;onYouTubeIframeAPIReady?:()=>void};
let loading:Promise<YouTubeApi>|undefined;
function loadPlayer() {
  if(ytWindow.YT?.Player)return Promise.resolve(ytWindow.YT);
  if(loading)return loading;
  loading=new Promise<YouTubeApi>((resolve,reject)=>{
    const previous=ytWindow.onYouTubeIframeAPIReady;
    let script=document.querySelector<HTMLScriptElement>('script[src="https://www.youtube.com/iframe_api"]');
    const cleanup=()=>{clearTimeout(timer);script?.removeEventListener("error",fail)};
    const fail=()=>{cleanup();script?.remove();loading=undefined;reject(new Error("YouTube 播放 API 無法連線"))};
    const timer=window.setTimeout(fail,15000);
    ytWindow.onYouTubeIframeAPIReady=()=>{
      previous?.();
      if(ytWindow.YT?.Player){cleanup();resolve(ytWindow.YT)}else fail();
    };
    if(!script){script=document.createElement("script");script.src="https://www.youtube.com/iframe_api";script.async=true;document.head.append(script)}
    script.addEventListener("error",fail,{once:true});
  });
  return loading;
}
type Sample={start:number;last:number;wall:number};
export function YouTubeMedia({id,seek,onTime,onProgress,vertical,onUnavailable}:{
  id:string;seek?:Seek;onTime?:(seconds:number)=>void;
  onProgress?:(start:number,end:number)=>void;vertical:boolean;onUnavailable?:()=>void;
}){
  const container=useRef<HTMLDivElement>(null),player=useRef<Player|undefined>(undefined);
  const callbacks=useRef({onTime,onProgress,onUnavailable});
  callbacks.current={onTime,onProgress,onUnavailable};
  const pending=useRef(seek),played=useRef<Sample|undefined>(undefined);
  pending.current=seek;
  const [error,setError]=useState(""),[ready,setReady]=useState(false);
  function flush(){
    const sample=played.current;played.current=undefined;
    if(sample&&sample.last-sample.start>=0.3)callbacks.current.onProgress?.(Math.round(sample.start*1000),Math.round(sample.last*1000));
  }
  useEffect(()=>{
    let live=true,instance:Player|undefined;
    const wrapper=container.current;
    if(!wrapper)return;
    const mount=document.createElement("div");
    wrapper.replaceChildren(mount);
    setError("");setReady(false);
    let timer:number|undefined, readyTimer:number|undefined, failed=false;
    function unavailable(message:string){
      if(!live||failed)return;
      failed=true;
      clearTimeout(readyTimer);clearInterval(timer);
      flush();setError(message);setReady(false);callbacks.current.onUnavailable?.();
    }
    void loadPlayer().then(YT=>{
      if(!live)return;
      readyTimer=window.setTimeout(()=>unavailable("YouTube 播放器初始化逾時"),15000);
      instance=new YT.Player(mount,{
        videoId:id,host:"https://www.youtube-nocookie.com",
        playerVars:{playsinline:1,enablejsapi:1,origin:window.location.origin,rel:0},
        events:{
          onReady:event=>{
            if(!live||failed)return;
            clearTimeout(readyTimer);
            player.current=event.target;
            if(pending.current)event.target.seekTo(pending.current.seconds,true);
            setReady(true);
          },
          onError:()=>unavailable("YouTube 影片暫時無法播放。"),
          onStateChange:event=>{if(event.data!==1)flush();}
        }
      });
      if(failed)return;
      timer=window.setInterval(()=>{
        const target=player.current;
        if(!live||failed||!target)return;
        try {
          const t=target.getCurrentTime(),now=performance.now();
          if(!Number.isFinite(t)||t<0)return;
          callbacks.current.onTime?.(t);
          if(target.getPlayerState()!==1){flush();return}
          const rate=target.getPlaybackRate()||1,sample=played.current;
          if(!sample||t<sample.last||t-sample.last>Math.max(1.5,(now-sample.wall)/1000*rate+0.5)){
            flush();played.current={start:t,last:t,wall:now};return;
          }
          sample.last=t;sample.wall=now;
          if(t-sample.start>=5){flush();played.current={start:t,last:t,wall:now}}
        }catch{flush()}
      },500);
    }).catch(e=>unavailable(e instanceof Error?e.message:"YouTube 播放 API 尚未配置"));
    return ()=>{
      live=false;clearTimeout(readyTimer);clearInterval(timer);flush();player.current=undefined;
      try{instance?.destroy()}catch{}
      wrapper.replaceChildren();
    };
  },[id]);
  useEffect(()=>{if(player.current&&seek){flush();player.current.seekTo(seek.seconds,true)}},[seek]);
  return <><Feedback error={error} busy={!ready&&!error}/><div ref={container} className={"youtube-player "+(vertical?"vertical":"")}/>{error&&<a href={"https://youtu.be/"+id} target="_blank" rel="noreferrer">開啟 YouTube 觀看</a>}</>;
}
