// File version: 0.5.7
import {createLinkPanel} from './link-health.mjs';

export function metricNumber(value, digits, unit = '') {
  return Number.isFinite(value) ? value.toFixed(digits) + unit : '—';
}

export function confidencePercent(value) {
  return Number.isFinite(value) && value >= 0 && value <= 1
    ? Math.round(value * 100) + '%'
    : '—';
}

export function hasRateSamples(rows) {
  return rows.some((row) => row.slice(1).some((value) => value !== null));
}

const WINDOW = 20;
export const WAVE_PLAYOUT_SECONDS = 1.55;

export function displayTime(deviceClockAnchor, nowMs){
 return deviceClockAnchor+nowMs/1000-WAVE_PLAYOUT_SECONDS;
}

export function* displayedSamples(rows,end){
 for(const point of rows){
  if(point[0] > end)break;
  if(point[0] >= end-WINDOW-.5)yield point;
 }
}
const CHANNELS = [
 {id:'respiration', rate:'respiratory_rate', colour:'#51f4a6'},
 {id:'heartbeat', rate:'heart_rate', colour:'#ff6a6a'},
];
const LABELS = {
 zh: {respiration:'呼吸波形',heartbeat:'心搏波形',service:'推理服务',unit:'次/分',rateConfidence:'最新速率置信度',waveConfidence:'图中样点置信度',
  unavailable:'未提供',amplitude:'归一化振幅',seconds:'秒',waiting:'服务暂未提供此波形',
  rateTitle:{respiration:'呼吸率趋势',heartbeat:'心率趋势'},rateUnit:'速率 · 次/分',
  rateWaiting:'等待服务提供带设备时标的有效速率',
  bufferLabel:seconds=>'绘图缓冲 '+seconds+' 秒 · 样点与设备时标保持原样',
  rateFooter:'最近 20 秒 · WS v3 速率按所引用帧的实际设备时标绘制。',
  phaseDetails:'原始相位计算信息',phase:'原始雷达相位',phaseUnit:'相位 · rad',
  phaseSource:'本机 IQ · 首路 RX、首个 chirp 的解缠相位',phaseWaiting:'等待有效雷达相位',rangeBin:'距离格',
  rateReport:{estimated:'谱峰与自相关复核',weak_periodicity:'周期性不足，速率暂不可用',
   respiration_overlap:'与呼吸谐波重叠，心搏速率暂不可用'},
  echo:(distance,count)=>'目标回波 '+distance+' m · 同一 chirp '+count+' 路接收',
  local:'本地传统对照',localEstimate:'本地频率估计',displacement:'位移 · mm',
  points:n=>n+' 个样点',
  waveReport:{waiting_result:'等待推理结果',extension_absent:'当前结果未携带波形扩展',missing_track:'该路缺测',
   invalid_samples:'波形格式或时标校验失败',no_new_samples:'尚无新样点',receiving:'服务波形已到达',stale:'等待新样点'},
  comparisonReport:{manager_unsupported:'当前 Manager 未提供传统对照校准接口',waiting_calibration:'等待 Manager 核准本次 ACTIVE 校准',collecting:'已核准本次 ACTIVE 校准，正在收集连续帧',
   available:'本次 ACTIVE 校准已核准 · 从连续 IQ 计算',no_echo:'已核准校准 · 当前窗口无可用分量',
   stale:'本地 IQ 暂停',stopped:'采集已停止'} },
 en: {respiration:'Respiration waveform',heartbeat:'Heartbeat waveform',service:'Inference service',unit:'/min',
  rateConfidence:'Latest rate confidence',waveConfidence:'Plotted sample confidence',unavailable:'Unavailable',amplitude:'Normalized amplitude',seconds:'s',
  waiting:'The service has not provided this waveform',
  rateTitle:{respiration:'Respiratory-rate trend',heartbeat:'Heart-rate trend'},rateUnit:'Rate · /min',
  rateWaiting:'Waiting for a valid rate with device timing',
  bufferLabel:seconds=>'Display buffer '+seconds+' s · Original samples and device timing',
  rateFooter:'Last 20 s · WS v3 rates use the timestamps of their referenced device frames.',
  phaseDetails:'Raw phase diagnostics',phase:'Raw radar phase',phaseUnit:'Phase · rad',
  phaseSource:'Local IQ · First RX and first chirp, unwrapped phase',phaseWaiting:'Waiting for a usable radar echo',rangeBin:'Range bin',
  rateReport:{estimated:'Spectral peak confirmed by autocorrelation',weak_periodicity:'Insufficient periodicity for a rate',
   respiration_overlap:'Cardiac rate unavailable where it overlaps a breathing harmonic'},
  echo:(distance,count)=>'Target echo '+distance+' m · '+count+' RX in the same chirp',
  local:'Local comparison',localEstimate:'Local rate estimate',displacement:'Displacement · mm',
  points:n=>n+' samples',
  waveReport:{waiting_result:'Waiting for inference',extension_absent:'This result carries no waveform extension',
   missing_track:'Channel missing',invalid_samples:'Invalid waveform format or timing',no_new_samples:'No new samples',
   receiving:'Service waveform received',stale:'Waiting for fresh samples'},
  comparisonReport:{manager_unsupported:'This Manager does not supply comparison calibration',waiting_calibration:'Waiting for verified Manager ACTIVE calibration',
   collecting:'ACTIVE calibration verified · Collecting continuous IQ',available:'Verified ACTIVE calibration · Continuous IQ',
   no_echo:'Verified calibration · No usable component',stale:'Local IQ paused',stopped:'Capture stopped'} },
};


function element(parent, tag, className) {
 const n = document.createElement(tag);
 n.className = className;
 parent.append(n);
 return n;
}

function text(node, value) {
 if (node.textContent !== value) node.textContent = value;
}

function tint(confidence) {
 // Colour uses the service's waveform confidence for this window.
 if (!Number.isFinite(confidence) || confidence < 0 || confidence > 1) return 0;
 return 1 + Math.round(confidence * 8);
}

function pen(colour, level) {
 if (!level) return '#a8b6c8';
 const weight = .35 + .65 * (level - 1) / 8;
 const rgb = [1,3,5].map((i,k) => Math.round(
  parseInt(colour.slice(i,i+2),16)*weight + [184,190,201][k]*(1-weight)));
 return 'rgb('+rgb.join(',')+')';
}

export function serviceWave(data, channel) {
 const wave=data.inference_waves?.[channel];
 return {
  current:wave?.current===true,
  confidence:wave?.current===true?wave.confidence??null:null,
  report:wave?.report??'waiting_result',
  points:Array.isArray(wave?.points)?wave.points:[],
 };
}

function createChart(parent, channel, kind='remote') {
 const phase=kind==='phase', local=kind!=='remote';
 let rateOnly=false, rateConfidence=null;
 const amplitude=labels=>phase?labels.phaseUnit:local?labels.displacement:rateOnly?labels.rateUnit:labels.amplitude;
 const card = element(parent, 'section', 'wave-card');
 const header = element(card, 'div', 'wave-heading');
 const titleGroup = element(header, 'div', 'wave-name');
 const title = element(titleGroup, 'h2', '');
 const subtitle = element(titleGroup, 'small', '');
 const metric = element(header, 'div', 'wave-metric');
 const value = element(metric, 'strong', '');
 const unit = element(metric, 'span', '');
 const score = element(metric, 'small', 'wave-score');
 const report = element(card, 'p', 'wave-source-report');
 const canvas = element(card, 'canvas', 'wave-scope');
 canvas.setAttribute('role','img');
 const ctx = canvas.getContext('2d');
 const pens = Array.from({length:10}, (_,level)=>pen(channel.colour,level));
 let lower, upper, targetLow, targetHigh, width=1, height=1;
 const observer = new ResizeObserver(([entry])=>{
  width = entry.contentRect.width;
  height = entry.contentRect.height;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.max(1,Math.round(width*dpr));
  canvas.height = Math.max(1,Math.round(height*dpr));
  ctx.setTransform(dpr,0,0,dpr,0,0);
 });
 observer.observe(canvas);

 function update(data, labels, wave) {
  rateOnly=!local && wave.rateOnly===true;
  const name=rateOnly?labels.rateTitle[channel.id]:labels[channel.id];
  text(title,name);
  text(subtitle,phase?labels.phaseSource:local?labels.localEstimate:rateOnly||wave.current?labels.service:labels.waiting);
  canvas.setAttribute('aria-label',name+' · '+amplitude(labels));
  const m=data.metrics?.[channel.rate];
  const reading=phase?(wave.current?wave.points.at(-1)?.[1]:null):local?wave.rate:m?.value;
  text(value,metricNumber(reading,phase?2:1));
  text(unit,phase?'rad':labels.unit);
  rateConfidence=m?.confidence;
  score.hidden=local;
  const count=wave.points.reduce((n,p)=>n+(Number.isFinite(p[1])?1:0),0);
  const phaseReport=wave.current
   ? (Number.isInteger(wave.range_bin)?labels.rangeBin+' '+wave.range_bin:labels.phaseSource)
   : labels.phaseWaiting;
  const detail=phase?phaseReport:local?(labels.rateReport[wave.rate_status]??''):
   rateOnly?(count?'':labels.rateWaiting):(labels.waveReport[wave.report]??'');
  text(report,detail?(detail+' · '+labels.points(count)):local&&count?labels.points(count):'');
  report.hidden=!report.textContent;
  let min=Infinity,max=-Infinity;
  for (const [,y] of displayedSamples(wave.points,data.wave_time-WAVE_PLAYOUT_SECONDS)) {
   if(Number.isFinite(y)){min=Math.min(min,y);max=Math.max(max,y);}
  }
  if(Number.isFinite(min)){
   const pad=Math.max(.015,(max-min)*.18);
   targetLow=min-pad;targetHigh=max+pad;
  }else{
   targetLow=targetHigh=undefined;
  }
 }

 function paint(rows, end, origin, dt, labels) {
  const left=51,right=width-14,top=25,bottom=height-23;
  if(right<=left||bottom<=top)return;
  const a=1-Math.exp(-dt/1.8);
  const lo=targetLow??(rateOnly?0:-1), hi=targetHigh??(rateOnly?(channel.id==='respiration'?30:120):1);
  // Normalized server samples use the same display scale for every refresh.
  // Local displacement, raw phase and rate charts retain their own units.
  const normalized=!local && !rateOnly;
  lower=normalized?-1:lower===undefined?lo:Math.min(lo,lower+(lo-lower)*a);
  upper=normalized?1:upper===undefined?hi:Math.max(hi,upper+(hi-upper)*a);
  const x=t=>right+(t-end)*(right-left)/WINDOW;
  const y=v=>bottom-(v-lower)*(bottom-top)/(upper-lower);
  ctx.clearRect(0,0,width,height);
  ctx.font='11px system-ui';ctx.fillStyle='#c5d4e8';ctx.textAlign='left';
  ctx.fillText(amplitude(labels),10,15);ctx.strokeStyle='#344054';ctx.lineWidth=1;
  ctx.beginPath();
  for(let k=0;k<3;k++){
   const v=lower+(upper-lower)*k/2;
   ctx.fillText((Math.abs(v)<.005?0:v).toFixed(2),6,y(v)+3);ctx.moveTo(left,y(v));ctx.lineTo(right,y(v));
  }
  for(let s=Math.ceil((end-origin-WINDOW)/5)*5;s<=end-origin;s+=5){
   const px=x(origin+s);
   ctx.moveTo(px,top);ctx.lineTo(px,bottom);ctx.fillText(s+' '+labels.seconds,Math.min(px,right-25),height-6);
  }
  ctx.stroke();ctx.save();ctx.beginPath();ctx.rect(left,top,right-left,bottom-top);ctx.clip();
  ctx.lineWidth=1.9;ctx.lineJoin='round';
  let previous=null,active=-1, sampleConfidence=null, sampleAt=null;
  for(const row of displayedSamples(rows,end)){
   const v=row[1];
   if(!Number.isFinite(v)){
    if(active>=0)ctx.stroke();
    previous=null;active=-1;sampleConfidence=sampleAt=null;continue;
   }
   const px=x(row[0]),py=y(v),level=local?9:tint(row[2]);
   if(level!==active){
    if(active>=0)ctx.stroke();
    ctx.beginPath();ctx.strokeStyle=pens[level];active=level;
    if(previous)ctx.moveTo(previous[0],previous[1]);
   }
   if(previous){if(rateOnly)ctx.lineTo(px,previous[1]);ctx.lineTo(px,py);}
   else {ctx.moveTo(px,py);ctx.fillStyle=pens[level];ctx.fillRect(px-1,py-1,2,2);}
   previous=[px,py];sampleConfidence=row[2];sampleAt=row[0];
  }
  if(active>=0)ctx.stroke();ctx.restore();
  if(!local){
   const labelConfidence=value=>Number.isFinite(value)?confidencePercent(value):labels.unavailable;
   const onScreen=sampleAt!==null && end-sampleAt<.125 ? sampleConfidence : null;
   text(score,labels.rateConfidence+' '+labelConfidence(rateConfidence)
     +(rateOnly?'':' · '+labels.waveConfidence+' '+labelConfidence(onScreen)));
  }
 }
 return {update,paint,dispose:()=>observer.disconnect()};
}

export function createMonitor(parent) {
 const root=element(parent,'div','wave-grid');
 const updateLink=createLinkPanel(root);
 const charts=CHANNELS.map(channel=>({channel,chart:createChart(root,channel),points:[]}));
 const caption=element(root,'p','wave-caption');
 const comparisonHeading=element(root,'div','comparison-heading');
 const comparisonTitle=element(comparisonHeading,'h2','');
 const comparisonStatus=element(comparisonHeading,'p','wave-source-report');
 const localCharts=CHANNELS.map(channel=>({channel,chart:createChart(root,channel,'local'),points:[]}));
 const details=element(root,'details','phase-diagnostics');
 details.open=true;
 const detailsLabel=element(details,'summary','');
 const phase={chart:createChart(details,{id:'phase',colour:'#36b6ff'},'phase'),points:[]};
 const allCharts=[...charts,...localCharts,phase];
 let labels=LABELS.en,anchor=null,origin=null,lastFrame=performance.now(),id;
 function tick(now){
  const end=displayTime(anchor??0,now);
  for(const {chart,points} of allCharts)chart.paint(points,end,origin??end,(now-lastFrame)/1000,labels);
  lastFrame=now;id=requestAnimationFrame(tick);
 }
 id=requestAnimationFrame(tick);
 return {
  update(data,language){
   updateLink(data.link_health,language);
   labels=LABELS[language]??LABELS.en;
   if(Number.isFinite(data.wave_time) && anchor===null){
    anchor=data.wave_time-performance.now()/1000;origin=data.wave_time;
   }
   const trend=data.inference_rate_trends;
   const rateOnly=trend?.enabled===true;
   const explanation=rateOnly?labels.rateFooter:language==='zh'
    ? '最近 20 秒 · 推理服务提供波形样点及速率。缺失样点处保留间断。'
    : 'Last 20 s · Waveform samples and rates come from the inference service. Missing samples leave a gap.';
   text(caption,explanation+' '+labels.bufferLabel(WAVE_PLAYOUT_SECONDS.toFixed(2)));
   for(const item of charts){
    const wave=rateOnly?{
     rateOnly:true,
     points:(trend.points??[]).map(([t,heart,breath])=>[t,item.channel.id==='respiration'?breath:heart])
    }:serviceWave(data,item.channel.id);
    item.points=wave.points;
    item.chart.update(data,labels,wave);
   }
   const comparison=data.comparison;
   text(comparisonTitle,labels.local+' · '+(comparison?.algorithm??'OpenRadar FMCW + VMD'));
   const localStatus=data.state==='capture_stopped'?'stopped':comparison?.status??'waiting_calibration';
   const progress=localStatus==='collecting'
    ? ' · '+metricNumber(comparison.collected_seconds,1)+' / '+comparison.window_seconds+' '+labels.seconds : '';
   const echo=comparison?.echo;
   const provenance=echo?' · '+labels.echo(metricNumber(echo.range_m,2),echo.receiver_count):'';
   text(comparisonStatus,(labels.comparisonReport[localStatus]??'')+progress+provenance);
   for(const item of localCharts){
    const wave=comparison?.channels?.[item.channel.id];
    item.points=wave?.points??[];
    item.chart.update(data,labels,{rate:wave?.rate,rate_status:wave?.rate_status,points:item.points});
   }
   text(detailsLabel,labels.phaseDetails);
   const diagnostic=data.phase_diagnostics??{};
   phase.points=diagnostic.points??[];
   phase.chart.update(data,labels,{...diagnostic,points:phase.points});
  },
  disconnected(language){
   updateLink({},language);
   labels=LABELS[language]??LABELS.en;
   const waveTime=(anchor??0)+performance.now()/1000;
   for(const {chart,points} of allCharts)chart.update({metrics:{},wave_time:waveTime},labels,{current:false,points});
  },
  dispose(){cancelAnimationFrame(id);for(const {chart} of allCharts)chart.dispose();root.remove();},
 };
}
