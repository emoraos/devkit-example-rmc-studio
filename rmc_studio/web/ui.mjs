// File version: 0.4.2
import {axis, pointCloudView} from './point-cloud.mjs';
import {azimuth, micPolarView, pathDifferenceMm, TRAIL_SECONDS} from './mic-polar.mjs';
import {
  confidencePercent,
  hasRateSamples,
  metricNumber,
} from './vitals-view.mjs';
import {direction, DirectionWindow, SPACING_M, SOUND_M_S} from '../stereo/direction.mjs';

const MANAGER_NAME='EmoraOS Dev Kit Manager';
const MODULE_NAME='RMC Module';

const words={
 en:{
  studio:'RMC Studio',cloud:'Radar point cloud',vitals:'Physiological signals',mic:'Dual-microphone direction',lang:'中文',
  connecting:`Connecting to ${MANAGER_NAME}…`,reconnecting:`Reconnecting to ${MANAGER_NAME}…`,access:'Check the MQTT app permissions and broker connection.',
  rf:`RF settings unavailable. Read ACTIVE for the ${MODULE_NAME} in ${MANAGER_NAME}.`,live:'Live',wait_iq:'Waiting for verified radar data.',
  wait_result:`Waiting for inference results. Check the service in ${MANAGER_NAME}.`,stale:`Results expired. Check the service connection in ${MANAGER_NAME}.`,
  quality:'No reliable delay. Try speech or a short broadband sound closer to the array.',
  axes:'Body coordinates: +X forward · +Y left · +Z up',orbit:'Drag to orbit · Shift-drag to pan · Scroll to zoom',resetView:'Reset view',
  receive:'RF parameters',rfSource:'Source',active:'Device ACTIVE readback',digest:'Configuration SHA-256',spacing:'Antenna centre spacing',
  centre:'Sweep midpoint',start:'Start frequency',band:'Sweep bandwidth',rate:'ADC rate',slope:'Chirp slope',frame:'Frame rate',
  phase:'Radar phase waveform (rad)',phaseNote:'Unwrapped RX0/TX0 phase at one range bin. The service supplies rate estimates.',
  phaseRange:'Range bin',rates:'Remote rate trends',heart:'Heart rate',breathing:'Breathing rate',confidence:'Heart-rate confidence',
  noWave:'Waiting for a continuous radar echo.',noRates:'Waiting for valid estimates.',noPoints:'Waiting for reflector peaks.',
  ranges:'Reflector peaks',coordinates:'Body X / Y / Z',noDirection:'Direction unresolved',power:'Relative level',
  micReady:`Choose the ${MODULE_NAME} stereo input.`,allow:'Find microphones',device:'Microphone',choose:`Select the ${MODULE_NAME} stereo input`,
  micDenied:'Allow microphone access in your browser and system settings.',micMissing:`Connect the ${MODULE_NAME} by USB and try again.`,
  startMic:'Start',stopMic:'Stop',stereo:'Choose a two-channel input.',quiet:'Speak or play a broad-spectrum sound.',
  micStarting:'Starting the selected microphone…',
  micNoAudio:'No audio frames received. Reconnect or reselect the USB input.',
  micSuspended:'The browser paused audio. Stop and start capture again.',
  micFailed:'Could not start browser audio capture.',micClipped:'The signal is clipping. Lower the input gain or move the source away.',
  channels:'Received channels',
  duplicate:'The channels match. Check the selected input and stereo mode.',
  micActive:'Capturing audio',fade:'Trail duration',low:'Lower confidence',high:'Higher confidence',
  micNote:'0° left (+Y) · 90° forward (+X) · 180° right (−Y). Radius shows the absolute difference in travel distance to the two microphones. Older points are fainter; source range and front/back are unresolved.',
  path:'Acoustic path difference',
  polarLabel:'Direction trail, from 0 degrees left to 180 degrees right',
  micSpacing:'L–R spacing',speed:'Speed of sound assumed',delay:'R lead',score:'Correlation peak',sample:'Audio sample rate',
  direction:'Latest angle',browser:'Open this page in a browser with microphone support.',local:'Local page disconnected. Reopen the example.',
 },
 zh:{
  studio:'RMC Studio',cloud:'雷达点云',vitals:'生理信号',mic:'双麦声源定位',lang:'English',
  connecting:`正在连接 ${MANAGER_NAME}…`,reconnecting:`正在重新连接 ${MANAGER_NAME}…`,access:'请检查 MQTT 应用权限和服务连接。',
  rf:`缺少有效射频设置，请在 ${MANAGER_NAME} 重新读取 ${MODULE_NAME} 的 ACTIVE 配置。`,live:'实时',wait_iq:'正在等待已核验的雷达数据。',
  wait_result:`正在等待推理结果，请在 ${MANAGER_NAME} 检查服务状态。`,stale:`结果已过期，请在 ${MANAGER_NAME} 检查服务连接。`,
  quality:'未得到可靠时差。请在靠近阵列的位置说话或发出短促的宽带声音。',
  axes:'机体坐标：+X 前 · +Y 左 · +Z 上',orbit:'拖动旋转 · Shift + 拖动平移 · 滚动缩放',resetView:'重置视角',
  receive:'射频参数',rfSource:'来源',active:'设备 ACTIVE 读回',digest:'配置 SHA-256',spacing:'天线几何中心距',
  centre:'扫频中点',start:'起始频率',band:'扫频带宽',rate:'ADC 采样率',slope:'调频斜率',frame:'帧率',
  phase:'雷达相位波形（rad）',phaseNote:'对单个距离格的 RX0/TX0 相位展开。心率和呼吸率由推理服务提供。',
  phaseRange:'距离格',rates:'远程速率趋势',heart:'心率',breathing:'呼吸率',confidence:'心率置信度',
  noWave:'等待连续雷达回波。',noRates:'等待有效估计。',noPoints:'等待反射峰。',
  ranges:'反射峰',coordinates:'机体 X / Y / Z',noDirection:'方向未能解算',power:'相对幅度',
  micReady:`请选择 ${MODULE_NAME} 的双声道输入。`,allow:'查找麦克风',device:'麦克风',choose:`选择 ${MODULE_NAME} 的双声道输入`,
  micDenied:'请在浏览器和系统设置允许麦克风访问。',micMissing:`请通过 USB 连接 ${MODULE_NAME} 后重试。`,
  startMic:'开始',stopMic:'停止',stereo:'请选择双声道输入。',quiet:'请发声或播放宽带声音。',
  micStarting:'正在启动所选麦克风…',
  micNoAudio:'未收到音频帧，请重新插入或选择 USB 输入。',
  micSuspended:'浏览器已暂停音频，请停止后重新开始。',
  micFailed:'浏览器无法启动音频采集。',micClipped:'音频已削波，请调低输入增益或将声源移远。',
  channels:'收到的声道数',
  duplicate:'左右声道相同，请检查所选设备及双声道设置。',
  micActive:'正在采集音频',fade:'轨迹保留',low:'低置信度',high:'高置信度',
  micNote:'0° 左（+Y）· 90° 前（+X）· 180° 右（−Y）。半径为两路声程差的绝对值，旧点逐渐变淡。双麦无法确定声源距离或区分前后。',
  path:'两路声程差',
  polarLabel:'声源方位轨迹，从左侧 0 度到右侧 180 度',
  micSpacing:'左右麦间距',speed:'估算采用的声速',delay:'右麦领先时间',score:'相关峰值',sample:'音频采样率',
  direction:'最近方位',browser:'请使用支持麦克风访问的浏览器。',local:'本地页面已断开，请重新打开示例。',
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
function section(title, showTitle=true, parent=content) {
 const panel=node('section',undefined,parent);
 panel.dataset.label=t(title);
 if(showTitle)node('h2',t(title),panel);
 return panel;
}
function setText(element,text) {
 if(element.textContent!==text)element.textContent=text;
}

function createList(panel,keys,css) {
 const root=node('dl',undefined,panel,css);
 const cells=keys.map(key=>{
  const row=node('div',undefined,root);
  return {key,row,label:node('dt',undefined,row),
   value:node('dd',undefined,row,key==='digest'?'digest':undefined)};
 });
 return {root,cells};
}

function fillList(list,values) {
 list.cells.forEach(({key,row,label,value},i)=>{
  row.hidden=i>=values.length;
  if(row.hidden)return;
  setText(label,t(key));
  setText(value,values[i]??'—');
 });
}

function list(panel,rows,css) {
 const view=createList(panel,rows.map(([key])=>key),css);
 fillList(view,rows.map(([,value])=>value));
 return view.root;
}
function fixed(value,n,unit=''){return Number.isFinite(value)?value.toFixed(n)+unit:'—';}
function status(state) {
 // The status output is a live region and radar data is re-rendered every
 // 300 ms; replace its text only when it changes to avoid repeated announcements.
 const output=el('state'), text=t(state);
 if(output.textContent!==text)output.textContent=text;
 const tone=selectedMode()==='mic'||state==='connecting'?'blue':state==='live'?'green':'amber';
 if(output.dataset.tone!==tone)output.dataset.tone=tone;
}
function canvas(panel) {
 const view=node('canvas',undefined,panel);
 view.role='img';
 view.ariaLabel=panel.dataset.label;
 view.width=900;view.height=285;
 return view.getContext('2d');
}
const colours=['#36b6ff','#51f4a6'];
function graph(panel, series, labels) {
 const ctx=canvas(panel), x0=65,x1=875,y0=18,y1=250;
 ctx.font='14px system-ui';ctx.fillStyle='#e2effa';ctx.strokeStyle='#485675';
 const points=series.flatMap(row=>row.values.filter(p=>p[1]!==null));
 if(!points.length)return;
 const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);
 const horizontal=axis(Math.min(...xs),Math.max(...xs),.2);
 const vertical=axis(Math.min(...ys),Math.max(...ys),.2);
 const x=v=>x0+(v-horizontal.lower)/(horizontal.upper-horizontal.lower)*(x1-x0);
 const y=v=>y1-(v-vertical.lower)/(vertical.upper-vertical.lower)*(y1-y0);
 for(const tick of horizontal.ticks)
  ctx.fillText(tick.toFixed(horizontal.decimals)+' s',x(tick)-24,272);
 for(const tick of vertical.ticks){
  ctx.fillText(tick.toFixed(vertical.decimals),8,y(tick)+4);
  ctx.beginPath();ctx.moveTo(x0,y(tick));ctx.lineTo(x1,y(tick));ctx.stroke();
 }
 series.forEach(({values},i)=>{
  ctx.strokeStyle=colours[i];ctx.fillStyle=colours[i];ctx.lineWidth=2;
  if(labels[i])ctx.fillText(labels[i],x1-180,40+i*23);
  ctx.beginPath();let start=true;
  for(const [s,value] of values){
   if(value===null){start=true;continue;}
   if(start){
    ctx.fillRect(x(s)-2,y(value)-2,4,4);ctx.moveTo(x(s),y(value));start=false;
   } else ctx.lineTo(x(s),y(value));
  }
  ctx.stroke();
 });
}

const rfKeys=['spacing','rfSource','start','band','centre','rate','slope','frame','digest'];
function rfValues(data) {
 const geometry=data?.geometry??[], p=data?.profile;
 const spacing=`TX +Y ${fixed(geometry[0],4,' mm')} · RX +Z ${fixed(geometry[1],4,' mm')}`;
 if(!p)return [spacing];
 return [spacing,t('active'),fixed(p.start_hz/1e9,6,' GHz'),fixed(p.bandwidth_hz/1e6,3,' MHz'),
  fixed((p.start_hz+p.bandwidth_hz/2)/1e9,3,' GHz'),fixed(p.sample_hz/1e6,4,' MS/s'),
  fixed(p.slope_hz_s/1e12,3,' MHz/µs'),fixed(p.frame_hz,2,' Hz'),p.digest];
}

let cloudPage;
function createCloudPage() {
 const root=document.createElement('div');
 const panel=node('section',undefined,root,'cloud-panel');
 const toolbar=node('div',undefined,panel,'cloud-toolbar');
 const title=node('p',undefined,toolbar);
 const reset=node('button',undefined,toolbar);
 reset.type='button';
 const viewport=node('div',undefined,panel,'cloud-view');
 const canvas=node('canvas',undefined,viewport,'cloud-canvas');
 canvas.tabIndex=0;
 const empty=node('p',undefined,viewport,'cloud-empty');
 const view=pointCloudView(canvas);
 reset.onclick=view.reset;

 const details=node('div',undefined,root,'cloud-details');
 const peaks=section('ranges',false,details);
 const peaksTitle=node('h2',undefined,peaks);
 const rfPanel=section('receive',false,details);
 const rfTitle=node('h2',undefined,rfPanel);
 const rf=createList(rfPanel,rfKeys);
 const missingRF=node('p',undefined,rfPanel,'placeholder');
 return {root,title,reset,canvas,empty,view,details,peaks,peaksTitle,rfTitle,rf,missingRF,peakRows:[]};
}

function showCloud(data) {
 cloudPage ??= createCloudPage();
 const {root,title,reset,canvas,empty,view,details,peaks,peaksTitle,rfTitle,rf,missingRF,peakRows}=cloudPage;
 if(root.parentNode!==content)content.replaceChildren(root);

 // Keep enough document height for the reader's current position if echoes
 // disappear or receive settings expire. Let the details shrink at the top.
 details.style.minHeight=window.scrollY>0?`${details.getBoundingClientRect().height}px`:'';
 const points=data?.points??[];
 setText(title,t('axes')+' · '+t('orbit'));
 setText(reset,t('resetView'));
 if(canvas.getAttribute('aria-label')!==t('axes'))canvas.setAttribute('aria-label',t('axes'));
 setText(empty,t('noPoints'));
 empty.hidden=points.some(point=>point.xyz_m!==null);

 setText(peaksTitle,t('ranges'));
 peaks.hidden=!points.length;
 while(peakRows.length<points.length)peakRows.push(createList(peaks,['phaseRange','coordinates','power']));
 peakRows.forEach((row,index)=>{
  const point=points[index];
  row.root.hidden=!point;
  if(point)fillList(row,[fixed(point.range_m,2,' m'),
   point.xyz_m?.map(x=>fixed(x,2,' m')).join(' / ')??t('noDirection'),fixed(point.level_db,1,' dB')]);
 });

 setText(rfTitle,t('receive'));
 fillList(rf,rfValues(data));
 setText(missingRF,t('rf'));
 missingRF.hidden=Boolean(data?.profile);
 // Canvas drawing reads geometry. Run it after the lower content is ready.
 view.update(points);
}

function radarData(data) {
 status(data.states?.[selectedMode()]??data.state);
 if(selectedMode()==='cloud'){
  showCloud(data);
  return;
 }
 content.replaceChildren();
 const phase=section('phase');
 if(data.phase.length>1)graph(phase,[{values:data.phase}],[]);
 else node('p',t('noWave'),phase,'placeholder');
 node('p',t('phaseNote'),phase);
 if(data.phase_range!==null)list(phase,[['phaseRange',fixed(data.phase_range,2,' m')]]);
 const trends=section('rates'), h=data.metrics.heart_rate, r=data.metrics.respiratory_rate;
 list(trends,[['heart',fixed(h?.value,1,' bpm')],['breathing',fixed(r?.value,1,' breaths/min')],
  ['confidence',confidencePercent(h?.confidence)]],'readings');
 if(hasRateSamples(data.rates))graph(trends,[
  {values:data.rates.map(([s,h])=>[s,h])},{values:data.rates.map(([s,_,r])=>[s,r])}],
  [t('heart'),t('breathing')]);
 else node('p',t('noRates'),trends,'placeholder');
 const panel=section('receive');
 const values=rfValues(data);
 list(panel,values.map((value,index)=>[rfKeys[index],value]));
 if(!data.profile)node('p',t('rf'),panel,'placeholder');
}

let micState='micReady', devices=[], selected='', input, context, source, worklet, silent, micBusy=false, lastAudio=0, controls;
let polar, diagnostic, readings, receivedChannels, expiry;
let fadeSeconds=TRAIL_SECONDS.initial;
const directions=[];
const directionWindow=new DirectionWindow();
const SIGNAL_HOLD_MS=850;
let signalCandidate, signalSince, signalNotice;
function micPage() {
 disposePolar();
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
 const plot=node('div',undefined,panel,'mic-plot');
 const dial=node('canvas',undefined,plot,'mic-polar');
 dial.setAttribute('role','img');
 dial.setAttribute('aria-label',t('polarLabel'));
 polar=micPolarView(dial,directions,fadeSeconds);
 const footer=node('div',undefined,plot,'mic-plot-footer');
 const legend=node('div',undefined,footer,'mic-legend');
 node('span',t('low'),legend);
 node('span',undefined,legend,'mic-gradient');
 node('span',t('high'),legend);
 const fadeControl=node('label',undefined,footer,'mic-fade-control');
 node('span',t('fade'),fadeControl);
 const slider=node('input',undefined,fadeControl);
 Object.assign(slider,{type:'range',min:TRAIL_SECONDS.min,max:TRAIL_SECONDS.max,step:1,value:fadeSeconds});
 const duration=node('output',fixed(fadeSeconds,0,' s'),fadeControl);
 slider.oninput=()=>{
  fadeSeconds=slider.valueAsNumber;
  duration.value=fixed(fadeSeconds,0,' s');
  slider.setAttribute('aria-valuetext',duration.value);
  polar.setDuration(fadeSeconds);
  renderDirection();
 };
 slider.setAttribute('aria-label',t('fade'));
 slider.setAttribute('aria-valuetext',duration.value);
 node('p',t('micNote'),panel);
 readings=[...list(panel,[['direction'],['path'],['delay'],['score'],['sample'],['channels']],'readings mic-readout').querySelectorAll('dd')];
 diagnostic=node('p',undefined,panel,'mic-diagnostic');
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
function disposePolar() {
 polar?.dispose();
 polar=undefined;
 clearTimeout(expiry);
}

function noteSignal(state, now) {
 if(state!==signalCandidate){
  signalCandidate=state;
  signalSince=now;
 }else if(now-signalSince>=SIGNAL_HOLD_MS){
  signalNotice=state==='live'?undefined:state;
 }
}

function renderDirection(){
 status(input&&micState!=='micStarting'?'micActive':micState);
 const notice=micState==='micActive'?signalNotice:input&&micState!=='micStarting'?micState:undefined;
 const message=notice?t(notice):'';
 if(diagnostic.textContent!==message)diagnostic.textContent=message;
 clearTimeout(expiry);
 const latest=directions.at(-1);
 const remaining=latest?latest.time+fadeSeconds*1000-performance.now():0;
 const estimate=remaining>0?latest:null;
 const values=[
  metricNumber(estimate?azimuth(estimate.degrees):null,1,'°'),
  metricNumber(estimate?pathDifferenceMm(estimate.delayUs):null,1,' mm'),
  metricNumber(estimate?.delayUs,1,' µs'),
  metricNumber(estimate?.score,2),
  metricNumber(context?.sampleRate,0,' Hz'),
  metricNumber(receivedChannels,0),
 ];
 readings.forEach((reading,index)=>{
  if(reading.textContent!==values[index])reading.textContent=values[index];
 });
 if(remaining>0)expiry=setTimeout(renderDirection,Math.ceil(remaining));
}

function releaseMic() {
 const previousContext=context;
 context=null;
 if(worklet)worklet.port.onmessage=null;
 source?.disconnect();worklet?.disconnect();silent?.disconnect();
 source=worklet=silent=null;
 input?.getTracks().forEach(track=>{track.onended=null;track.stop();});
 input=null;
 receivedChannels=signalCandidate=signalNotice=undefined;
 directionWindow.clear();
 if(previousContext&&previousContext.state!=='closed')return previousContext.close().catch(()=>{});
}

async function stopMic() {
 await releaseMic();
 micState='micReady';
 syncMicControls();renderDirection();
}

async function startCapture(options) {
 if(!globalThis.AudioContext||!globalThis.AudioWorkletNode){
  micState='browser';return;
 }
 const current=new AudioContext();
 context=current;
 // Request playback while the click gesture is still active. A suspended
 // context is reported by the watchdog if the browser does not start it.
 current.resume().catch(()=>{});
 if(!current.audioWorklet){
  await releaseMic();
  micState='browser';return;
 }
 options.deviceId={exact:selected};
 const capture=channelCount=>navigator.mediaDevices.getUserMedia({
  audio:{...options,channelCount},video:false,
 });
 let stream;
 try{
  stream=await capture({exact:2});
 }catch(error){
  if(error.name!=='OverconstrainedError'||(error.constraint&&error.constraint!=='channelCount'))throw error;
  stream=await capture({ideal:2});
 }
 if(context!==current){
  stream.getTracks().forEach(track=>track.stop());
  return;
 }
 input=stream;
 const track=stream.getAudioTracks()[0];
 if(!track)throw new Error('No audio track');
 const reportedChannels=track.getSettings().channelCount;
 if(Number.isInteger(reportedChannels)&&reportedChannels!==2){
  await releaseMic();
  receivedChannels=reportedChannels;
  micState='stereo';return;
 }
 await current.audioWorklet.addModule('/stereo-worklet.mjs');
 if(context!==current)return;

 worklet=new AudioWorkletNode(current,'stereo-input',{
  channelCountMode:'max',channelInterpretation:'discrete',outputChannelCount:[1],
 });
 source=current.createMediaStreamSource(stream);
 silent=current.createGain();
 silent.gain.value=0;
 worklet.port.onmessage=({data})=>{
  if(context!==current)return;
  lastAudio=performance.now();
  receivedChannels=data.channels;
  const estimate=data.channels===2?direction(data.left,data.right,current.sampleRate):null;
  const state=estimate?.state??(data.channels?'stereo':'micNoAudio');
  noteSignal(state,lastAudio);
  const filtered=directionWindow.update(estimate??{state},lastAudio);
  if(filtered){
   while(directions.length&&lastAudio-directions[0].time>=TRAIL_SECONDS.max*1000)directions.shift();
   directions.push({...filtered,time:lastAudio});
   polar.refresh();
  }
  micState='micActive';
  renderDirection();
 };
 worklet.onprocessorerror=()=>{
  if(context!==current)return;
  releaseMic();
  micState='micFailed';syncMicControls();renderDirection();
 };
 // Keep the graph connected to the playback clock without playing the input.
 source.connect(worklet).connect(silent).connect(current.destination);
 track.onended=async()=>{
  if(context!==current)return;
  await stopMic();micState='micMissing';renderDirection();
 };
 lastAudio=performance.now();
 current.resume().catch(()=>{});
}

async function microphones(start=false) {
 if(!navigator.mediaDevices?.getUserMedia){micState='browser';renderDirection();return;}
 micBusy=true;syncMicControls();
 if(start){
  directions.length=0;
  polar.refresh();
  micState='micStarting';
  renderDirection();
 }
 try{
  const options={echoCancellation:false,noiseSuppression:false,autoGainControl:false};
  if(start)await startCapture(options);
  else{
   const permission=await navigator.mediaDevices.getUserMedia({audio:options,video:false});
   try{devices=(await navigator.mediaDevices.enumerateDevices()).filter(d=>d.kind==='audioinput'&&d.deviceId&&d.label);}
   finally{permission.getTracks().forEach(track=>track.stop());}
   selected=devices.some(d=>d.deviceId===selected)?selected:'';
   micState=devices.length?'micReady':'micMissing';
   micPage();
  }
 }catch(error){
  await releaseMic();
  if(error.name==='NotAllowedError')micState='micDenied';
  else if(error.name==='NotFoundError'||error.constraint==='deviceId')micState='micMissing';
  else micState='micFailed';
 }finally{micBusy=false;syncMicControls();renderDirection();}
}
function languageChanged(){
 document.documentElement.lang=language==='zh'?'zh-CN':'en';
 el('language').textContent=t('lang');el('title').textContent=t(mode);
 // The toggle shows the other language's name; mark it so screen readers use that voice.
 el('language').lang=language==='en'?'zh-CN':'en';
 document.title=t(mode)+' · RMC Studio';
 renderFeatureNav();
 if(selectedMode()==='mic')micPage();
 else if(last)radarData(last);
 else if(selectedMode()==='cloud')showCloud(null);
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
   if(activeMode==='mic'){
    await stopMic();
    disposePolar();
   }
   activeMode=feature;
   renderFeatureNav();
   if(activeMode==='mic')micPage();
   else if(last)radarData(last);
   else if(activeMode==='cloud')showCloud(null);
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
 catch{
  last=undefined;
  if(selectedMode()==='cloud')showCloud(null);
  else if(selectedMode()!=='mic')content.replaceChildren();
  if(selectedMode()!=='mic')status('local');
 }
 setTimeout(radarPoll,selectedMode()==='cloud'?150:300);
}
try{
 const initial=await read();mode=initial.mode;language=initial.language;
 if(mode==='studio')activeMode='cloud';
 el('language').onclick=()=>{language=language==='en'?'zh':'en';languageChanged();};
 languageChanged();
 if(mode==='mic'||mode==='studio'){
  setInterval(()=>{
   if(!input||micBusy||performance.now()-lastAudio<=1000)return;
   receivedChannels=undefined;
   micState=context.state==='running'?'micNoAudio':'micSuspended';
   renderDirection();
  },500);
  addEventListener('pagehide',()=>{releaseMic();});
 }
 if(selectedMode()!=='mic')await radarPoll();
}catch{status('local');}
