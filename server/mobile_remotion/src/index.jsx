import React, {useLayoutEffect,useRef} from 'react';
import {generatedScenes} from './generated.jsx';
import {AbsoluteFill, Composition, registerRoot, useCurrentFrame, useVideoConfig, OffthreadVideo, Img, staticFile, spring, interpolate} from 'remotion';

const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const rgba=(hex,alpha)=>'rgba('+parseInt(hex.slice(1,3),16)+','+parseInt(hex.slice(3,5),16)+','+parseInt(hex.slice(5,7),16)+','+alpha+')';
const family=k=>k==='serif'?'Georgia, Times New Roman, serif':'Arial, Helvetica, sans-serif';
const ease=(t)=>t*t*(3-2*t);
const anchor=(items,f)=>items.find(e=>e.start_frame<=f&&f<e.end_frame);
const fit=(text,size,max=820)=>Math.min(size,max/Math.max(1,text.length*.56));
const defaultLook={captions:{enabled:true,size:24,color:'#fffFFF',background:'#000000',opacity:.76,position:.76,font_family:'sans',uppercase:false,outline:0},accent_color:'#ffffff',accent_background:'#681f39',accent_outline_color:'#000000',accent_font_family:'sans',accent_size:38,accent_opacity:.86,graphics:true};

function Source({style={},zoom=1}){
 return <OffthreadVideo src={staticFile('source.mp4')} muted style={{width:'100%',height:'100%',objectFit:'cover',transform:'scale('+zoom+')',...style}}/>;
}
// The subtitle lane is stable throughout the clip. Generated JSX cannot draw
// over it, even when the subtitle has a completely transparent background.
function captionLane(look,cues){
 const c=look.captions;
 if(!c?.enabled||!cues.length)return null;
 const center=c.position*1920,half=Math.ceil(c.size*2*1.15/2+8+2*c.outline+24);
 return {top:Math.max(0,center-half),bottom:Math.min(1920,center+half)};
}
// Fit the actual measured painted bounds, not a fictional full-canvas box.
function fitGraphicBounds(bounds,lanes,preferred,maxHeight=620){
 if(!bounds||bounds.w<=0||bounds.h<=0)return null;
 const safe={left:64,right:1016,top:84,bottom:1685};
 let bands=[[safe.top,safe.bottom]];
 for(const lane of lanes.filter(Boolean)){
  const a=lane.top-22,b=lane.bottom+22;
  bands=bands.flatMap(([t,z])=>b<=t||a>=z?[[t,z]]:[[t,Math.min(z,a)],[Math.max(t,b),z]].filter(([x,y])=>y-x>=72));
 }
 const options=bands.map(([t,b])=>{
  const s=Math.min(1,(safe.right-safe.left)/bounds.w,(b-t)/bounds.h,maxHeight/bounds.h);
  const w=bounds.w*s,h=bounds.h*s;
  const x=clamp(preferred.x-w/2,safe.left,safe.right-w);
  const y=clamp(preferred.y-h/2,t,b-h);
  const distance=Math.hypot(x+w/2-preferred.x,y+h/2-preferred.y);
  return {s,x,y,tx:x-bounds.x*s,ty:y-bounds.y*s,score:s-distance/3000};
 }).sort((a,b)=>b.score-a.score);
 return options[0]&&options[0].s>=.12?options[0]:null;
}
// Unlike text lanes, a face is a rectangle, not a full-width exclusion.
function fitSceneBounds(bounds,lanes,face,preferred,maxHeight,maxScale=1,manual=false){
 if(!bounds||bounds.w<=0||bounds.h<=0)return null;
 const safe={left:64,right:1016,top:84,bottom:1685};
 let regions=[safe];
 const obstacles=lanes.filter(Boolean).map(l=>({left:safe.left,right:safe.right,top:l.top-22,bottom:l.bottom+22}));
 if(face)obstacles.push({left:face[0]*1080-24,right:(face[0]+face[2])*1080+24,top:face[1]*1920-24,bottom:(face[1]+face[3])*1920+24});
 for(const o of obstacles){
  regions=regions.flatMap(r=>{
   if(o.right<=r.left||o.left>=r.right||o.bottom<=r.top||o.top>=r.bottom)return [r];
   return [
    {...r,bottom:Math.min(r.bottom,o.top)},
    {...r,top:Math.max(r.top,o.bottom)},
    {...r,right:Math.min(r.right,o.left)},
    {...r,left:Math.max(r.left,o.right)}
   ].filter(q=>q.right-q.left>=96&&q.bottom-q.top>=96);
  });
 }
 const options=regions.map(r=>{
  const s=Math.min(maxScale,(r.right-r.left)/bounds.w,(r.bottom-r.top)/bounds.h,maxHeight/bounds.h);
  const w=bounds.w*s,h=bounds.h*s;
  const x=clamp(preferred.x-w/2,r.left,r.right-w),y=clamp(preferred.y-h/2,r.top,r.bottom-h);
  const distance=Math.hypot(x+w/2-preferred.x,y+h/2-preferred.y);
  return {s,x,y,w,h,tx:x-bounds.x*s,ty:y-bounds.y*s,score:manual?s-distance/500:s-distance/4000};
 }).filter(q=>q.s>=.12&&q.w>=64&&q.h>=28).sort((a,b)=>b.score-a.score);
 return options[0]||null;
}
function paintedBounds(root,host){
 const rect=host.getBoundingClientRect(),scale=rect.width/1080;
 if(!scale)return null;
 let left=Infinity,top=Infinity,right=-Infinity,bottom=-Infinity;
 for(const n of root.querySelectorAll('*')){
  const s=getComputedStyle(n);
  if(s.display==='none'||s.visibility==='hidden')continue;
  let effectiveOpacity=1;
  for(let parent=n;parent&&parent!==root;parent=parent.parentElement)effectiveOpacity*=Number(getComputedStyle(parent).opacity);
  if(effectiveOpacity<.025)continue;
  const svg=n instanceof SVGElement;
  const hasPaint=v=>v&&v!=='none'&&v!=='transparent'&&!/^rgba\(.*,[ ]*0(?:\.0+)?\)$/.test(v);
  // Measure actually paintable primitives, not transparent SVG wrappers.
  const painted=svg?['rect','circle','ellipse','line','path','polygon','polyline','text'].includes(n.localName)&&
   ((n.localName!=='line'&&hasPaint(s.fill)&&Number(s.fillOpacity)>.02)||(hasPaint(s.stroke)&&Number(s.strokeOpacity)>.02&&parseFloat(s.strokeWidth)>0)):
   s.backgroundColor!=='rgba(0, 0, 0, 0)'&&s.backgroundColor!=='transparent'||
   ['Top','Right','Bottom','Left'].some(k=>parseFloat(s['border'+k+'Width'])>0&&s['border'+k+'Style']!=='none')||
   s.boxShadow!=='none'||Array.from(n.childNodes).some(x=>x.nodeType===3&&x.textContent.trim());
  if(!painted)continue;
  const r=n.getBoundingClientRect();
  if(!Number.isFinite(r.width)||!Number.isFinite(r.height)||r.width+r.height===0)continue;
  const pad=svg?Math.max(4,parseFloat(s.strokeWidth)||0):12;
  left=Math.min(left,(r.left-rect.left)/scale-pad);top=Math.min(top,(r.top-rect.top)/scale-pad);
  right=Math.max(right,(r.right-rect.left)/scale+pad);bottom=Math.max(bottom,(r.bottom-rect.top)/scale+pad);
 }
 return Number.isFinite(left)&&right>left&&bottom>top?{x:left,y:top,w:right-left,h:bottom-top}:null;
}
function protectedLanes(host,lane,face){
 const rect=host.getBoundingClientRect(),scale=rect.width/1080;
 const lanes=[lane];
 if(scale)for(const n of host.closest('[data-composition]')?.querySelectorAll('[data-protected-overlay]')||[]){
  const r=n.getBoundingClientRect();
  if(r.height>0&&getComputedStyle(n).visibility!=='hidden')lanes.push({top:(r.top-rect.top)/scale,bottom:(r.bottom-rect.top)/scale});
 }
 return lanes.filter(Boolean);
}
function FittedGraphic({children,lane,face,preferred,frame,sceneId,maxHeight,edit,captureFit}){
 const host=useRef(null),content=useRef(null);
 useLayoutEffect(()=>{
  if(captureFit||!host.current||!content.current)return;
  const node=content.current;
  node.style.transform='none';node.style.visibility='visible';
  for(const n of node.querySelectorAll('svg'))n.style.overflow='visible';
  const bounds=paintedBounds(node,host.current);
  const point=preferred|| (bounds?{x:bounds.x+bounds.w/2,y:bounds.y+bounds.h/2}:{x:540,y:850});
  const manual=edit?.x!=null||edit?.y!=null;
  if(edit?.x!=null)point.x=edit.x*1080;
  if(edit?.y!=null)point.y=edit.y*1920;
  const scale=edit?.scale??1;
  const fit=(edit?.opacity??1)>0?fitSceneBounds(bounds,protectedLanes(host.current,lane,face),face,point,maxHeight*scale,scale,manual):null;
  if(fit){node.style.transform='translate('+fit.tx+'px,'+fit.ty+'px) scale('+fit.s+')';}else node.style.visibility='hidden';
  // Emit layout evidence from the actual Chromium render, not the plan.
  if(sceneId!=='manual-tracked')console.log('MOBILE_SCENE_LAYOUT '+JSON.stringify({scene_id:sceneId,frame,status:fit?'placed':edit?.opacity===0?'disabled_opacity':bounds?'no_safe_region':'empty_bounds',box:fit?{x:fit.x,y:fit.y,w:fit.w,h:fit.h}:null,transform:fit?{tx:fit.tx,ty:fit.ty,s:fit.s}:null}));
 },[frame,sceneId,lane,face,preferred,maxHeight,edit,captureFit]);
 return <div ref={host} style={{position:'absolute',inset:0,pointerEvents:'none',overflow:'visible',zIndex:5}}>
  <div ref={content} style={{position:'absolute',left:0,top:0,width:1080,height:1685,transformOrigin:'top left',overflow:'visible',visibility:captureFit?'visible':'hidden',transform:captureFit?'translate('+captureFit.tx+'px,'+captureFit.ty+'px) scale('+captureFit.s+')':undefined,opacity:edit?.opacity??1}}>{children}</div>
 </div>;
}
// Actual model-authored JSX lives in the same measured caption box.
// It can animate its border or ornament but cannot create another text node.
// A user's fade sliders are measured in actual frames and affect both
// AI-supplied animation variables and the visible outer layer.
function sceneEnvelope(event,frame,motion){
 const len=Math.max(1,event.end_frame-event.start_frame),rel=frame-event.start_frame;
 const duration=(key,fallback)=>event.scene_edit?.[key]??Math.min(fallback,Math.max(1,Math.floor(len/2)));
 let a=duration('enter_frames',motion.enter_frames),b=duration('exit_frames',motion.exit_frames);
 if(a+b>len){const ratio=len/(a+b);a=Math.floor(a*ratio);b=len-a;}
 const enter=a===0?1:ease(clamp((rel+1)/a,0,1));
 const exit=b===0?1:ease(clamp((len-rel)/b,0,1));
 return {len,rel,progress:clamp(rel/len,0,1),enter,exit,alpha:enter*exit,enterFrames:a,exitFrames:b};
}
function CaptionArt({event,frame,motion}){
 const host=useRef(null),art=useRef(null),Scene=generatedScenes[event.scene_id];
 useLayoutEffect(()=>{
  if(!host.current||!art.current)return;
  const s=Math.min(1,event.scene_edit?.scale??1);
  art.current.style.transform='scale('+host.current.clientWidth/800*s+','+host.current.clientHeight/120*s+')';
 },[frame,event,Scene]);
 if(!Scene)return null;
 const {rel,len,progress,enter,exit,alpha}=sceneEnvelope(event,frame,motion);
 const pop=.96+.04*enter;
 return <div ref={host} aria-hidden="true" style={{position:'absolute',inset:0,borderRadius:'inherit',overflow:'hidden',pointerEvents:'none',opacity:.65*(event.scene_edit?.opacity??1)*alpha,zIndex:0}}>
  <div ref={art} style={{position:'absolute',left:0,top:0,width:800,height:120,transformOrigin:'top left'}}>
   <Scene text="" word1="" word2="" word3="" word4="" word5="" word6="" word7="" word8="" frame={rel} progress={progress} enter={enter} exit={exit} pop={pop} duration={len} trackX={400} trackY={60}/>
  </div>
 </div>;
}
// Core Remotion design does not depend on DeepSeek returning a graphic event.
// The outer text box stays fixed for the collision solver. Animate only its
// interior and a small border treatment; never duplicate the text.
function styleDesignFrame(motion,frame,start,end){
 const d=motion?.design||{kind:'split_rail',rise:14,scale:.12,stroke:5};
 const len=Math.max(1,end-start),rel=clamp(frame-start,0,len);
 const entry=clamp((rel+1)/Math.max(1,Math.min(motion?.enter_frames||7,len*.45)),0,1);
 const eased=ease(entry),progress=clamp((rel+1)/len,0,1);
 return {kind:d.kind,stroke:d.stroke,progress,reveal:eased,
  y:(1-eased)*d.rise,scale:1-(1-eased)*d.scale,opacity:.65+.35*eased};
}
function StyleAccent({design,color}){
 const {kind,stroke,progress,reveal}=design;
 const base={stroke:color,strokeWidth:stroke,fill:'none',strokeLinecap:'round',vectorEffect:'non-scaling-stroke'};
 return <svg aria-hidden="true" viewBox="0 0 1000 100" preserveAspectRatio="none" style={{position:'absolute',inset:0,width:'100%',height:'100%',pointerEvents:'none',zIndex:0,opacity:.75,overflow:'hidden'}}>
  {kind==='split_rail'&&<g><line {...base} x1={30} y1={94} x2={30+430*reveal} y2={94}/><line {...base} x1={970-430*reveal} y1={94} x2={970} y2={94}/></g>}
  {kind==='sweep'&&<line {...base} x1={30} y1={94} x2={30+940*progress} y2={94}/>}
  {kind==='snap'&&<g><line {...base} x1={25} y1={94} x2={25+950*reveal} y2={94}/><line {...base} x1={25} y1={8} x2={25+140*reveal} y2={8}/></g>}
  {kind==='cinema'&&<g><line {...base} x1={50} y1={8} x2={50+900*reveal} y2={8}/><line {...base} x1={950-900*reveal} y1={94} x2={950} y2={94}/></g>}
  {kind==='baseline'&&<line {...base} x1={80} y1={94} x2={80+840*reveal} y2={94}/>}
  {kind==='brackets'&&<g><path {...base} d={'M '+(45+70*reveal)+' 8 H 35 V 35 M 35 65 V 94 H '+(45+70*reveal)}/><path {...base} d={'M '+(955-70*reveal)+' 8 H 965 V 35 M 965 65 V 94 H '+(955-70*reveal)}/></g>}
  {kind==='centerline'&&<line {...base} x1={500-260*reveal} y1={94} x2={500+260*reveal} y2={94}/>}
  {kind==='soft'&&<line {...base} opacity={.35+.65*reveal} x1={500-400*reveal} y1={94} x2={500+400*reveal} y2={94}/>}
 </svg>;
}
function Caption({look,cues,words,frame,event,motion,manualTitle}){
 const ref=useRef(null);
 useLayoutEffect(()=>{const n=ref.current;if(!n)return;let px=parseFloat(n.style.fontSize);while(n.scrollWidth>n.clientWidth+1&&px>4){px-=.5;n.style.fontSize=px+'px';}},[frame,look]);
 const c=look.captions,t=frame/30,cue=cues.find(x=>x.start<=t&&t<x.end);
 const accent=event?.text_mode==='caption_accent'&&event.text_source!=='user_title';
 // One text owner per frame: no second copy of the spoken phrase.
 const activeCue=c.enabled?cue:null;
 const display=activeCue;
 if(!display)return null;
 const units=words.filter(w=>display.start<=w.start+1e-6&&w.end<=display.end+1e-6);
 const design=styleDesignFrame(motion,frame,Math.round(display.start*30),Math.ceil(display.end*30));
 const exact=(look.word_highlight||accent)&&units.length&&units.map(w=>w.text).join(' ')===display.text;
 const label=c.uppercase?display.text.toUpperCase():display.text;
 const x=clamp(c.x??.5,.15,.85),max=Math.min(850,2*Math.min(x,1-x)*1080-48);
 const rel=accent?frame-event.start_frame:0,emphasis=accent?Math.sin(Math.PI*clamp(rel/Math.max(1,motion.enter_frames*2),0,1)):0;
 return <div ref={ref} data-protected-overlay="caption" style={{position:'absolute',zIndex:20,top:c.position*100+'%',left:x*100+'%',transform:'translate(-50%,-50%)',maxWidth:max+36,width:'max-content',boxSizing:'border-box',whiteSpace:'nowrap',padding:'8px 18px',borderRadius:13,background:rgba(c.background,c.opacity),fontFamily:family(c.font_family),fontSize:fit(label,c.size*2,max),fontWeight:600,lineHeight:1.15,textAlign:'center',color:c.color,boxShadow:accent&&emphasis>0?'0 0 '+Math.round(emphasis*12)+'px '+rgba(c.color,.24):undefined,WebkitTextStroke:c.outline*2+'px '+c.background}}>
 {accent&&generatedScenes[event.scene_id]?<CaptionArt event={event} frame={frame} motion={motion}/>:<StyleAccent design={design} color={c.color}/>}
 <span style={{position:'relative',zIndex:1,display:'inline-block',transform:'translateY('+Math.min(4,design.y)+'px) scale('+design.scale+')',opacity:design.opacity,transformOrigin:'center center'}}>
 {exact?units.map((w,i)=>{
  const active=accent&&t>=w.start&&t<w.end;
  const phase=active?clamp((t-w.start)/Math.max(.05,w.end-w.start),0,1):0;
  const rise=active?Math.sin(Math.PI*phase)*Math.min(7,(motion.design?.rise||8)*.35):0;
  return <React.Fragment key={i}>{i?' ':''}<span style={{display:'inline-block',transform:'translateY('+(-rise)+'px)',opacity:look.word_highlight&&t<w.start ? .45 : 1,fontWeight:active?700:undefined,color:c.color}}>{c.uppercase?w.text.toUpperCase():w.text}</span></React.Fragment>;
 }):label}
 </span>
 </div>;
}
function GeneratedGraphic({event,look,frame,box,behind=false,lane,face,motion,captureFit}){
 const Scene=generatedScenes[event.scene_id];
 if(!Scene)throw Error('Missing model-generated React scene: '+event.scene_id);
 const {rel,len,progress,enter,exit,alpha,enterFrames}=sceneEnvelope(event,frame,motion);
 const pop=enterFrames===0?1:motion.motion==='fast'||motion.motion==='reels'?spring({frame:rel,fps:30,config:{damping:16,stiffness:220,mass:.65},durationInFrames:event.scene_edit?.enter_frames==null?10:Math.max(1,enterFrames)}):.96+.04*enter;
 const text=event.text||'',parts=text.split(/\s+/),words={};
 for(let i=0;i<8;i++)words['word'+(i+1)]=parts[i]||'';
 const trackX=box?clamp((box[0]+box[2]/2)*1080,110,970):540;
 const trackY=box?clamp((box[1]>.12?box[1]-.06:box[1]+box[3]+.06)*1920,120,1640):(behind?825:570);
 return <FittedGraphic lane={lane} face={behind?null:face} preferred={box?{x:trackX,y:trackY}:null} frame={frame} sceneId={event.scene_id} edit={event.scene_edit} captureFit={captureFit} maxHeight={motion.motion==='expert'?720:motion.motion==='cinema'?420:620}>
 <div style={{position:'absolute',left:0,top:0,width:1080,height:1685,overflow:'visible',opacity:alpha,color:look.captions.color,fill:look.captions.color,fontFamily:family(look.captions.font_family)}}>
  <Scene {...words} text={text} frame={rel} progress={progress} enter={enter} exit={exit} pop={pop}
   duration={len} trackX={trackX} trackY={trackY}/>
 </div>
 </FittedGraphic>;
}
function ManualTrackedLabel({text,look,box}){
 if(!text||!box)return null;
 return <div style={{position:'absolute',left:clamp(box[0]+box[2]/2,.15,.85)*100+'%',
 top:clamp(box[1]-.06,.06,.85)*100+'%',transform:'translate(-50%,-50%)',maxWidth:'80%',
 background:rgba(look.captions.background,look.captions.opacity),color:look.captions.color,padding:'8px 18px',borderRadius:13,
 fontFamily:family(look.captions.font_family),fontSize:look.captions.size*2,WebkitTextStroke:look.captions.outline*2+'px '+look.captions.background}}>{text}</div>;
}
// Text roles share the caption theme and reserve space in priority order.
// A title stays at the requested position unless a protected band requires a move.
function textPlacement(bounds,lanes,preferred){
 return fitGraphicBounds(bounds,lanes,preferred,620);
}
function UnifiedText({role,text,x,y,size,look,lane,frame,motion,totalFrames,uppercase=false}){
 const host=useRef(null),node=useRef(null),c=look.captions;
 const design=styleDesignFrame(motion,frame,0,totalFrames||90);
 useLayoutEffect(()=>{
  if(!host.current||!node.current)return;
  const n=node.current;
  n.style.transform='none';n.style.visibility='visible';
  const base=host.current.getBoundingClientRect(),r=n.getBoundingClientRect(),scale=base.width/1080;
  if(!scale){n.style.visibility='hidden';return;}
  const parent=host.current.closest('[data-composition]');
  const reserved=[lane];
  // Only higher-priority text may move this role. Graphics never move text.
  if(role==='signature'){
   const title=parent?.querySelector('[data-protected-overlay="title"]');
   if(title&&getComputedStyle(title).visibility!=='hidden'){
    const a=title.getBoundingClientRect();
    reserved.push({top:(a.top-base.top)/scale,bottom:(a.bottom-base.top)/scale});
   }
  }
  const fit=textPlacement({x:0,y:0,w:r.width/scale,h:r.height/scale},reserved,{x:x*1080,y:y*1920});
  if(!fit){n.style.visibility='hidden';return;}
  n.style.transform='translate('+fit.x+'px,'+fit.y+'px) scale('+fit.s+')';
 },[role,text,x,y,size,c,lane,frame]);
 if(!text?.trim())return null;
 return <div ref={host} style={{position:'absolute',inset:0,pointerEvents:'none',zIndex:role==='title'?21:19}}>
  <div ref={node} data-protected-overlay={role} style={{position:'absolute',left:0,top:0,transformOrigin:'top left',
   width:'max-content',maxWidth:880,boxSizing:'border-box',overflowWrap:'anywhere',whiteSpace:'pre-wrap',
   lineHeight:1.15,textAlign:'center',fontWeight:role==='title'?700:600,
   fontFamily:family(c.font_family),fontSize:size*2,color:c.color,background:rgba(c.background,c.opacity),
   WebkitTextStroke:c.outline*2+'px '+c.background,padding:'8px 18px',borderRadius:13,visibility:'hidden'}}>
   {role==='title'&&<StyleAccent design={design} color={c.color}/>}
   <span style={{position:'relative',display:'inline-block',transform:role==='title'?'translateY('+Math.min(4,design.y)+'px) scale('+design.scale+')':undefined,opacity:role==='title'?design.opacity:1}}>{uppercase?text.toUpperCase():text}</span>
  </div>
 </div>;
}
function normalizedText(text){return String(text||'').trim().replace(/\s+/g,' ').toLocaleLowerCase();}
function Reels(props){
 const localFrame=useCurrentFrame(),artwork=props.capture_artwork||null;
 const frame=artwork?artwork.frame:localFrame,look=props.look||defaultLook,lane=captionLane(look,props.cues),motion=props.motion||{motion:'reels',enter_frames:7,exit_frames:6};
 const faceSample=(props.frame_layout||[]).findLast(x=>x.frame<=frame),rawFace=faceSample?.face||null;
 const scene=anchor(props.scenes,frame);
 const zoom=scene?scene.scale_from+(scene.scale_to-scene.scale_from)*ease(clamp((frame-scene.start_frame)/scene.ramp_frames,0,1)):1;
 const face=rawFace?[(rawFace[0]-.5)*zoom+.5,(rawFace[1]-.5)*zoom+.5,rawFace[2]*zoom,rawFace[3]*zoom]:null;
 const event=look.graphics?anchor(props.events.filter(e=>e.kind!=='cut'&&e.text_mode!=='caption_accent'),frame):null;
 const captionEvent=look.graphics?anchor(props.events.filter(e=>e.kind!=='cut'&&e.text_mode==='caption_accent'),frame):null;
 const capture=artwork?.scene_id||null;
 const transition=look.graphics?anchor(props.events.filter(e=>e.kind==='cut'),frame):null;
 const tech=event?.technique;
 const transitionT=transition?clamp((frame-transition.start_frame)/Math.max(1,transition.end_frame-transition.start_frame),0,1):1;
 const blur=transition?.technique==='zoom_blur'?14*(1-transitionT):transition?.technique==='whip_pan'?20*(1-transitionT):0;
 const pan=transition?.technique==='whip_pan'?Math.round(130*(1-transitionT)):0;
 const transitionScale=transition?.technique==='zoom_blur'?1+.14*(1-transitionT):1;
 const reframe=false; // Never duplicate the only source clip as a fake collage.
 const tracked=props.tracking?.frames?.[frame],box=tracked?.box;
 const manualLabel=props.tracking?.label;
 const trackEvent=!reframe&&box&&event&&event.kind!=='hook'&&event.kind!=='cta'&&(manualLabel||tech==='hand_attached_graphic'||tech==='text_behind_person')?{...event,text:manualLabel||event.text}:null;
 const behind=!!trackEvent&&(props.tracking?.placement==='behind'||tech==='text_behind_person');
 const foreground=behind&&tracked?.foreground;
 const trackBox=box?[(box[0]-.5)*zoom+.5,(box[1]-.5)*zoom+.5,box[2]*zoom,box[3]*zoom]:null;
 const candidate=trackEvent||((tech==='hand_attached_graphic'||tech==='text_behind_person')?null:event);
 const graphic=candidate&&candidate.text_mode!=='caption_accent'?candidate:null;
 useLayoutEffect(()=>{if(event&&event.text_mode!=='caption_accent'&&(!graphic||(behind&&!foreground)))console.log('MOBILE_SCENE_LAYOUT '+JSON.stringify({scene_id:event.scene_id,frame,status:'missing_tracking',box:null}));},[frame,event,graphic,behind,foreground]);
 const title=props.manual_text?.enabled===false?null:props.manual_text;
 const cue=look.captions.enabled?props.cues.find(c=>c.start<=frame/30&&frame/30<c.end):null;
 const titleDuplicate=!!cue&&normalizedText(cue.text)===normalizedText(title?.text);
 const signatureDuplicate=normalizedText(look.brand)===normalizedText(title?.text)||normalizedText(look.brand)===normalizedText(cue?.text);
 const trackedDuplicate=normalizedText(manualLabel)===normalizedText(title?.text)||normalizedText(manualLabel)===normalizedText(cue?.text);
 const hasText=(look.captions.enabled&&props.cues.length>0)||!!title?.text?.trim();
 const opening=styleDesignFrame(motion,frame,0,props.frames||90);
 // No manufactured graphics or words for a deliberately text-free video.
 // A neutral entrance treatment still participates in the selected style.
 const openingShade=hasText?0:(1-opening.reveal)*(motion.motion==='fast' ? .24 : motion.motion==='reels' ? .18 : .12);
 // Artwork uses the exact transform observed in the video, at a frozen
 // source frame. Only the matte changes between local frames 0 and 1.
 // Do not mount hidden text, the source video, or a fresh layout solver.
 if(artwork){
  if(!graphic||graphic.scene_id!==capture)throw Error('Artwork scene missing at source frame '+frame+': '+capture);
  return <div data-composition="1" style={{position:'absolute',inset:0,background:localFrame===0?'#000000':'#ffffff',overflow:'hidden'}}>
   <style>{'svg{overflow:visible!important}'}</style>
   <GeneratedGraphic event={graphic} look={look} frame={frame} box={behind?null:trackEvent?trackBox:null} behind={behind} lane={lane} face={face} motion={motion} captureFit={artwork.transform}/>
  </div>;
 }
 return <div data-composition="1" style={{position:'absolute',inset:0,background:'#101018',overflow:'hidden',fontFamily:'Arial, sans-serif'}}>
 {!capture&&<AbsoluteFill style={{filter:blur?'blur('+blur+'px)':undefined,transform:'translateX('+pan+'px) scale('+(transitionScale+(pan?Math.abs(pan)/500:0))+')'}}>
 <Source zoom={zoom}/>
 {openingShade>0&&<AbsoluteFill style={{pointerEvents:'none',background:'rgba(0,0,0,'+openingShade+')'}}/>}
 </AbsoluteFill>}
 <Caption look={look} cues={props.cues} words={props.words} frame={frame} event={captionEvent} motion={motion} manualTitle={title}/>
 {!titleDuplicate&&<UnifiedText role="title" text={title?.text} x={title?.x??.5} y={title?.y??.28} size={title?.size??38} look={look} lane={lane} frame={frame} motion={motion} totalFrames={props.frames} uppercase={look.captions.uppercase}/>}
 {look.brand_enabled&&!signatureDuplicate&&<UnifiedText role="signature" text={look.brand} x={props.signature_layout?.x??.5} y={props.signature_layout?.y??look.brand_position} size={props.signature_layout?.size??look.brand_size} look={look} lane={lane} frame={frame}/>}
 {graphic&&(!capture||capture===graphic.scene_id)&&(!behind||foreground)&&<GeneratedGraphic event={graphic} look={look} frame={frame} box={behind?null:trackEvent?trackBox:null} behind={behind} lane={lane} face={face} motion={motion}/>}
 {!capture&&graphic&&foreground&&<AbsoluteFill style={{zIndex:6,transform:'scale('+zoom+')'}}><Img src={staticFile(tracked.foreground)} style={{width:'100%',height:'100%',objectFit:'cover'}}/></AbsoluteFill>}
 {!capture&&!event&&manualLabel&&!trackedDuplicate&&trackBox&&<FittedGraphic lane={lane} face={face} preferred={{x:(trackBox[0]+trackBox[2]/2)*1080,y:trackBox[1]*1920}} frame={frame} sceneId="manual-tracked" maxHeight={400}><ManualTrackedLabel text={manualLabel} look={look} box={trackBox}/></FittedGraphic>}

 </div>;
}
const defaults={frames:90,preview:false,look:defaultLook,cues:[],words:[],events:[],scenes:[],tracking:null,capture_artwork:null};
const sharedComposition={component:Reels,durationInFrames:90,width:1080,height:1920,fps:30,defaultProps:defaults,
 calculateMetadata:({props})=>({durationInFrames:props.frames})};
registerRoot(()=> <>
 <Composition id="MobileReels" {...sharedComposition}/>
 <Composition id="MobileSceneArtwork" {...sharedComposition} durationInFrames={2} calculateMetadata={()=>({durationInFrames:2})}/>
</>);
