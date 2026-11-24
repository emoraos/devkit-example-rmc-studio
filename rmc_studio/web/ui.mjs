// File version: 0.2.1
import {axis, cloudAxes} from './point-cloud.mjs';
import {
  confidencePercent,
  hasRateSamples,
  metricNumber,
} from './vitals-view.mjs';
import {direction, SPACING_M, SOUND_M_S} from '../stereo/direction.mjs';

const words={
 en:{
  studio:'RMC Studio',cloud:'Radar point cloud',vitals:'Physiological signals',mic:'Dual-microphone direction',lang:'中文',
  connecting:'Connecting to Finnox…',reconnecting:'Reconnecting to Finnox…',access:'Check the MQTT app permissions and broker connection.',
  rf:'RF settings unavailable. Read ACTIVE on the radar in Finnox.',live:'Live',wait_iq:'Waiting for verified radar data.',
  wait_result:'Waiting for inference results. Check the service in Finnox.',stale:'Results expired. Check the service connection in Finnox.',
  quality:'Signal quality is low.',axes:'Array X horizontal · Z forward · colour shows array Y. Coordinates are nominal.',
  receive:'RF parameters',rfSource:'Source',active:'Device ACTIVE readback',digest:'Configuration SHA-256',spacing:'Antenna centre spacing',
  centre:'Sweep midpoint',start:'Start frequency',band:'Sweep bandwidth',rate:'ADC rate',slope:'Chirp slope',frame:'Frame rate',
  phase:'Radar phase waveform (rad)',phaseNote:'Unwrapped RX0/TX0 phase at one range bin. The service supplies rate estimates.',
  phaseRange:'Range bin',rates:'Remote rate trends',heart:'Heart rate',breathing:'Breathing rate',confidence:'Heart-rate confidence',
  noWave:'Waiting for a continuous radar echo.',noRates:'Waiting for valid estimates.',noPoints:'Waiting for reflector peaks.',
  ranges:'Reflector peaks',coordinates:'Nominal X / Y / Z',noDirection:'Direction unresolved',power:'Relative level',
  micReady:'Choose the RMC stereo input.',allow:'Find microphones',device:'Microphone',choose:'Select the RMC stereo input',
  micDenied:'Allow microphone access in your browser and system settings.',micMissing:'Connect the RMC USB audio input and try again.',
  startMic:'Start',stopMic:'Stop',stereo:'Choose a two-channel input.',quiet:'Speak or play a broad-spectrum sound.',
  duplicate:'The channels match. Check the selected input and stereo mode.',
  micNote:'0° is broadside and positive angles point toward R. Two microphones cannot distinguish front from back.',
  micSpacing:'L–R spacing',speed:'Speed of sound assumed',delay:'R lead',score:'Correlation peak',sample:'Audio sample rate',
  direction:'Direction',browser:'Open this page in a browser with microphone support.',local:'Local page disconnected. Reopen the example.',
 },
 zh:{
  studio:'RMC Studio',cloud:'雷达点云',vitals:'生理信号',mic:'双麦声源定位',lang:'English',
  connecting:'正在连接 Finnox…',reconnecting:'正在重新连接 Finnox…',access:'请检查 MQTT 应用权限和服务连接。',
  rf:'缺少有效射频设置，请在 Finnox 重新读取雷达 ACTIVE。',live:'实时',wait_iq:'正在等待已核验的雷达数据。',
  wait_result:'正在等待推理结果，请在 Finnox 检查服务状态。',stale:'结果已过期，请在 Finnox 检查服务连接。',
  quality:'信号质量不足。',axes:'阵列 X 为横轴，Z 为前向，颜色表示阵列 Y。坐标为名义估计。',
  receive:'射频参数',rfSource:'来源',active:'设备 ACTIVE 读回',digest:'配置 SHA-256',spacing:'天线几何中心距',
  centre:'扫频中点',start:'起始频率',band:'扫频带宽',rate:'ADC 采样率',slope:'调频斜率',frame:'帧率',
  phase:'雷达相位波形（rad）',phaseNote:'对单个距离格的 RX0/TX0 相位展开。心率和呼吸率由推理服务提供。',
  phaseRange:'距离格',rates:'远程速率趋势',heart:'心率',breathing:'呼吸率',confidence:'心率置信度',
  noWave:'等待连续雷达回波。',noRates:'等待有效估计。',noPoints:'等待反射峰。',
  ranges:'反射峰',coordinates:'名义 X / Y / Z',noDirection:'方向未能解算',power:'相对幅度',
  micReady:'请选择 RMC 双声道输入。',allow:'查找麦克风',device:'麦克风',choose:'选择 RMC 双声道输入',
  micDenied:'请在浏览器和系统设置允许麦克风访问。',micMissing:'请连接 RMC USB 音频输入并重试。',
  startMic:'开始',stopMic:'停止',stereo:'请选择双声道输入。',quiet:'请发声或播放宽带声音。',
  duplicate:'左右声道相同，请检查所选设备及双声道设置。',
  micNote:'0° 为阵列正侧向，正角指向右麦。双麦无法区分前后。',
  micSpacing:'左右麦间距',speed:'估算采用的声速',delay:'右麦领先时间',score:'相关峰值',sample:'音频采样率',
  direction:'方位',browser:'请使用支持麦克风访问的浏览器。',local:'本地页面已断开，请重新打开示例。',
 },
};
const el=id=>document.getElementById(id);
const content=el('content');
let language='en', mode, activeMode='cloud', last;
const t=key=>words[language][key]??key;
const selectedMode=()=>mode==='studio'?activeMode:mode;
function node(tag, text, parent, css) {
 const item=document.createElement(tag);
 if(text!==undefined)item.textContent=text;
 if(css)item.className=css;
 parent?.append(item);
 return item;
}
function section(title, showTitle=true) {
 const panel=node('section',undefined,content);
 panel.dataset.label=t(title);
 if(showTitle)node('h2',t(title),panel);
 return panel;
}
function list(panel, rows, css) {
 const dl=node('dl',undefined,panel,css);
 for(const [key,value] of rows) {
  const row=node('div',undefined,dl);
  node('dt',t(key),row);
  node('dd',value??'—',row,key==='digest'?'digest':undefined);
 }
 return dl;
}
function fixed(value,n,unit=''){return Number.isFinite(value)?value.toFixed(n)+unit:'—';}
function status(state) {
 const output=el('state');
 output.textContent=t(state);
 output.dataset.tone=state==='live'?'green':state==='connecting'||state==='micReady'?'blue':'amber';
}
function canvas(panel) {
 const view=node('canvas',undefined,panel);
 view.role='img';
 view.ariaLabel=panel.dataset.label;
 view.width=900;view.height=285;
 return view.getContext('2d');
}
const colours=['#36b6ff','#51f4a6'];
function graph(panel, series, labels, isTime=false) {
 const ctx=canvas(panel), x0=65,x1=875,y0=18,y1=250;
 ctx.font='14px system-ui';ctx.fillStyle='#e2effa';ctx.strokeStyle='#485675';
 const points=series.flatMap(row=>row.values.filter(p=>p[1]!==null));
 if(!points.length)return;
 const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);
 const [horizontal,vertical]=isTime
  ? [axis(Math.min(...xs),Math.max(...xs),.2),axis(Math.min(...ys),Math.max(...ys),.2)]
  : cloudAxes(points);
 const x=v=>x0+(v-horizontal.lower)/(horizontal.upper-horizontal.lower)*(x1-x0);
 const y=v=>y1-(v-vertical.lower)/(vertical.upper-vertical.lower)*(y1-y0);
 for(const tick of horizontal.ticks)
  ctx.fillText(tick.toFixed(horizontal.decimals)+(isTime?' s':' m'),x(tick)-24,272);
 for(const tick of vertical.ticks){
  ctx.fillText(tick.toFixed(vertical.decimals)+(isTime?'':' m'),8,y(tick)+4);
  ctx.beginPath();ctx.moveTo(x0,y(tick));ctx.lineTo(x1,y(tick));ctx.stroke();
 }
 series.forEach(({values},i)=>{
  ctx.strokeStyle=colours[i];ctx.fillStyle=colours[i];ctx.lineWidth=2;
  if(labels[i])ctx.fillText(labels[i],x1-180,40+i*23);
  ctx.beginPath();let start=true;
  for(const [s,value,z] of values){
   if(value===null){start=true;continue;}
   if(z!==undefined){
    ctx.fillStyle=z>=0?'#36b6ff':'#51f4a6';
    const radius=4+Math.min(5,Math.abs(z)*2);
    ctx.fillRect(x(s)-radius,y(value)-radius,2*radius,2*radius);
   } else if(start){
    ctx.fillRect(x(s)-2,y(value)-2,4,4);ctx.moveTo(x(s),y(value));start=false;
   } else ctx.lineTo(x(s),y(value));
  }
  ctx.stroke();
 });
}

function radarData(data) {
 status(data.states?.[selectedMode()]??data.state);
 content.replaceChildren();
 if(selectedMode()==='cloud'){
  const panel=section('cloud',false);
  const points=data.points.filter(point=>point.xyz_m!==null);
  if(points.length){
   graph(panel,[{values:points.map(({xyz_m:[x,y,z]})=>[x,z,y])}],[]);
   node('p',t('axes'),panel);
  }else node('p',t('noPoints'),panel,'placeholder');
  if(data.points.length){
   const peaks=section('ranges');
   for(const point of data.points)list(peaks,[['phaseRange',fixed(point.range_m,2,' m')],
    ['coordinates',point.xyz_m?.map(x=>fixed(x,2,' m')).join(' / ')??t('noDirection')],
    ['power',fixed(point.level_db,1,' dB')]]);
  }
 }else{
  const phase=section('phase');
  if(data.phase.length>1)graph(phase,[{values:data.phase}],[],true);
  else node('p',t('noWave'),phase,'placeholder');
  node('p',t('phaseNote'),phase);
  if(data.phase_range!==null)list(phase,[['phaseRange',fixed(data.phase_range,2,' m')]]);
  const trends=section('rates'), h=data.metrics.heart_rate, r=data.metrics.respiratory_rate;
  list(trends,[['heart',fixed(h?.value,1,' bpm')],['breathing',fixed(r?.value,1,' breaths/min')],
   ['confidence',confidencePercent(h?.confidence)]],'readings');
  if(hasRateSamples(data.rates))graph(trends,[
   {values:data.rates.map(([s,h])=>[s,h])},{values:data.rates.map(([s,_,r])=>[s,r])}],
   [t('heart'),t('breathing')],true);
  else node('p',t('noRates'),trends,'placeholder');
 }
 const p=data.profile;
 const panel=section('receive');
 const rows=[['spacing',`TX X ${fixed(data.geometry[0],4,' mm')} · RX Y ${fixed(data.geometry[1],4,' mm')}`]];
 if(p)rows.push(['rfSource',t('active')],['start',fixed(p.start_hz/1e9,6,' GHz')],
  ['band',fixed(p.bandwidth_hz/1e6,3,' MHz')],['centre',fixed((p.start_hz+p.bandwidth_hz/2)/1e9,3,' GHz')],
  ['rate',fixed(p.sample_hz/1e6,4,' MS/s')],['slope',fixed(p.slope_hz_s/1e12,3,' MHz/µs')],
  ['frame',fixed(p.frame_hz,2,' Hz')],['digest',p.digest]);
 else node('p',t('rf'),panel,'placeholder');
 list(panel,rows);
}

let micState='micReady', devices=[], selected='', input, context, worklet, readout, micBusy=false, lastAudio=0, controls;
function micPage() {
 content.replaceChildren();
 const panel=section('mic',false), bar=node('div',undefined,panel,'controls');
 const allow=node('button',t('allow'),bar), label=node('label',t('device')+' ',bar);
 const picker=node('select',undefined,label);
 node('option',t('choose'),picker).value='';
 for(const {label,deviceId} of devices)node('option',label,picker).value=deviceId;
 picker.value=selected;
 picker.onchange=()=>{selected=picker.value;syncMicControls();};
 const start=node('button',t('startMic'),bar,'primary'),stop=node('button',t('stopMic'),bar);
 allow.onclick=()=>microphones();start.onclick=()=>microphones(true);stop.onclick=()=>stopMic();
 controls={allow,start,stop,picker};
 readout=node('div',undefined,panel);
 node('p',t('micNote'),panel);
 list(panel,[['micSpacing',fixed(SPACING_M*1000,0,' mm')],['speed',fixed(SOUND_M_S,0,' m/s')]]);
 syncMicControls();
 renderDirection();
}
function syncMicControls(){
 const {allow,start,stop,picker}=controls;
 allow.disabled=picker.disabled=micBusy||Boolean(input);
 start.disabled=micBusy||Boolean(input)||!selected;stop.disabled=micBusy||!input;
 for(const button of el('features').querySelectorAll('button'))button.disabled=micBusy;
}
let sample;
function renderDirection(){
 status(micState);
 readout.replaceChildren();
  list(readout,[['direction',metricNumber(sample?.degrees,1,'°')],
  ['delay',metricNumber(sample?.delayUs,1,' µs')],
  ['score',metricNumber(sample?.score,2)],
  ['sample',metricNumber(context?.sampleRate,0,' Hz')]],'readings');
}
async function stopMic() {
 worklet?.disconnect();worklet=null;
 input?.getTracks().forEach(track=>track.stop());input=null;
 await context?.close();context=null;sample=null;micState='micReady';
 syncMicControls();renderDirection();
}
async function microphones(start=false) {
 if(!navigator.mediaDevices?.getUserMedia){micState='browser';renderDirection();return;}
 micBusy=true;syncMicControls();
 try{
  const options={channelCount:{ideal:2},echoCancellation:false,noiseSuppression:false,autoGainControl:false};
  if(start){
   options.channelCount={exact:2};
   options.deviceId={exact:selected};
   input=await navigator.mediaDevices.getUserMedia({audio:options,video:false});
   const track=input.getAudioTracks()[0];
   if(track.getSettings().channelCount!==2){await stopMic();micState='stereo';return;}
   context=new AudioContext();
   await context.audioWorklet.addModule('/stereo-worklet.mjs');
   worklet=new AudioWorkletNode(context,'stereo-input',{channelCountMode:'max',numberOfOutputs:0});
   context.createMediaStreamSource(input).connect(worklet);
   worklet.port.onmessage=event=>{
    if(!context)return;
    lastAudio=performance.now();
    sample=event.data?direction(...event.data,context.sampleRate):null;
    micState=sample?.state??'stereo';
    renderDirection();
   };
   track.onended=async()=>{await stopMic();micState='micMissing';renderDirection();};
   lastAudio=performance.now();
   await context.resume();
   micState='quiet';
  }else{
   const permission=await navigator.mediaDevices.getUserMedia({audio:options,video:false});
   try{devices=(await navigator.mediaDevices.enumerateDevices()).filter(d=>d.kind==='audioinput'&&d.deviceId&&d.label);}
   finally{permission.getTracks().forEach(track=>track.stop());}
   selected=devices.some(d=>d.deviceId===selected)?selected:'';
   micState=devices.length?'micReady':'micMissing';
   micPage();
  }
 }catch(error){
  if(input)await stopMic();
  micState=error.name==='NotAllowedError'?'micDenied':error.name==='OverconstrainedError'?'stereo':'micMissing';
 }finally{micBusy=false;syncMicControls();renderDirection();}
}
function languageChanged(){
 document.documentElement.lang=language==='zh'?'zh-CN':'en';
 el('language').textContent=t('lang');el('title').textContent=t(mode);
 document.title=t(mode)+' · RMC Studio';
 renderFeatureNav();
 if(selectedMode()==='mic')micPage();
 else if(last)radarData(last);
}
function renderFeatureNav(){
 const nav=el('features');
 nav.hidden=mode!=='studio';
 nav.replaceChildren();
 if(nav.hidden)return;
 for(const feature of ['cloud','vitals','mic']){
  const button=node('button',t(feature),nav);
  button.type='button';
  button.dataset.feature=feature;
  button.setAttribute('aria-pressed',String(activeMode===feature));
  button.onclick=async()=>{
   if(activeMode===feature||micBusy)return;
   if(activeMode==='mic')await stopMic();
   activeMode=feature;
   renderFeatureNav();
   if(activeMode==='mic')micPage();
   else if(last)radarData(last);
  };
 }
}
async function read() {
 const reply=await fetch('/data.json',{cache:'no-store',signal:AbortSignal.timeout(2000)});
 if(!reply.ok)throw new Error('local');
 return reply.json();
}
async function radarPoll(){
 try{last=await read();if(!(mode==='studio'&&activeMode==='mic'))radarData(last);}
 catch{if(selectedMode()!=='mic'){status('local');content.replaceChildren();}}
 setTimeout(radarPoll,300);
}
try{
 const initial=await read();mode=initial.mode;language=initial.language;
 if(mode==='studio')activeMode='cloud';
 el('language').onclick=()=>{language=language==='en'?'zh':'en';languageChanged();};
 languageChanged();
 if(mode==='mic'||mode==='studio'){
  setInterval(()=>{if(input&&performance.now()-lastAudio>1000){sample=null;micState='quiet';renderDirection();}},1000);
  addEventListener('pagehide',()=>input?.getTracks().forEach(track=>track.stop()));
 }
 if(selectedMode()!=='mic')await radarPoll();
}catch{status('local');}
