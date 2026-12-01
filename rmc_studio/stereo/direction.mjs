// File version: 0.4.0
export const SPACING_M = .031;
export const SOUND_M_S = 343;
export const MAX_DELAY_US = SPACING_M / SOUND_M_S * 1e6;
const WINDOW_MS = 420;
const CLEAR_GAP_MS = 260;

export function delayDegrees(delayUs) {
  return Math.asin(Math.max(-1, Math.min(1, delayUs / MAX_DELAY_US))) * 180 / Math.PI;
}

// A positive dL-dR means the right mic hears first. In the RMC +X forward,
// +Y left, +Z up body frame this is -Y. For the displayed half plane the
// forward direction is +X; the same TDOA can also occur behind the array.
// Bearing is referenced to the mic-pair midpoint.
export class DirectionWindow {
  clear() {
    this.frames = [];
  }

  constructor() {
    this.clear();
  }

  update(estimate, now) {
    const previous = this.frames.at(-1);
    if (previous && now - previous.now > CLEAR_GAP_MS) this.clear();
    this.frames = this.frames.filter(frame => now - frame.now <= WINDOW_MS);
    if (estimate.state !== 'live') return null;

    this.frames.push({...estimate, now});
    if (this.frames.length < 3) return null;
    const sorted = this.frames.map(frame => frame.delayUs).sort((a, b) => a - b);
    const mid = Math.floor(sorted.length / 2);
    const median = (sorted[mid] + sorted[Math.floor((sorted.length - 1) / 2)]) / 2;
    let delay = 0, score = 0, total = 0;
    for (const frame of this.frames) {
      if (Math.abs(frame.delayUs - median) > .18 * MAX_DELAY_US) continue;
      const weight = (1 - .55 * (now - frame.now) / WINDOW_MS) * frame.score;
      total += weight;
      delay += frame.delayUs * weight;
      score += frame.score * weight;
    }
    if (!total) return null;
    const average = delay / total;
    // Remove sub-degree jitter around broadside in the linear TDOA domain.
    const delayUs = Math.abs(average) <= 1.3 ? 0 : average;
    return {degrees: delayDegrees(delayUs), score: score / total, delayUs};
  }
}

function sinc(x) {
  return x === 0 ? 1 : Math.sin(Math.PI * x) / (Math.PI * x);
}

function refinePeak(scores, centre) {
  let best = scores[centre], index = centre;
  // Reconstruct the correlation lobe at fractional lags. A quadratic on
  // three integer bins pulls wideband peaks back towards an integer sample.
  for (let step = -24; step <= 24; step++) {
    const position = centre + step / 32;
    let value = 0, weight = 0;
    for (let i = Math.max(0, Math.ceil(position - 6)); i <= Math.min(scores.length - 1, position + 6); i++) {
      const delta = position - i;
      const kernel = sinc(delta) * sinc(delta / 6);
      weight += kernel;
      value += kernel * scores[i];
    }
    if (value / weight > best) {
      best = value / weight;
      index = position;
    }
  }
  return [index, Math.min(1, best)];
}

// Normalized, pre-emphasized cross-correlation. Positive lag means the right
// microphone received the wave first. Search beyond the physical bound so
// implausible delay can be rejected instead of clipped onto the display.
export function direction(left, right, sampleHz) {
  if (left.length !== right.length || left.length < 1024 || sampleHz < 32000 || sampleHz > 192000) {
    return {state:'stereo'};
  }
  const physical = SPACING_M / SOUND_M_S * sampleHz;
  const edge = Math.ceil(physical * 2) + 3;
  let leftPower=0, rightPower=0, deltaPower=0, clipped=0;
  const l=new Float64Array(left.length), r=new Float64Array(right.length);
  for (let i=1;i<left.length;i++) {
    l[i]=left[i]-.9*left[i-1];
    r[i]=right[i]-.9*right[i-1];
    leftPower+=l[i]**2; rightPower+=r[i]**2; deltaPower+=(l[i]-r[i])**2;
    if (Math.abs(left[i])>.98 || Math.abs(right[i])>.98) clipped++;
  }
  if (!Number.isFinite(leftPower+rightPower)) return {state:'quality'};
  if (clipped/left.length>.01) return {state:'micClipped'};
  if (Math.min(leftPower,rightPower)/left.length<1e-7) return {state:'quiet'};
  if (deltaPower<=Number.EPSILON*(leftPower+rightPower)) return {state:'duplicate'};
  const scores=[];
  for (let lag=-edge;lag<=edge;lag++) {
    let a=0,b=0,dot=0;
    for (let i=edge+1;i<left.length-edge;i++) {
      const x=l[i], y=r[i-lag];
      a+=x*x; b+=y*y; dot+=x*y;
    }
    scores.push(dot/Math.sqrt(a*b));
  }
  const k=scores.indexOf(Math.max(...scores)), score=scores[k];
  if (k<=0 || k===scores.length-1 || score<.4) return {state:'quality'};
  // A wide correlation lobe is common with speech. Only another local
  // maximum or a rising edge of the search window competes with the peak.
  if (scores.some((other,i)=>Math.abs(i-k)>2 && other>score-.08 &&
      other >= (scores[i-1] ?? -Infinity) && other >= (scores[i+1] ?? -Infinity))) {
    return {state:'quality'};
  }
  const [peak, strength] = refinePeak(scores, k);
  const lag = peak - edge;
  if (Math.abs(lag) > physical + Math.max(.20, physical * .035)) return {state:'quality'};
  // Within half a fractional bin of endfire, report the boundary. Lag well
  // outside the array's physical limit was rejected above.
  const bounded = Math.abs(lag) >= physical - 1 / 32 ? Math.sign(lag) * physical : lag;
  const delayUs = bounded / sampleHz * 1e6;
  return {state:'live', degrees:delayDegrees(delayUs), score:strength, delayUs};
}
