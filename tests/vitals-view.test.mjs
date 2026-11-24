// File version: 0.2.0
import assert from 'node:assert/strict';
import test from 'node:test';
import {
  confidencePercent,
  hasRateSamples,
  metricNumber,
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
