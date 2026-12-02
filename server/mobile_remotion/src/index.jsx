import React from 'react';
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
function Caption({look,cues,words,frame}){
 const c=look.captions,t=frame/30,cue=cues.find(x=>x.start<=t&&t<x.end);
 if(!c.enabled||!cue)return null;
 const units=words.filter(w=>cue.start<=w.start+1e-6&&w.end<=cue.end+1e-6);
 const exact=look.word_highlight&&units.length&&units.map(w=>w.text).join(' ')===cue.text;
 const label=c.uppercase?cue.text.toUpperCase():cue.text;
 return <div style={{position:'absolute',top:c.position*100+'%',left:'50%',transform:'translate(-50%,-50%)',maxWidth:'86%',width:'max-content',padding:'8px 18px',borderRadius:13,background:rgba(c.background,c.opacity),fontFamily:family(c.font_family),fontSize:fit(label,c.size*2,850),fontWeight:600,lineHeight:1.15,textAlign:'center',color:c.color,WebkitTextStroke:c.outline*2+'px '+c.background}}>
 {exact?units.map((w,i)=><React.Fragment key={i}>{i?' ':''}<span style={{opacity:t>=w.start?1:.45}}>{c.uppercase?w.text.toUpperCase():w.text}</span></React.Fragment>):label}
 </div>;
}
function GeneratedGraphic({event,look,frame,box,behind=false}){
 const Scene=generatedScenes[event.scene_id];
 if(!Scene)throw Error('Missing model-generated React scene: '+event.scene_id);
 const rel=frame-event.start_frame,len=Math.max(1,event.end_frame-event.start_frame);
 const progress=clamp(rel/len,0,1),enter=clamp((rel+1)/8,0,1),exit=clamp((len-rel)/6,0,1);
 const pop=spring({frame:rel,fps:30,config:{damping:13,stiffness:220,mass:.65},durationInFrames:10});
 const text=event.text||'',parts=text.split(/\s+/),words={};
 for(let i=0;i<8;i++)words['word'+(i+1)]=parts[i]||'';
 const trackX=box?clamp((box[0]+box[2]/2)*1080,110,970):540;
 const trackY=box?clamp((box[1]>.12?box[1]-.06:box[1]+box[3]+.06)*1920,120,1640):(behind?825:570);
 return <AbsoluteFill style={{pointerEvents:'none',opacity:exit,height:1685,overflow:'hidden'}}>
  <Scene {...words} text={text} frame={rel} progress={progress} enter={enter} exit={exit} pop={pop}
   duration={len} trackX={trackX} trackY={trackY}/>
 </AbsoluteFill>;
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
 return <div style={{position:'absolute',top:look.brand_position*100+'%',left:'50%',transform:'translate(-50%,-50%)',maxWidth:'84%',padding:'12px 22px',borderRadius:14,background:rgba(look.brand_background,look.brand_opacity),color:look.brand_color,fontFamily:'Arial',fontSize:fit(look.brand,look.brand_size*2,840),textAlign:'center'}}>{look.brand}</div>;
}
function ManualTitle({title,look}){
 if(!title?.text?.trim())return null;
 return <div style={{position:'absolute',left:(title.x??.5)*100+'%',top:(title.y??.28)*100+'%',
 transform:'translate(-50%,-50%)',width:'max-content',maxWidth:'82%',whiteSpace:'pre-wrap',
 overflowWrap:'anywhere',textAlign:'center',lineHeight:1.15,fontWeight:700,
 fontFamily:family(look.accent_font_family),fontSize:(title.size??38)*2,
 color:look.accent_color,background:rgba(look.accent_background,look.accent_opacity),
 padding:'12px 20px',borderRadius:14}}>{title.text}</div>;
}
function Reels(props){
 const frame=useCurrentFrame(),look=props.look||defaultLook;
 const scene=anchor(props.scenes,frame);
 const zoom=scene?scene.scale_from+(scene.scale_to-scene.scale_from)*ease(clamp((frame-scene.start_frame)/scene.ramp_frames,0,1)):1;
 const event=look.graphics?anchor(props.events.filter(e=>e.kind!=='cut'),frame):null;
 const transition=look.graphics?anchor(props.events.filter(e=>e.kind==='cut'),frame):null;
 const tech=event?.technique;
 const transitionT=transition?clamp((frame-transition.start_frame)/Math.max(1,transition.end_frame-transition.start_frame),0,1):1;
 const blur=transition?.technique==='zoom_blur'?14*(1-transitionT):transition?.technique==='whip_pan'?20*(1-transitionT):0;
 const pan=transition?.technique==='whip_pan'?Math.round(130*(1-transitionT)):0;
 const transitionScale=transition?.technique==='zoom_blur'?1+.14*(1-transitionT):1;
 const reframe=['split_screen','background_blur','collage'].includes(tech);
 const tracked=props.tracking?.frames?.[frame],box=tracked?.box;
 const manualLabel=props.tracking?.label;
 const trackEvent=!reframe&&box&&event&&event.kind!=='hook'&&event.kind!=='cta'&&(manualLabel||tech==='hand_attached_graphic'||tech==='text_behind_person')?{...event,text:manualLabel||event.text}:null;
 const behind=!!trackEvent&&(props.tracking?.placement==='behind'||tech==='text_behind_person');
 const foreground=behind&&tracked?.foreground;
 const trackBox=box?[(box[0]-.5)*zoom+.5,(box[1]-.5)*zoom+.5,box[2]*zoom,box[3]*zoom]:null;
 const graphic=trackEvent||((tech==='hand_attached_graphic'||tech==='text_behind_person')?null:event);
 return <AbsoluteFill style={{background:'#101018',overflow:'hidden',fontFamily:'Arial, sans-serif'}}>
 <AbsoluteFill style={{filter:blur?'blur('+blur+'px)':undefined,transform:'translateX('+pan+'px) scale('+(transitionScale+(pan?Math.abs(pan)/500:0))+')'}}>
 {tech==='split_screen'?<AbsoluteFill style={{background:look.accent_background}}><div style={{position:'absolute',top:0,width:'100%',height:'56%',overflow:'hidden'}}><Source zoom={zoom}/></div></AbsoluteFill>:
 tech==='background_blur'?<><Source zoom={1.12} style={{filter:'blur(40px)',opacity:.75}}/><div style={{position:'absolute',top:'4%',left:'10%',width:'80%',height:'64%',overflow:'hidden',borderRadius:24,boxShadow:'0 12px 40px #0008'}}><Source zoom={zoom}/></div></>:
 tech==='collage'?<><Source zoom={1.12} style={{filter:'blur(30px)',opacity:.6}}/>{[0,1].map(i=><div key={i} style={{position:'absolute',left:i?'48%':'5%',top:i?'27%':'7%',width:'46%',height:'51%',borderRadius:22,overflow:'hidden',border:'4px solid '+look.accent_color,transform:'rotate('+(i?4:-4)+'deg)'}}><Source zoom={i?1.17:1}/></div>)}</>:
 <Source zoom={zoom}/>}
 </AbsoluteFill>
 {graphic&&(!behind||foreground)&&<GeneratedGraphic event={graphic} look={look} frame={frame} box={behind?null:trackEvent?trackBox:null} behind={behind}/>}
 {graphic&&foreground&&<AbsoluteFill style={{transform:'scale('+zoom+')'}}><Img src={staticFile(tracked.foreground)} style={{width:'100%',height:'100%',objectFit:'cover'}}/></AbsoluteFill>}
 {!event&&manualLabel&&trackBox&&<ManualTrackedLabel text={manualLabel} look={look} box={trackBox}/>}
 <Caption look={look} cues={props.cues} words={props.words} frame={frame}/>
 <Signature look={look}/>
 <ManualTitle title={props.manual_text} look={look}/>
 </AbsoluteFill>;
}
const defaults={frames:90,preview:false,look:defaultLook,cues:[],words:[],events:[],scenes:[],tracking:null};
registerRoot(()=> <Composition id="MobileReels" component={Reels} durationInFrames={90} width={1080} height={1920} fps={30} defaultProps={defaults} calculateMetadata={({props})=>({durationInFrames:props.frames})}/>);
