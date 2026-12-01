// File version: 0.4.0
import assert from 'node:assert/strict';
import test from 'node:test';
import {direction, DirectionWindow, MAX_DELAY_US} from '../rmc_studio/stereo/direction.mjs';
import {direction as compatibilityDirection} from '../audio.mjs';
import {direction as webCompatibilityDirection} from '../rmc_studio/web/stereo-direction.mjs';

let seed=2;
const wave=Float32Array.from({length:4200},()=>{
 seed=(Math.imul(seed,1664525)+1013904223)>>>0;
 return (seed/2**32-.5)*.4;
});
const left=wave.slice(21,4117);
const ofLag=lag=>wave.slice(21+lag,4117+lag);

test('left and right delays have different physical signs',()=>{
 assert.equal(compatibilityDirection, direction);
 assert.equal(webCompatibilityDirection, direction);
 for (const lag of [-3,-1,1,3]){
  const sample=direction(left,ofLag(lag),48000);
  assert.equal(sample.state,'live');
  assert.equal(Math.sign(sample.degrees),Math.sign(lag));
  assert.ok(Math.abs(sample.delayUs-lag/48000*1e6)<.5);
 }
});

test('dual mono, silence and physically impossible delay are rejected',()=>{
 assert.equal(direction(left,left,48000).state,'duplicate');
 assert.equal(direction(new Float32Array(4096),new Float32Array(4096),48000).state,'quiet');
 assert.equal(direction(left,ofLag(7),48000).state,'quality');
});

test('a broad peak from bass-heavy audio still yields a direction', () => {
 let filtered=0;
 const bass=Float32Array.from(wave,value=>filtered=.99*filtered+value*.2);
 const measurement=direction(bass.slice(21,4117),bass.slice(24,4120),48000);
 assert.equal(measurement.state,'live');
 assert.ok(Math.abs(measurement.delayUs-62.5)<.5);
});

test('repeated correlation peaks and clipping remain distinguishable', () => {
 const tone=Float32Array.from({length:4100},(_,i)=>.4*Math.sin(i*Math.PI/4));
 assert.equal(direction(tone.slice(0,4096),tone.slice(2,4098),48000).state,'quality');
 assert.equal(direction(new Float32Array(4096).fill(1),left,48000).state,'micClipped');
});

test('fractional delay decodes both endfire boundaries and rejects impossible lag', () => {
 const tones=Array.from({length:27},(_,i)=>[.015+i*.39/27,Math.sin(i*i+3)*10]);
 const signal=offset=>Float32Array.from({length:4096},(_,i)=>
  tones.reduce((sum,[f,phase])=>sum+.018*Math.sin(2*Math.PI*f*(i+offset)+phase),0));
 const left=signal(0);
 const limit=MAX_DELAY_US*48000*1e-6;
 for (const sign of [-1,1]){
  const result=direction(left,signal(sign*limit),48000);
  assert.equal(result.state,'live');
  assert.equal(result.degrees,sign*90);
 }
 assert.equal(direction(left,signal(limit+.5),48000).state,'quality');
 const broadside=left.map(value=>value*.9999999);
 assert.equal(direction(left,broadside,48000).degrees,0);
});

test('time window damps broadside jitter and rejects one-frame direction jumps', () => {
 const filter=new DirectionWindow();
 const push=(delayUs,time)=>filter.update({state:'live',score:.9,delayUs},time);
 assert.equal(push(-.8,0),null);
 assert.equal(push(.6,85),null);
 assert.equal(push(.5,170).degrees,0);
 assert.equal(push(80,255).degrees,0);
 assert.equal(push(-1,340).degrees,0);
 assert.equal(push(82,800),null);
 assert.equal(push(84,885),null);
 assert.ok(push(81,970).degrees>60);
});
