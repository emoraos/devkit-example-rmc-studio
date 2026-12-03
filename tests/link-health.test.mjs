// File version: 0.5.1
import assert from 'node:assert/strict';
import test from 'node:test';
import {diagnostic,explain} from '../rmc_studio/web/link-health.mjs';

test('separates inference errors, disabled output and delayed results',()=>{
 assert.equal(diagnostic('live',{ws_phase:'error'}),'RMC-WS-01');
 assert.equal(diagnostic('live',{ws_error:'INFERENCE_V3_URL'}),'INFERENCE_V3_URL');
 assert.equal(diagnostic('wait_iq',{iq_age_s:3}),'RMC-IQ-01');
 assert.equal(diagnostic('stale',{ws_phase:'disabled'}),null);
 assert.equal(diagnostic('reconnecting',{ws_phase:'error'}),'RMC-MQTT-02');
 assert.equal(diagnostic('vitals_low_confidence',{}),null);
 assert.equal(diagnostic('stale',{}),'RMC-RESULT-01');
 for(const lang of ['en','zh'])assert.equal(explain('RMC-WS-01',lang).split(' · ').length,3);
});
