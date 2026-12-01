// File version: 0.3.1
class StereoInput extends AudioWorkletProcessor {
  constructor() {
    super();
    this.reset();
  }

  reset() {
    this.left = new Float32Array(4096);
    this.right = new Float32Array(4096);
    this.offset = 0;
  }

  process(inputs) {
    const input = inputs[0] ?? [];
    const [left, right] = input;
    if (input.length !== 2 || !left?.length || left.length !== right?.length) {
      const channels = left?.length ? input.length : 0;
      if (channels !== this.invalidChannels || !(currentTime - this.invalidAt < .25)) {
        this.port.postMessage({channels});
        this.invalidAt = currentTime;
        this.invalidChannels = channels;
      }
      if (this.offset) this.reset();
      return true;
    }
    this.invalidChannels = undefined;
    for (let i = 0; i < left.length; i++) {
      this.left[this.offset] = left[i];
      this.right[this.offset++] = right[i];
      if (this.offset === this.left.length) {
        this.port.postMessage(
          {channels: 2, left: this.left, right: this.right},
          [this.left.buffer, this.right.buffer],
        );
        this.reset();
      }
    }
    return true;
  }
}
registerProcessor('stereo-input', StereoInput);
