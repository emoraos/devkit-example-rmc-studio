// File version: 0.4.0
import test from 'node:test';
import assert from 'node:assert/strict';
import {axis,cloudAxes,cloudProjection} from '../rmc_studio/web/point-cloud.mjs';
import {axis as compatibilityAxis} from '../plot.mjs';

test('a single point and two close points keep distinct physical ticks and the origin',()=>{
 assert.equal(compatibilityAxis,axis);
 for(const points of [[[-.31,.87]],[[-.31,.87],[-.32,.89]]]){
  const [x,z]=cloudAxes(points);
  for(const domain of [x,z]){
   const labels=domain.ticks.map(v=>v.toFixed(domain.decimals));
   assert.equal(new Set(labels).size,labels.length);
   assert.ok(labels.length>=4);
  }
  assert.ok(x.lower<=-.5&&x.upper>=.5);
  assert.equal(z.lower,0);
  assert.ok(z.upper>=1);
 }
});

test('rounding precision holds even on a quarter-unit grid',()=>{
 const domain=axis(0,1,1);
 assert.ok(domain.ticks.map(v=>v.toFixed(domain.decimals)).includes('0.25'));
});

test('orthographic point-cloud projection preserves three body coordinates', ()=>{
 const view={yaw:-.48,pitch:.48,zoom:1,panX:0,panY:0};
 const project=cloudProjection(view,900,480);
 const origin=project([0,0,0]);
 assert.ok(project([0,1,0]).x<origin.x);
 assert.ok(project([0,0,1]).y<origin.y);
 assert.ok(project([1,0,0]).depth>origin.depth);
 assert.deepEqual(cloudProjection({...view,panX:25,panY:-12},900,480)([0,0,0]),
  {...origin,x:origin.x+25,y:origin.y-12});
});
