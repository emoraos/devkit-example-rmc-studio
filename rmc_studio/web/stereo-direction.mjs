// File version: 0.2.0
export const SPACING_M = .031;
export const SOUND_M_S = 343;

// Normalized, pre-emphasized cross-correlation. Positive lag means the right
// microphone received the wave first. Search beyond the physical bound so
// implausible delay can be rejected instead of clipped onto the display.
export function direction(left, right, sampleHz) {
  if (left.length !== right.length || left.length < 1024 || sampleHz < 32000 || sampleHz > 192000) {
    return {state:'stereo'};
  }
  const physical = SPACING_M / SOUND_M_S * sampleHz;
  const edge = Math.ceil(physical * 2) + 1;
  let leftPower=0, rightPower=0, deltaPower=0, clipped=0;
  const l=new Float64Array(left.length), r=new Float64Array(right.length);
  for (let i=1;i<left.length;i++) {
    l[i]=left[i]-.9*left[i-1];
    r[i]=right[i]-.9*right[i-1];
    leftPower+=l[i]**2; rightPower+=r[i]**2; deltaPower+=(l[i]-r[i])**2;
    if (Math.abs(left[i])>.98 || Math.abs(right[i])>.98) clipped++;
  }
  if (!Number.isFinite(leftPower+rightPower) || clipped/left.length>.01) return {state:'quality'};
  if (Math.min(leftPower,rightPower)/left.length<1e-7) return {state:'quiet'};
  if (deltaPower<1e-9*(leftPower+rightPower)) return {state:'duplicate'};
  const scores=[];
  for (let lag=-edge;lag<=edge;lag++) {
    let a=0,b=0,dot=0;
    for (let i=edge+1;i<left.length-edge;i++) {
      const x=l[i], y=r[i-lag];
      a+=x*x; b+=y*y; dot+=x*y;
    }
    scores.push(dot/Math.sqrt(a*b));
  }
  const k=scores.indexOf(Math.max(...scores)), score=scores[k], next=scores[k+1], prior=scores[k-1];
  if (k===0 || k===scores.length-1 || score<.4 ||
      scores.some((other,i)=>Math.abs(i-k)>2 && other>score-.08)) return {state:'quality'};
  const parabola=2*(2*score-prior-next);
  const lag=k-edge+(parabola>0?(next-prior)/parabola:0);
  if (Math.abs(lag)>physical+.15) return {state:'quality'};
  const degrees=Math.asin(Math.max(-1,Math.min(1,lag/physical)))*180/Math.PI;
  return {state:'live',degrees,score,delayUs:lag/sampleHz*1e6};
}
