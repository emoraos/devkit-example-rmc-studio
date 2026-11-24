// File version: 0.2.0
class StereoInput extends AudioWorkletProcessor {
  constructor() {
    super();
    this.reset();
  }

  reset() {
    this.left=new Float32Array(4096);
    this.right=new Float32Array(4096);
    this.offset=0;
  }

  process(inputs) {
    const input=inputs[0];
    if (input.length!==2) {
      this.port.postMessage(null);
      this.reset();
      return true;
    }
    for (let i=0;i<input[0].length;i++) {
      this.left[this.offset]=input[0][i];
      this.right[this.offset++]=input[1][i];
      if (this.offset===this.left.length) {
        this.port.postMessage([this.left,this.right],[this.left.buffer,this.right.buffer]);
        this.reset();
      }
    }
    return true;
  }
}
registerProcessor('stereo-input',StereoInput);
