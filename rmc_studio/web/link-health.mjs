// File version: 0.5.6
// The backend reports Manager's WS phase and locally observed result timing
// separately. A delayed result alone cannot identify a socket or network fault.
const phases = {
 disabled:['未启用','Disabled'], connecting:['正在连接','Connecting'], configuring:['握手中','Negotiating'],
 connected:['已连接','Connected'], streaming:['传输中','Streaming'], warming_up:['正在预热','Warming up'],
 waiting_for_data:['等待数据','Waiting for data'], measuring:['测量中','Measuring'], valid:['正在返回结果','Reporting'],
 low_confidence:['结果置信度低','Low confidence'], invalid:['暂无有效估计','Estimate unavailable'],
 reconnecting:['正在重连','Reconnecting'], stopped:['已停止','Stopped'], error:['连接异常','Error'],
 access:['订阅被拒','Access denied'],
};
const messages = {
 'RMC-UI-01':['浏览器无法读取本地 Studio 页面数据。','检查 Studio 进程是否仍运行，在 Manager 中重新打开示例。','The browser cannot reach the local Studio data service.','Check that Studio is running and reopen the example in Manager.'],
 'RMC-MQTT-01':['消息服务拒绝了应用订阅。','在 Manager 中检查应用的查看权限与 MQTT 连接文件。','The broker denied the Studio subscription.','Check viewer permissions and the MQTT access file in Manager.'],
 'RMC-MQTT-02':['Studio 与消息服务的连接中断，SDK 正在重新订阅。','检查 Manager 和 MQTT 服务是否在运行，恢复连接后等待新数据。','Studio lost its broker connection and is resubscribing.','Check that Manager and the MQTT broker are running.'],
 'RMC-RESULT-01':['最近 5 秒未收到本次采集的新推理结果。','先看雷达数据是否仍更新，再检查 Manager 中的远程推理会话。','No new inference result for this capture in the last 5 seconds.','Check IQ freshness, then the remote inference session in Manager.'],
 'RMC-IQ-01':['最近 2 秒未收到有效雷达帧。','检查模块 USB 和 Manager 采集状态。','No valid radar frame received in the last 2 seconds.','Check the USB connection and capture status in Manager.'],
 'INFERENCE_V3_URL':['Manager 拒绝了当前推理服务地址。','在 Manager 中填写服务方提供的完整 WS v3 地址，再启动推理。','Manager rejected the inference service address.','Enter the full WS v3 endpoint supplied by the provider in Manager and restart inference.'],
 'RMC-WS-01':['Manager 报告本次远程推理会话出错。','在 Manager 查看该会话的错误详情，核对服务地址、网络及服务器运行状态。','Manager reports a failure in this inference session.','Inspect the session error in Manager and check the endpoint, network and server.'],
 'RMC-WS-02':['Manager 正在重连推理服务。','保留采集，检查服务器网络；连接恢复后观察结果是否更新。','Manager is reconnecting to the inference service.','Keep capture running, check server connectivity and watch for new results.'],
 'RMC-AUDIO-01':['浏览器或系统拒绝麦克风访问。','允许此页面使用麦克风后重试。','Microphone permission was denied.','Allow the microphone in the browser and OS, then retry.'],
 'RMC-AUDIO-02':['找不到选中的麦克风输入。','接回模块 USB 并重新选择双声道输入。','The selected microphone is unavailable.','Reconnect the module and select its stereo input.'],
 'RMC-AUDIO-03':['浏览器未能启动音频采集。','检查系统音频输入和设备占用，再开始采集。','Browser audio capture failed to start.','Check the system input and device availability, then retry.'],
};
export function diagnostic(state,h={}) {
 const code={local:'RMC-UI-01',access:'RMC-MQTT-01',reconnecting:'RMC-MQTT-02',micDenied:'RMC-AUDIO-01',micMissing:'RMC-AUDIO-02',micFailed:'RMC-AUDIO-03'}[state];
 if(code)return code;
 if(state==='capture_stopped')return null;
 if(h.ws_error==='INFERENCE_V3_URL')return h.ws_error;
 if(h.ws_phase==='error')return 'RMC-WS-01';
 if(h.ws_phase==='reconnecting')return 'RMC-WS-02';
 if(Number.isFinite(h.iq_age_s)&&h.iq_age_s>=2)return 'RMC-IQ-01';
 return state==='stale' && h.ws_phase!=='disabled'?'RMC-RESULT-01':null;
}
export function explain(code,language) {
 const m=messages[code],i=language==='zh'?0:2;
 return m ? [code,m[i],m[i+1]].join(' · ') : '';
}
export function createLinkPanel(root) {
 const panel=document.createElement('section');panel.className='link-panel';
 root.prepend(panel);
 const title=document.createElement('h2');panel.append(title);
 const dl=document.createElement('dl');panel.append(dl);
 const fields=[
  ['消息订阅','MQTT subscription'],['推理服务','Inference service'],['推理协议','Inference protocol'],['最近雷达帧','Last radar frame'],
  ['最近结果','Last result'],['最近回报间隔','Result interval'],['已收结果 / 缺号','Results / gaps'],
 ];
 const cells=fields.map(()=>{const div=document.createElement('div'),label=document.createElement('dt'),value=document.createElement('dd');dl.append(div);div.append(label,value);return [label,value];});
 const hint=document.createElement('p');panel.append(hint);
 function write(el,v){if(el.textContent!==v)el.textContent=v;}
 return (h={},language)=>{
  const i=language==='zh'?0:1;
  const seconds=n=>Number.isFinite(n)?(n<1?Math.round(n*1000)+' ms':n.toFixed(1)+' s'):'—';
  const protocol={v3:'WS v3',v4:'WS v4'}[h.inference_protocol];
  const wire=h.inference_protocol==='v3' && h.waveform_extension===true
   ? (i?'WS v3 · waveform extension':'WS v3 · 波形扩展') : protocol;
  const values=[phases[h.mqtt]?.[i],phases[h.ws_phase]?.[i],wire,seconds(h.iq_age_s),seconds(h.result_age_s),
   seconds(h.result_interval_s),Number.isFinite(h.result_count)?h.result_count+' / '+h.result_gaps:'—'];
  write(title,i?'Inference connection':'推理连接');
  cells.forEach(([k,v],j)=>{write(k,fields[j][i]);write(v,values[j]??(i?'Unknown':'未知'));});
  write(hint,h.ws_phase==='disabled'?(i?'Remote inference is disabled for this capture. Enable it in Manager to receive estimates.':'本次采集未启用远程推理。在 Manager 开启推理后可接收结果。'):(i?'Time since receipt at Studio. Sequence gaps count missing result numbers in the current result stream.':'时间按 Studio 收到数据计算。缺号统计当前结果流中跳过的序号。'));
 };
}
