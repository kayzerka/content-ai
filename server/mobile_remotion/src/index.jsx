import React from 'react';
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
function Graphic({event,look,frame,box,behind=false}){
 const rel=frame-event.start_frame,len=event.end_frame-event.start_frame;
 const pop=spring({frame:rel,fps:30,config:{damping:13,stiffness:220,mass:.65},durationInFrames:10});
 const opacity=clamp(Math.min((rel+1)/3,(len-rel)/4),0,1);
 const tech=event.technique||'kinetic_text',text=event.text||'';
 const isHook=event.kind==='hook', isCTA=event.kind==='cta';
 const isCard=['ui_card','progress_check','cta_pill','split_screen','collage','background_blur'].includes(tech)||isCTA;
 const y=box?clamp((box[1]>.12?box[1]-.06:box[1]+box[3]+.06),.08,.90):behind ? .43 : tech==='split_screen' ? .68 : tech==='background_blur' ? .73 : isCTA ? .66 : .30;
 const x=box?clamp(box[0]+box[2]/2,.22,.78):.5;
 const style={position:'absolute',left:x*100+'%',top:y*100+'%',transform:'translate(-50%,-50%) scale('+(.68+.32*pop)+')',maxWidth:'86%',width:'max-content',textAlign:'center',opacity,fontFamily:family(look.accent_font_family),fontSize:fit(text,look.accent_size*2*(isHook?1.12:1)),fontWeight:800,lineHeight:1.12,color:look.accent_color,WebkitTextStroke:'1px '+look.accent_outline_color,textShadow:'0 4px 14px #0008',padding:isCard?'24px 32px':'6px 12px',borderRadius:isCTA?48:20,background:isCard?rgba(look.accent_background,look.accent_opacity):'transparent',boxShadow:isCard?'0 12px 30px #0006':undefined};
 return <div style={style}>
 {tech==='progress_check'&&<div style={{fontSize:38,marginBottom:14,opacity:pop}}>✓</div>}
 {tech==='ui_card'&&<div style={{height:6,width:Math.max(4,pop*100)+'%',background:look.accent_color,borderRadius:6,marginBottom:18}}/>}
 {tech==='kinetic_text'?text.split(' ').map((word,i)=><span key={i} style={{display:'inline-block',marginRight:12,transform:'translateY('+Math.max(0,20-(rel-i)*5)+'px)',opacity:clamp((rel-i+1)/3,0,1)}}>{word}</span>):text}
 {tech==='progress_check'&&<div style={{marginTop:18,height:10,background:'#ffffff33',borderRadius:10,overflow:'hidden'}}><div style={{height:'100%',background:look.accent_color,width:clamp(pop*100,0,100)+'%'}}/></div>}
 </div>;
}
function Signature({look}){
 if(!look.brand_enabled||!look.brand?.trim())return null;
 return <div style={{position:'absolute',top:look.brand_position*100+'%',left:'50%',transform:'translate(-50%,-50%)',maxWidth:'84%',padding:'12px 22px',borderRadius:14,background:rgba(look.brand_background,look.brand_opacity),color:look.brand_color,fontFamily:'Arial',fontSize:fit(look.brand,look.brand_size*2,840),textAlign:'center'}}>{look.brand}</div>;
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
 const trackEvent=!reframe&&box&&(manualLabel||event)&&event?.kind!=='hook'&&event?.kind!=='cta'?{...(event||{kind:'accent',start_frame:0,end_frame:props.frames}),text:manualLabel||event.text,technique:'ui_card'}:null;
 const behind=!!trackEvent&&(props.tracking?.placement==='behind'||tech==='text_behind_person');
 const foreground=behind&&tracked?.foreground;
 const trackBox=box?[(box[0]-.5)*zoom+.5,(box[1]-.5)*zoom+.5,box[2]*zoom,box[3]*zoom]:null;
 const graphic=trackEvent||((tech==='hand_attached_graphic'||tech==='text_behind_person'||(props.tracking&&manualLabel))?null:event);
 return <AbsoluteFill style={{background:'#101018',overflow:'hidden',fontFamily:'Arial, sans-serif'}}>
 <AbsoluteFill style={{filter:blur?'blur('+blur+'px)':undefined,transform:'translateX('+pan+'px) scale('+(transitionScale+(pan?Math.abs(pan)/500:0))+')'}}>
 {tech==='split_screen'?<AbsoluteFill style={{background:look.accent_background}}><div style={{position:'absolute',top:0,width:'100%',height:'56%',overflow:'hidden'}}><Source zoom={zoom}/></div></AbsoluteFill>:
 tech==='background_blur'?<><Source zoom={1.12} style={{filter:'blur(40px)',opacity:.75}}/><div style={{position:'absolute',top:'4%',left:'10%',width:'80%',height:'64%',overflow:'hidden',borderRadius:24,boxShadow:'0 12px 40px #0008'}}><Source zoom={zoom}/></div></>:
 tech==='collage'?<><Source zoom={1.12} style={{filter:'blur(30px)',opacity:.6}}/>{[0,1].map(i=><div key={i} style={{position:'absolute',left:i?'48%':'5%',top:i?'27%':'7%',width:'46%',height:'51%',borderRadius:22,overflow:'hidden',border:'4px solid '+look.accent_color,transform:'rotate('+(i?4:-4)+'deg)'}}><Source zoom={i?1.17:1}/></div>)}</>:
 <Source zoom={zoom}/>}
 </AbsoluteFill>
 {graphic&&(!behind||foreground)&&<Graphic event={graphic} look={look} frame={frame} box={behind?null:trackEvent?trackBox:null} behind={behind}/>}
 {graphic&&foreground&&<AbsoluteFill style={{transform:'scale('+zoom+')'}}><Img src={staticFile(tracked.foreground)} style={{width:'100%',height:'100%',objectFit:'cover'}}/></AbsoluteFill>}
 <Caption look={look} cues={props.cues} words={props.words} frame={frame}/>
 <Signature look={look}/>
 </AbsoluteFill>;
}
const defaults={frames:90,preview:false,look:defaultLook,cues:[],words:[],events:[],scenes:[],tracking:null};
registerRoot(()=> <Composition id="MobileReels" component={Reels} durationInFrames={90} width={1080} height={1920} fps={30} defaultProps={defaults} calculateMetadata={({props})=>({durationInFrames:props.frames})}/>);
