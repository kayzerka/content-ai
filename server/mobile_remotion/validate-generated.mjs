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
export function validate(source,visualOnly=false){
 if(typeof source!=='string'||source.length<10||source.length>16000)fail('invalid source length');
 const tree=parseExpression(source,{plugins:['jsx']});
 if(!['JSXElement','JSXFragment'].includes(tree.type))fail('expected JSX root');
 walk(tree);
 if(visualOnly)assertVisualOnly(tree);
 return true;
}
export async function makeEntry(inputProps){
 const dir=resolve(ROOT,'.remotion','jobs');
 await mkdir(dir,{recursive:true});
 const work=await mkdtemp(resolve(dir,'job-'));
 try{
  const components=[];const ids=new Set();
  for(const event of inputProps.events||[]){
   if(event.kind==='cut'||event.text_mode==='caption_accent'||!inputProps.look.graphics)continue;
   if(!/^scene-\d{4}$/.test(event.scene_id||'')||ids.has(event.scene_id))fail('missing or duplicate generated scene ID');
   ids.add(event.scene_id);validate(event.jsx,event.text_mode==='visual_only');
   components.push(JSON.stringify(event.scene_id)+': ({text,word1,word2,word3,word4,word5,word6,word7,word8,frame,progress,enter,exit,pop,duration,trackX,trackY}) => {\nconst {accent,background,font,size,opacity}=BRAND;\nreturn (\n'+event.jsx+'\n);\n}');
   delete event.jsx;
  }
  const look=inputProps.look||{};
  const brand={accent:look.accent_color,background:look.accent_background,
   font:look.accent_font_family==='serif'?'Georgia, Times New Roman, serif':'Arial, Helvetica, sans-serif',
   size:look.accent_size*2,opacity:look.accent_opacity};
  await writeFile(resolve(work,'brand.ts'),'export const BRAND = '+JSON.stringify(brand)+';\n');
  await writeFile(resolve(work,'generated.jsx'),"import React from 'react';\nimport {BRAND} from './brand';\nexport const generatedScenes={\n"+components.join(',\n')+'\n};\n');
  await copyFile(resolve(ROOT,'src','index.jsx'),resolve(work,'index.jsx'));
  return {entryPoint:resolve(work,'index.jsx'),cleanup:()=>rm(work,{recursive:true,force:true})};
 }catch(e){await rm(work,{recursive:true,force:true});throw e;}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 try{const input=JSON.parse(readFileSync(0,'utf8'));validate(input.jsx,!!input.visual_only);console.log('valid JSX');}
 catch(e){console.error(e.message);process.exitCode=1;}
}
