import test from 'node:test';
import assert from 'node:assert/strict';
import {validate} from './validate-generated.mjs';
test('unique JSX can use animation variables and SVG',()=>{
 assert.equal(validate("<div style={{position:'absolute',top:200,opacity:enter,transform:'scale('+pop+')'}}><svg width={200} height={100}><rect width={200*progress} height={80} fill={accent}/></svg><span>{text}</span></div>"),true);
});
test('reject executable source and external resource attributes',()=>{
 for(const source of [
  "<div>{globalThis.process}</div>",
  "<div style={{backgroundImage:'url(https://example.test/x)'}}/>",
  "<script>alert(1)</script>",
  "<div onClick={()=>fetch('https://example.test')}/>",
  "<img src='https://example.test/x'/>",
  "<svg><rect fill={'url('+text+')'}/></svg>",
  "<div style={{opacity:Math.random()}}/>",
  "<div>Invented 123</div>",
  "<div>{enter>0?'Invented':text}</div>",
  "<div dangerouslySetInnerHTML={{__html:text}}/>"
 ])assert.throws(()=>validate(source),undefined,source);
});
