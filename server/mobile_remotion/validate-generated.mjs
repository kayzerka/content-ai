// Actual model-authored JSX, constrained to side-effect-free declarative graphics.
import {parseExpression} from '@babel/parser';
import {mkdir,mkdtemp,writeFile,copyFile,rm} from 'node:fs/promises';
import {readFileSync} from 'node:fs';
import {resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
const ROOT=dirname(fileURLToPath(import.meta.url));
const tags=new Set('div span svg g rect circle ellipse line path polygon polyline text'.split(' '));
const vars=new Set('text word1 word2 word3 word4 word5 word6 word7 word8 frame progress enter exit pop duration trackX trackY accent background font size opacity'.split(' '));
const styles=new Set('position left top right bottom width height maxWidth minWidth maxHeight minHeight display flexDirection alignItems justifyContent gap padding paddingLeft paddingRight paddingTop paddingBottom margin marginLeft marginRight marginTop marginBottom border borderTop borderBottom borderLeft borderRight borderRadius borderColor borderWidth borderStyle backgroundColor color fontFamily fontSize fontWeight lineHeight textAlign letterSpacing opacity transform transformOrigin overflow boxShadow textShadow WebkitTextStroke whiteSpace zIndex'.split(' '));
const attrs=new Set('viewBox x y x1 y1 x2 y2 cx cy r rx ry width height d points fill stroke strokeWidth strokeLinecap strokeLinejoin opacity transform textAnchor fontSize fontWeight'.split(' '));
const binaries=new Set(['+','-','*','/','%','<','>','<=','>=','===','!==']);
const logical=new Set(['&&','||','??']);
function fail(message){throw Error(message);}
function string(s){if(typeof s!=='string'||s.length>1000||/(?:url\s*\(|@import|https?:|javascript:|data:|\\)/i.test(s))fail('unsafe string');}
function key(n){if(n.type==='Identifier')return n.name;if(n.type==='StringLiteral')return n.value;fail('invalid property key');}
// Permit only explicitly enumerated pure operations. No arbitrary calls,
 // computed member access, callbacks, dynamic objects or global APIs.
const mathCalls=new Map(Object.entries({round:[1,1],floor:[1,1],ceil:[1,1],abs:[1,1],min:[1,8],max:[1,8],sin:[1,1],cos:[1,1],sqrt:[1,1],pow:[2,2]}));
const textCalls=new Set(['toUpperCase','toLowerCase','trim']);
function safeCall(n,depth,visibleOnly=false){
 const callee=n.callee;
 if(n.optional||callee.type!=='MemberExpression'||callee.computed||callee.optional||
    callee.object.type!=='Identifier'||callee.property.type!=='Identifier')fail('call not allowed: only whitelisted Math and transcript methods');
 const obj=callee.object.name,method=callee.property.name;
 if(/^(text|word[1-8])$/.test(obj)&&textCalls.has(method)&&n.arguments.length===0)return;
 if(!visibleOnly&&obj==='Math'&&mathCalls.has(method)){
  const [min,max]=mathCalls.get(method);
  if(n.arguments.length<min||n.arguments.length>max)fail('invalid Math argument count: '+method);
  for(const arg of n.arguments)walk(arg,depth+1);
  return;
 }
 fail('call not allowed: '+obj+'.'+method);
}
function visible(n,depth){
 if(!n||depth>32)fail('visible expression too deep');
 switch(n.type){
  case 'Identifier':if(!/^(text|word[1-8])$/.test(n.name))fail('visible value must be transcript text');return;
  case 'StringLiteral':string(n.value);if(/[\p{L}\p{N}]/u.test(n.value))fail('literal label not allowed');return;
  case 'NullLiteral':return;
  case 'CallExpression':safeCall(n,depth,true);return;
  case 'JSXElement':case 'JSXFragment':walk(n,depth+1);return;
  case 'ConditionalExpression':walk(n.test,depth+1);visible(n.consequent,depth+1);visible(n.alternate,depth+1);return;
  case 'LogicalExpression':if(n.operator!=='&&')fail('visible logical operator');walk(n.left,depth+1);visible(n.right,depth+1);return;
  default:fail('visible expression type: '+n.type);
 }
}
function walk(n,depth=0){
 if(!n||depth>32)fail('expression too deep');
 const next=x=>walk(x,depth+1);
 switch(n.type){
  case 'NumericLiteral':if(!Number.isFinite(n.value)||Math.abs(n.value)>1000000)fail('invalid number');return;
  case 'StringLiteral':string(n.value);return;
  case 'BooleanLiteral':case 'NullLiteral':return;
  case 'Identifier':if(!vars.has(n.name))fail('identifier not allowed: '+n.name);return;
  case 'CallExpression':safeCall(n,depth);return;
  case 'BinaryExpression':if(!binaries.has(n.operator))fail('binary operator');next(n.left);next(n.right);return;
  case 'LogicalExpression':if(!logical.has(n.operator))fail('logical operator');next(n.left);next(n.right);return;
  case 'UnaryExpression':if(!['+','-','!'].includes(n.operator))fail('unary operator');next(n.argument);return;
  case 'ConditionalExpression':next(n.test);next(n.consequent);next(n.alternate);return;
  case 'TemplateLiteral':for(const q of n.quasis)string(q.value.cooked);for(const x of n.expressions)next(x);return;
  case 'JSXElement':{
   const opening=n.openingElement;
   if(opening.name.type!=='JSXIdentifier'||!tags.has(opening.name.name))fail('tag not allowed');
   const seen=new Set();
   for(const a of opening.attributes){
    if(a.type!=='JSXAttribute'||a.name.type!=='JSXIdentifier')fail('attribute not allowed');
    const name=a.name.name;
    if(seen.has(name)||!a.value)fail('invalid attribute');seen.add(name);
    if(name==='style'){
     if(a.value.type!=='JSXExpressionContainer'||a.value.expression.type!=='ObjectExpression')fail('style must be inline object');
     for(const p of a.value.expression.properties){
      if(p.type!=='ObjectProperty'||p.computed||p.shorthand||!styles.has(key(p.key)))fail('style property not allowed');
      next(p.value);
     }
    }else{
     if(!attrs.has(name))fail('attribute not allowed: '+name);
     const v=a.value.type==='JSXExpressionContainer'?a.value.expression:a.value;
     if(name==='fill'||name==='stroke'){
      if(v.type==='Identifier'&&['accent','background'].includes(v.name))continue;
      if(v.type!=='StringLiteral'||!/^(?:none|currentColor|transparent|white|black|#[0-9a-f]{3,8})$/i.test(v.value))fail('unsafe SVG paint');
     }else next(v);
    }
   }
   for(const c of n.children){
    if(c.type==='JSXText'){
     if(/[\p{L}\p{N}]/u.test(c.value))fail('visible text must use transcript variables');
    }else if(c.type==='JSXExpressionContainer')visible(c.expression,depth+1);
    else next(c);
   }
   return;
  }
  case 'JSXFragment':for(const c of n.children){
   if(c.type==='JSXText'){if(/[\p{L}\p{N}]/u.test(c.value))fail('literal text');}
   else if(c.type==='JSXExpressionContainer')visible(c.expression,depth+1);
   else next(c);
  }return;
  default:fail('node not allowed: '+n.type);
 }
}
// In v6 a graphic cannot reproduce words owned by the subtitle layer.
function assertVisualOnly(n){
 if(!n||typeof n!=='object')return;
 if(n.type==='JSXOpeningElement'&&n.name.name==='text')fail('visual-only graphic: SVG text is not allowed');
 if(n.type==='JSXText'&&n.value.trim())fail('visual-only graphic: literal text is not allowed');
 if(n.type==='Identifier'&&/^(text|word[1-8])$/.test(n.name))fail('visual-only graphic: transcript belongs to the subtitle layer');
 for(const [k,v] of Object.entries(n)){
  if(k==='loc'||k==='start'||k==='end'||k==='extra')continue;
  if(Array.isArray(v))v.forEach(assertVisualOnly);else if(v&&typeof v==='object')assertVisualOnly(v);
 }
}
// Validate the semantic layer contract as well as JavaScript safety.
// Only actual visible child expressions count as typography, not a
// transcript variable used as a style attribute or a comment.
function inspectScene(tree,wordCount){
 let textNodes=0,animated=false;
 function visit(n,inText=false){
  if(!n||typeof n!=='object')return;
  if(n.type==='Identifier'){
   if(inText&&/^(text|word[1-8])$/.test(n.name)){
    if(n.name!=='text'&&Number(n.name.slice(4))>wordCount)fail('visible keyword outside selected phrase: '+n.name);
    textNodes++;
   }
   if(!inText&&/^(frame|progress|enter|exit|pop)$/.test(n.name))animated=true;
  }
  if(n.type==='JSXExpressionContainer'){visit(n.expression,inText);return;}
  if(n.type==='JSXElement'||n.type==='JSXFragment'){
   for(const a of n.openingElement?.attributes||[])visit(a.value,false);
   for(const child of n.children||[])visit(child,true);
   return;
  }
  if(inText&&n.type==='ConditionalExpression'){visit(n.test,false);visit(n.consequent,true);visit(n.alternate,true);return;}
  if(inText&&n.type==='LogicalExpression'){visit(n.left,false);visit(n.right,true);return;}
  for(const [k,v] of Object.entries(n)){
   if(['loc','start','end','extra'].includes(k))continue;
   if(Array.isArray(v))v.forEach(x=>visit(x,inText));
   else if(v&&typeof v==='object')visit(v,inText);
  }
 }
 visit(tree);
 return {textNodes,animated};
}
export function validate(source,visualOnly=false,options={}){
 if(typeof source!=='string'||source.length<10||source.length>16000)fail('invalid source length');
 const tree=parseExpression(source,{plugins:['jsx']});
 if(!['JSXElement','JSXFragment'].includes(tree.type))fail('expected JSX root');
 walk(tree);
 if(visualOnly)assertVisualOnly(tree);
 const facts=inspectScene(tree,options.wordCount??8);
 if(options.textRequired&&!facts.textNodes)fail('text-bearing scene must display actual selected transcript text');
 if(options.animated&&!facts.animated)fail('scene must use frame-driven animation in its visual attributes');
 return true;
}
// The generated source controls geometry and animation, never a competing palette.
export function themedSource(source){
 const tree=parseExpression(source,{plugins:['jsx']});
 const edits=[];
 function visit(n){
  if(!n||typeof n!=='object')return;
  if(n.type==='JSXOpeningElement'){
   for(const a of n.attributes){
    const name=a.name.name;
    if(name==='style'){
     for(const p of a.value.expression.properties){
      const k=key(p.key),v=p.value;
      if(['color','backgroundColor','borderColor'].includes(k))
       edits.push([v.start,v.end,'themePaint(('+source.slice(v.start,v.end)+'),'+JSON.stringify(k)+')']);
      else if(k==='fontFamily')edits.push([v.start,v.end,'font']);
      else if(k==='boxShadow'||k==='textShadow')edits.push([v.start,v.end,"'none'"]);
      else if(k==='WebkitTextStroke')edits.push([v.start,v.end,'outline']);
      else if(['border','borderTop','borderBottom','borderLeft','borderRight'].includes(k))
       edits.push([v.start,v.end,'themeBorder(('+source.slice(v.start,v.end)+'))']);
     }
    }else if(name==='fill'||name==='stroke'){
     const v=a.value,expr=v.type==='JSXExpressionContainer'?source.slice(v.expression.start,v.expression.end):JSON.stringify(v.value);
     edits.push([v.start,v.end,'{themePaint(('+expr+'),'+JSON.stringify(name)+')}']);
    }
   }
  }
  for(const [k,v] of Object.entries(n)){
   if(k==='loc'||k==='start'||k==='end'||k==='extra')continue;
   if(Array.isArray(v))v.forEach(visit);else if(v&&typeof v==='object')visit(v);
  }
 }
 visit(tree);
 for(const [a,b,replacement] of edits.sort((x,y)=>y[0]-x[0]))source=source.slice(0,a)+replacement+source.slice(b);
 return source;
}
export async function makeEntry(inputProps){
 const dir=resolve(ROOT,'.remotion','jobs');
 await mkdir(dir,{recursive:true});
 const work=await mkdtemp(resolve(dir,'job-'));
 try{
  const components=[];const ids=new Set();
  for(const event of inputProps.events||[]){
   if(event.kind==='cut'||!inputProps.look.graphics||(event.text_mode==='caption_accent'&&!event.jsx))continue;
   if(!/^scene-\d{4}$/.test(event.scene_id||'')||ids.has(event.scene_id))fail('missing or duplicate generated scene ID');
   ids.add(event.scene_id);validate(event.jsx,['visual_only','caption_accent'].includes(event.text_mode),{
    textRequired:event.text_mode==='kinetic_text'||(event.text_mode==='semantic_graphic'&&event.technique==='ui_card'),
    animated:['kinetic_text','semantic_graphic'].includes(event.text_mode),
    wordCount:event.text?.trim().split(/\s+/).length||8});
   components.push(JSON.stringify(event.scene_id)+': ({text,word1,word2,word3,word4,word5,word6,word7,word8,frame,progress,enter,exit,pop,duration,trackX,trackY}) => {\nconst {accent,background,font,size,opacity,outline}=BRAND;\nreturn (\n'+themedSource(event.jsx)+'\n);\n}');
   delete event.jsx;
  }
  const look=inputProps.look||{},c=look.captions||{};
  const brand={accent:c.color||'#ffffff',background:c.background||'#000000',
   font:c.font_family==='serif'?'Georgia, Times New Roman, serif':'Arial, Helvetica, sans-serif',
   size:(c.size||24)*2,opacity:c.opacity??.765,outline:(c.outline||0)*2+'px '+(c.background||'#000000')};
  await writeFile(resolve(work,'brand.ts'),'export const BRAND = '+JSON.stringify(brand)+';\n');
  await writeFile(resolve(work,'generated.jsx'),"import React from 'react';\nimport {BRAND} from './brand';\n"+`
function themePaint(value,role){
 if(value==null||value==='')return value;
 const s=String(value).trim().toLowerCase();
 if(s==='none'||s==='transparent'||s==='currentcolor'||/^rgba\\(.*[, ]0(?:\\.0+)?\\)$/.test(s))return value;
 if(role==='backgroundColor'){const h=BRAND.background;return 'rgba('+parseInt(h.slice(1,3),16)+','+parseInt(h.slice(3,5),16)+','+parseInt(h.slice(5,7),16)+','+BRAND.opacity+')';}
 if(role==='color'||role==='stroke'||role==='borderColor')return BRAND.accent;
 if(s===BRAND.accent.toLowerCase())return BRAND.accent;
 if(s===BRAND.background.toLowerCase()||s==='black'||s==='#000'||s==='#000000')return BRAND.background;
 return BRAND.accent;
}
function themeBorder(value){
 if(!value||value==='none'||value===0)return value;
 const width=String(value).match(/^[0-9.]+(?:px)?/);
 return (width?width[0].endsWith('px')?width[0]:width[0]+'px':'2px')+' solid '+BRAND.accent;
}
`+"\nexport const generatedScenes={\n"+components.join(',\n')+'\n};\n');
  await copyFile(resolve(ROOT,'src','index.jsx'),resolve(work,'index.jsx'));
  return {entryPoint:resolve(work,'index.jsx'),cleanup:()=>rm(work,{recursive:true,force:true})};
 }catch(e){await rm(work,{recursive:true,force:true});throw e;}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 try{const input=JSON.parse(readFileSync(0,'utf8'));validate(input.jsx,!!input.visual_only,{textRequired:!!input.text_required,animated:!!input.animated,wordCount:input.word_count??8});console.log('valid JSX');}
 catch(e){console.error(e.message);process.exitCode=1;}
}
