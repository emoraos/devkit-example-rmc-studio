// File version: 0.2.0
import test from 'node:test';
import assert from 'node:assert/strict';
import {axis,cloudAxes} from '../rmc_studio/web/point-cloud.mjs';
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
