// File version: 0.3.1
import assert from 'node:assert/strict';
import test from 'node:test';

const posted=[];
let Processor;
globalThis.currentTime=0;
globalThis.AudioWorkletProcessor=class {constructor(){this.port={postMessage:value=>posted.push(value)};}};
globalThis.registerProcessor=(_name,cls)=>{Processor=cls;};
await import('../rmc_studio/web/stereo-worklet.mjs');

test('missing stereo input is reported at a bounded rate and stereo blocks still flow', ()=>{
  const node=new Processor(), quantum=128/48000;
  for (let i=0;i<375;i++) { node.process([[]]); globalThis.currentTime+=quantum; }
  assert.ok(posted.length>=1 && posted.length<=5, `empty messages in 1 s: ${posted.length}`);
  assert.ok(posted.every(value=>value.channels===0));
  posted.length=0;
  const block=[new Float32Array(128).fill(.5), new Float32Array(128).fill(-.5)];
  for (let i=0;i<32;i++) { node.process([block]); globalThis.currentTime+=quantum; }
  assert.equal(posted.length,1);
  assert.equal(posted[0].left.length,4096);
  posted.length=0;
  node.process([[]]);
  assert.deepEqual(posted,[{channels:0}]);
});

test('mono is reported and cannot contaminate the next stereo window', ()=>{
  posted.length=0;
  const worklet=new Processor();
  const input=[new Float32Array(128).fill(.5),new Float32Array(128).fill(-.5)];
  worklet.process([input]);
  worklet.process([[input[0]]]);
  assert.deepEqual(posted,[{channels:1}]);
  for (let i=0;i<31;i++) worklet.process([input]);
  assert.equal(posted.length,1);
  worklet.process([input]);
  assert.equal(posted[1].channels,2);
  assert.ok(posted[1].left.every(value=>value===.5));
  assert.ok(posted[1].right.every(value=>value===-.5));
});
