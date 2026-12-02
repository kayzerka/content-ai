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
function paintedBounds(root,host){
 const rect=host.getBoundingClientRect(),scale=rect.width/1080;
 if(!scale)return null;
 let left=Infinity,top=Infinity,right=-Infinity,bottom=-Infinity;
 for(const n of root.querySelectorAll('*')){
  const s=getComputedStyle(n);
  if(s.display==='none'||s.visibility==='hidden')continue;
  const svg=n instanceof SVGElement;
  // Measure painted primitives and boxes. Ignore transparent positioning wrappers.
  const painted=svg?['rect','circle','ellipse','line','path','polygon','polyline','text'].includes(n.localName):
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
 const lanes=[lane,face?{top:face[1]*1920,bottom:(face[1]+face[3])*1920}:null];
 if(scale)for(const n of host.closest('[data-composition]')?.querySelectorAll('[data-protected-overlay]')||[]){
  const r=n.getBoundingClientRect();
  if(r.height>0)lanes.push({top:(r.top-rect.top)/scale,bottom:(r.bottom-rect.top)/scale});
 }
 return lanes.filter(Boolean);
}
function FittedGraphic({children,lane,face,preferred,frame,sceneId,maxHeight}){
 const host=useRef(null),content=useRef(null);
 useLayoutEffect(()=>{
  if(!host.current||!content.current)return;
  const node=content.current;
  node.style.transform='none';node.style.visibility='visible';
  for(const n of node.querySelectorAll('svg'))n.style.overflow='visible';
  const bounds=paintedBounds(node,host.current);
  const point=preferred|| (bounds?{x:bounds.x+bounds.w/2,y:bounds.y+bounds.h/2}:{x:540,y:850});
  const fit=fitGraphicBounds(bounds,protectedLanes(host.current,lane,face),point,maxHeight);
  if(fit){node.style.transform='translate('+fit.tx+'px,'+fit.ty+'px) scale('+fit.s+')';}else node.style.visibility='hidden';
 },[frame,sceneId,lane,face,preferred,maxHeight]);
 return <div ref={host} style={{position:'absolute',inset:0,pointerEvents:'none',overflow:'visible'}}>
  <div ref={content} style={{position:'absolute',left:0,top:0,width:1080,height:1685,transformOrigin:'top left',overflow:'visible',visibility:'hidden'}}>{children}</div>
 </div>;
}
function Caption({look,cues,words,frame,event,motion,manualTitle}){
 const c=look.captions,t=frame/30,cue=cues.find(x=>x.start<=t&&t<x.end);
 const accent=event?.text_mode==='caption_accent'&&event.text_source!=='user_title';
 // One text owner per frame: no second copy of the spoken phrase.
 const activeCue=c.enabled?cue:null;
 const display=activeCue;
 if(!display)return null;
 const units=words.filter(w=>display.start<=w.start+1e-6&&w.end<=display.end+1e-6);
 const exact=(look.word_highlight||accent)&&units.length&&units.map(w=>w.text).join(' ')===display.text;
 const label=c.uppercase?display.text.toUpperCase():display.text;
 const x=clamp(c.x??.5,.15,.85),max=Math.min(850,2*Math.min(x,1-x)*1080-48);
 const rel=accent?frame-event.start_frame:0,emphasis=accent?Math.sin(Math.PI*clamp(rel/Math.max(1,motion.enter_frames*2),0,1)):0;
 return <div data-protected-overlay="caption" style={{position:'absolute',zIndex:20,top:c.position*100+'%',left:x*100+'%',transform:'translate(-50%,-50%)',maxWidth:max+36,width:'max-content',boxSizing:'border-box',whiteSpace:'nowrap',padding:'8px 18px',borderRadius:13,background:rgba(c.background,c.opacity),fontFamily:family(c.font_family),fontSize:fit(label,c.size*2,max),fontWeight:accent?750:600,lineHeight:1.15,textAlign:'center',color:c.color,boxShadow:accent&&emphasis>0?'0 0 '+Math.round(emphasis*16)+'px '+rgba(c.color,.32):undefined,WebkitTextStroke:c.outline*2+'px '+c.background}}>
 {exact?units.map((w,i)=><React.Fragment key={i}>{i?' ':''}<span style={{opacity:look.word_highlight&&t<w.start ? .45 : 1,fontWeight:accent&&t>=w.start&&t<w.end?800:undefined,color:accent&&t>=w.start&&t<w.end?look.accent_color:undefined}}>{c.uppercase?w.text.toUpperCase():w.text}</span></React.Fragment>):label}
 </div>;
}
function GeneratedGraphic({event,look,frame,box,behind=false,lane,face,motion}){
 const Scene=generatedScenes[event.scene_id];
 if(!Scene)throw Error('Missing model-generated React scene: '+event.scene_id);
 const rel=frame-event.start_frame,len=Math.max(1,event.end_frame-event.start_frame);
 const progress=clamp(rel/len,0,1),enter=ease(clamp((rel+1)/Math.min(motion.enter_frames,Math.max(1,len/2)),0,1)),exit=ease(clamp((len-rel)/Math.min(motion.exit_frames,Math.max(1,len/2)),0,1));
 const pop=motion.motion==='fast'||motion.motion==='reels'?spring({frame:rel,fps:30,config:{damping:16,stiffness:220,mass:.65},durationInFrames:10}):.96+.04*enter;
 const text=event.text||'',parts=text.split(/\s+/),words={};
 for(let i=0;i<8;i++)words['word'+(i+1)]=parts[i]||'';
 const trackX=box?clamp((box[0]+box[2]/2)*1080,110,970):540;
 const trackY=box?clamp((box[1]>.12?box[1]-.06:box[1]+box[3]+.06)*1920,120,1640):(behind?825:570);
 return <FittedGraphic lane={lane} face={behind?null:face} preferred={box?{x:trackX,y:trackY}:null} frame={frame} sceneId={event.scene_id} maxHeight={motion.motion==='expert'?720:motion.motion==='cinema'?420:620}>
 <div style={{position:'absolute',left:0,top:0,width:1080,height:1685,overflow:'visible',opacity:exit}}>
  <Scene {...words} text={text} frame={rel} progress={progress} enter={enter} exit={exit} pop={pop}
   duration={len} trackX={trackX} trackY={trackY}/>
 </div>
 </FittedGraphic>;
}
function ManualTrackedLabel({text,look,box}){
 if(!text||!box)return null;
 return <div style={{position:'absolute',left:clamp(box[0]+box[2]/2,.15,.85)*100+'%',
 top:clamp(box[1]-.06,.06,.85)*100+'%',transform:'translate(-50%,-50%)',maxWidth:'80%',
 background:look.accent_background,color:look.accent_color,padding:12,borderRadius:12,
 fontFamily:family(look.accent_font_family),fontSize:look.accent_size*2}}>{text}</div>;
}
function Signature({look}){
 if(!look.brand_enabled||!look.brand?.trim())return null;
 return <div data-protected-overlay="signature" style={{position:'absolute',top:look.brand_position*100+'%',left:'50%',transform:'translate(-50%,-50%)',maxWidth:'84%',padding:'12px 22px',borderRadius:14,background:rgba(look.brand_background,look.brand_opacity),color:look.brand_color,fontFamily:'Arial',fontSize:fit(look.brand,look.brand_size*2,840),textAlign:'center'}}>{look.brand}</div>;
}
function ManualTitle({title,look}){
 if(!title?.text?.trim())return null;
 return <div data-protected-overlay="title" style={{position:'absolute',left:(title.x??.5)*100+'%',top:(title.y??.28)*100+'%',
 transform:'translate(-50%,-50%)',width:'max-content',maxWidth:'82%',whiteSpace:'pre-wrap',
 overflowWrap:'anywhere',textAlign:'center',lineHeight:1.15,fontWeight:700,
 fontFamily:family(look.accent_font_family),fontSize:(title.size??38)*2,
 color:look.accent_color,background:rgba(look.accent_background,look.accent_opacity),
 padding:'12px 20px',borderRadius:14}}>{title.text}</div>;
}
function Reels(props){
 const frame=useCurrentFrame(),look=props.look||defaultLook,lane=captionLane(look,props.cues),motion=props.motion||{motion:'reels',enter_frames:7,exit_frames:6};
 const faceSample=(props.frame_layout||[]).findLast(x=>x.frame<=frame),rawFace=faceSample?.face||null;
 const scene=anchor(props.scenes,frame);
 const zoom=scene?scene.scale_from+(scene.scale_to-scene.scale_from)*ease(clamp((frame-scene.start_frame)/scene.ramp_frames,0,1)):1;
 const face=rawFace?[(rawFace[0]-.5)*zoom+.5,(rawFace[1]-.5)*zoom+.5,rawFace[2]*zoom,rawFace[3]*zoom]:null;
 const event=look.graphics?anchor(props.events.filter(e=>e.kind!=='cut'),frame):null;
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
 return <div data-composition="1" style={{position:'absolute',inset:0,background:'#101018',overflow:'hidden',fontFamily:'Arial, sans-serif'}}>
 <AbsoluteFill style={{filter:blur?'blur('+blur+'px)':undefined,transform:'translateX('+pan+'px) scale('+(transitionScale+(pan?Math.abs(pan)/500:0))+')'}}>
 <Source zoom={zoom}/>
 </AbsoluteFill>
 {graphic&&(!behind||foreground)&&<GeneratedGraphic event={graphic} look={look} frame={frame} box={behind?null:trackEvent?trackBox:null} behind={behind} lane={lane} face={face} motion={motion}/>}
 {graphic&&foreground&&<AbsoluteFill style={{transform:'scale('+zoom+')'}}><Img src={staticFile(tracked.foreground)} style={{width:'100%',height:'100%',objectFit:'cover'}}/></AbsoluteFill>}
 {!event&&manualLabel&&trackBox&&<FittedGraphic lane={lane} face={face} preferred={{x:(trackBox[0]+trackBox[2]/2)*1080,y:trackBox[1]*1920}} frame={frame} sceneId="manual-tracked" maxHeight={400}><ManualTrackedLabel text={manualLabel} look={look} box={trackBox}/></FittedGraphic>}
 <Signature look={look}/>
 <ManualTitle title={props.manual_text} look={look}/>
 <Caption look={look} cues={props.cues} words={props.words} frame={frame} event={event} motion={motion} manualTitle={props.manual_text}/>
 </div>;
}
const defaults={frames:90,preview:false,look:defaultLook,cues:[],words:[],events:[],scenes:[],tracking:null};
registerRoot(()=> <Composition id="MobileReels" component={Reels} durationInFrames={90} width={1080} height={1920} fps={30} defaultProps={defaults} calculateMetadata={({props})=>({durationInFrames:props.frames})}/>);
