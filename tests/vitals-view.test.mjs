// File version: 0.5.3
import assert from 'node:assert/strict';
import test from 'node:test';
import {
  confidencePercent,
  hasRateSamples,
  metricNumber,
  serviceWave,
} from '../rmc_studio/web/vitals-view.mjs';

test('vitals formatting keeps valid units and hides absent values',()=>{
  assert.equal(metricNumber(72.25,1,' bpm'),'72.3 bpm');
  assert.equal(metricNumber(null,1,' bpm'),'—');
  assert.equal(confidencePercent(.84),'84%');
  assert.equal(confidencePercent(1.2),'—');
});

test('gap markers do not count as plotted rate samples',()=>{
  assert.equal(hasRateSamples([[0,null,null]]),false);
  assert.equal(hasRateSamples([[0,72,null]]),true);
});

test('the inference charts use only explicitly supplied service samples',()=>{
  const local={waves:[[4,.1,.5,.9,.83,.78]],phase:[[4,.1]]};
  assert.deepEqual(serviceWave(local,'respiration'),{current:false,confidence:null,report:'waiting_result',points:[]});
  assert.deepEqual(serviceWave(local,'heartbeat'),{current:false,confidence:null,report:'waiting_result',points:[]});
  const points=[[4,.72,.6],[5,null,null]];
  const payload={...local,inference_waves:{respiration:{current:false,confidence:null,report:'waiting_result',points}}};
  assert.deepEqual(serviceWave(payload,'respiration'),{current:false,confidence:null,report:'waiting_result',points});
  assert.deepEqual(serviceWave(payload,'heartbeat'),{current:false,confidence:null,report:'waiting_result',points:[]});
});
