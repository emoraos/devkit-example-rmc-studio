// File version: 0.5.7
import assert from 'node:assert/strict';
import test from 'node:test';
import {
  confidencePercent,
  hasRateSamples,
  metricNumber,
  displayTime, displayedSamples, WAVE_PLAYOUT_SECONDS,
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


test('playout reveals only original samples at their original device times',()=>{
  const real=[[19.9,.215,.88],[19.925,-.3,.88],[19.95,null,null],[20.25,.81,.1]];
  const wall=20.25+WAVE_PLAYOUT_SECONDS-.015;
  const seen=[...displayedSamples(real,displayTime(0,wall*1000))];
  assert.deepEqual(seen,real.slice(0,3));
  assert.equal(seen[0],real[0]);
  assert.deepEqual([...displayedSamples(real,displayTime(0,(wall+.025)*1000))],real);
});

test('waveform packets received in one batch are exposed gradually at device cadence',()=>{
  const points=Array.from({length:8},(_,i)=>[8+i*.025,.123+i/50,.6]);
  const received=9.1;
  const before=[...displayedSamples(points,displayTime(0,received*1000))];
  assert.equal(before.length,0);
  const start=8+WAVE_PLAYOUT_SECONDS+.0001;
  for(let i=0;i<8;i++){
    const end=displayTime(0,(start+i*.025)*1000);
    assert.deepEqual([...displayedSamples(points,end)],points.slice(0,i+1));
  }
});
