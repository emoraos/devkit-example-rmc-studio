// File version: 0.2.1
import assert from 'node:assert/strict';
import test from 'node:test';
import {direction} from '../rmc_studio/stereo/direction.mjs';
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
