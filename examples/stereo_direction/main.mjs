// File version: 0.2.1
import {direction} from '../../rmc_studio/stereo/direction.mjs';

let seed = 2;
const wave = Float32Array.from({length: 4100}, () => {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  return (seed / 2 ** 32 - .5) * .4;
});
const result = direction(wave.slice(0, 4096), wave.slice(3, 4099), 48000);
if (result.state !== 'live' || result.degrees <= 0) {
  throw new Error('Expected a rightward direction from generated samples');
}
console.log(`direction=R delay=${result.delayUs.toFixed(1)} µs`);
