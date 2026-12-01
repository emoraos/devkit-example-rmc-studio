// File version: 0.4.0
import assert from 'node:assert/strict';
import test from 'node:test';
import {azimuth, confidenceColour, pathDifferenceMm, trailFrame} from '../rmc_studio/web/mic-polar.mjs';

test('left, broadside and right map to the ends and centre of the polar dial', () => {
  assert.deepEqual([-90, 0, 90].map(azimuth), [0, 90, 180]);
});

test('accepted score runs continuously from blue to green', () => {
  const blue = 'rgb(74, 149, 255)', green = 'rgb(89, 239, 155)';
  assert.equal(confidenceColour(.4), blue);
  assert.equal(confidenceColour(1), green);
  assert.notEqual(confidenceColour(.7), blue);
  assert.notEqual(confidenceColour(.7), green);
});

test('trail fades over the chosen duration and breaks across a gap', () => {
  const history = [
    {degrees: -42, delayUs: -60, score: .51, time: 1000},
    {degrees: -22, delayUs: -33, score: .8, time: 1100},
    {degrees: 24, delayUs: 36, score: .96, time: 1450},
  ];
  const view = trailFrame(history, 1450, 1000);
  assert.deepEqual(view.map(point => point.linked), [false, true, false]);
  assert.deepEqual(view.map(point => point.angle), [48, 68, 114]);
  assert.ok(view[0].opacity < view[1].opacity && view[1].opacity < view[2].opacity);
  assert.equal(view[0].radius, pathDifferenceMm(-60) / 31);
  assert.equal(trailFrame(history, 1700, 1000)[0].radius, view[0].radius);
  assert.equal(pathDifferenceMm(0), 0);
  assert.equal(pathDifferenceMm(90.38), 31);
  assert.equal(view[2].opacity, 1);
  assert.deepEqual(trailFrame(history, 2450, 1000), []);
  assert.equal(trailFrame(history, 2450, 4000).length, 3);
});
