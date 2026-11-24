// File version: 0.2.0
// Decimal tick spacing is shared by the bounds and their labels.
export function axis(lower,upper,minimumSpan) {
 const centre=(lower+upper)/2;
 const span=Math.max(upper-lower,minimumSpan);
 const approximate=span/4;
 const scale=10**Math.floor(Math.log10(approximate));
 const step=[1,2,2.5,5,10].map(f=>f*scale).find(v=>v>=approximate);
 const first=Math.floor((centre-span/2)/step+1e-9);
 const last=Math.ceil((centre+span/2)/step-1e-9);
 const precision=Math.max(0,Math.ceil(-Math.log10(step)));
 const decimals=Math.abs(step*10**precision-Math.round(step*10**precision))>1e-7
  ? precision+1 : precision;
 return {lower:first*step,upper:last*step,
  ticks:Array.from({length:last-first+1},(_,i)=>(first+i)*step),decimals};
}

export function cloudAxes(points) {
 const x=Math.max(.5,1.1*Math.max(...points.map(point=>Math.abs(point[0]))));
 const z=Math.max(1,1.1*Math.max(...points.map(point=>point[1])));
 return [axis(-x,x,1),axis(0,z,1)];
}
