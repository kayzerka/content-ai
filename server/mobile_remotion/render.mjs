import {bundle} from '@remotion/bundler';
import {selectComposition,renderMedia,renderFrames} from '@remotion/renderer';
import {readFile,mkdir,writeFile,readdir,copyFile} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {makeEntry} from './validate-generated.mjs';
const root=dirname(fileURLToPath(import.meta.url));
const [jobPath,publicDir,out]=process.argv.slice(2);
if(!jobPath||!publicDir||!out)throw Error('Usage: render.mjs job.json public output.mp4');
const inputProps=JSON.parse(await readFile(jobPath,'utf8'));
const send=(event,fields={})=>console.log(JSON.stringify({mobile_remotion:event,...fields}));
// Prefer the locally installed Chrome on macOS, where automatic browser
// downloads may fail behind a custom CA. Explicit configuration wins.
const macChrome='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const browserExecutable=process.env.MOBILE_REMOTION_BROWSER||
  (process.platform==='darwin'&&existsSync(macChrome)?macChrome:undefined);
const options={browserExecutable,timeoutInMilliseconds:90000,offthreadVideoThreads:2,logLevel:'warn'};
const generated=await makeEntry(inputProps);
try{
send('bundle');
const serveUrl=await bundle({entryPoint:generated.entryPoint,publicDir:resolve(publicDir),outDir:resolve(dirname(jobPath),'bundle')});
send('select');
const composition=await selectComposition({serveUrl,id:'MobileReels',inputProps,...options});
let previous=-1,encoding=false;
const layout=new Map();
send('render');
await renderMedia({serveUrl,composition,inputProps,codec:'h264',outputLocation:resolve(out),muted:true,
  scale:inputProps.preview ? 0.5 : 1,concurrency:1,overwrite:false,crf:20,pixelFormat:'yuv420p',
  ...options,onBrowserLog:log=>{
    const message=String(log.text||'');const marker='MOBILE_SCENE_LAYOUT ';
    const at=message.indexOf(marker);if(at<0)return;
    try{const row=JSON.parse(message.slice(at+marker.length));layout.set(row.scene_id+':'+row.frame,row);}catch{}
  },onProgress:p=>{
    if(p.renderedFrames!==previous){previous=p.renderedFrames;send('frames',{done:p.renderedFrames,total:composition.durationInFrames});}
    if(p.renderedFrames>=composition.durationInFrames&&!encoding){encoding=true;send('encode');}
  }});
await writeFile(resolve(dirname(jobPath),'scene-layout.json'),JSON.stringify([...layout.values()]));
// Capture a representative transparent frame from the real generated scene.
// This is an editing asset, not a second AI request or a substitute render.
if(inputProps.preview){
 const byScene=new Map();
 for(const row of layout.values())if(row.status==='placed'){
   if(!byScene.has(row.scene_id))byScene.set(row.scene_id,[]);
   byScene.get(row.scene_id).push(row);
 }
 const thumbnails=[];
 for(const [id,rows] of byScene){
   if(!/^scene-\d{4}$/.test(id))continue;
   rows.sort((a,b)=>a.frame-b.frame);
   const sample=rows[Math.floor(rows.length/2)];
   try{
     // Render one PNG using the same frame renderer as renderMedia.
     // Resolve the capture props before rendering, and keep it separate
     // from the already completed H.264 composition.
     const captureProps={...inputProps,capture_scene:id};
     const captureComposition=await selectComposition({serveUrl,id:'MobileSceneArtwork',inputProps:captureProps,...options});
     if(captureComposition.props?.capture_scene!==id)throw Error('capture_scene not resolved into composition.props');
     const outputDir=resolve(dirname(jobPath),'artwork-'+id);
     await mkdir(outputDir,{recursive:true});
     let observedPlacement=false;
     await renderFrames({serveUrl,composition:captureComposition,inputProps:captureProps,
       frameRange:[sample.frame,sample.frame],imageFormat:'png',outputDir,
       concurrency:1,muted:true,scale:.5,...options,onStart:()=>{},onFrameUpdate:()=>{},
       onBrowserLog:log=>{
         const message=String(log.text||''),marker='MOBILE_SCENE_LAYOUT ';
         const at=message.indexOf(marker);
         if(at<0)return;
         try{
           const row=JSON.parse(message.slice(at+marker.length));
           if(row.scene_id===id&&row.frame===sample.frame&&row.status==='placed')observedPlacement=true;
         }catch{}
       }});
     const files=(await readdir(outputDir)).filter(name=>name.endsWith('.png'));
     if(files.length!==1)throw Error('Expected exactly one scene PNG, found '+files.length);
     await copyFile(resolve(outputDir,files[0]),resolve(dirname(jobPath),id+'.png'));
     if(!observedPlacement)send('thumbnail_layout_warning',{scene_id:id,reason:'No placement browser log from capture'});
     thumbnails.push({scene_id:id,frame:sample.frame});
   }catch(error){
     const reason=String(error).slice(0,600);
     thumbnails.push({scene_id:id,frame:sample.frame,error:reason});
     send('thumbnail_error',{scene_id:id,reason});
   }
 }
 await writeFile(resolve(dirname(jobPath),'scene-thumbnails.json'),JSON.stringify(thumbnails));
}
send('done');
}finally{await generated.cleanup();}
