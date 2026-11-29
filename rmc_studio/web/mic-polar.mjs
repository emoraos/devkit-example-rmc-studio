// File version: 0.4.0
import {SPACING_M, SOUND_M_S} from '../stereo/direction.mjs';

export const TRAIL_SECONDS = Object.freeze({min: 1, max: 12, initial: 4});
const LINK_GAP_MS = 250;
const MIN_ACCEPTED_SCORE = .4;
const BASELINE_MM = SPACING_M * 1000;

export function pathDifferenceMm(delayUs) {
  return Math.min(BASELINE_MM, Math.abs(delayUs) * SOUND_M_S / 1000);
}

// View looking along body +X: screen-left is body +Y, screen-right is
// body -Y. Keep the 0..180 dial with +X at 90 degrees.
export function azimuth(degrees) {
  return 90 + degrees;
}

export function confidenceColour(score) {
  const weight = Math.max(0, Math.min(1, (score - MIN_ACCEPTED_SCORE) / (1 - MIN_ACCEPTED_SCORE)));
  const mix = (low, high) => Math.round(low + weight * (high - low));
  return `rgb(${mix(74, 89)}, ${mix(149, 239)}, ${mix(255, 155)})`;
}

export function trailFrame(history, now, lifetimeMs) {
  const visible = [];
  for (const point of history) {
    const age = Math.max(0, now - point.time) / lifetimeMs;
    if (age >= 1) continue;
    const previous = visible.at(-1);
    visible.push({
      angle: azimuth(point.degrees),
      radius: pathDifferenceMm(point.delayUs) / BASELINE_MM,
      opacity: (1 - age) ** 1.25,
      colour: confidenceColour(point.score),
      linked: Boolean(previous && point.time - previous.time <= LINK_GAP_MS),
      time: point.time,
    });
  }
  return visible;
}

export function micPolarView(canvas, history, durationSeconds) {
  const ctx = canvas.getContext('2d');
  let request = null, lifetimeMs = durationSeconds * 1000;

  function refresh() {
    request ??= requestAnimationFrame(draw);
  }

  function draw(now) {
    request = null;
    const {width, height} = canvas.getBoundingClientRect();
    if (!width || !height) return;
    const dpr = window.devicePixelRatio || 1;
    const pixelWidth = Math.round(width * dpr), pixelHeight = Math.round(height * dpr);
    if (canvas.width !== pixelWidth) canvas.width = pixelWidth;
    if (canvas.height !== pixelHeight) canvas.height = pixelHeight;
    ctx.setTransform(pixelWidth / width, 0, 0, pixelHeight / height, 0, 0);
    ctx.clearRect(0, 0, width, height);

    const originX = width / 2, originY = height - 36;
    const radius = Math.min(originX - 30, originY - 26);
    if (radius <= 0) return;
    const project = (degrees, distance = 1) => {
      const radians = degrees * Math.PI / 180;
      return [originX - Math.cos(radians) * radius * distance,
        originY - Math.sin(radians) * radius * distance];
    };

    ctx.lineWidth = 1;
    for (const mm of [10, 20, BASELINE_MM]) {
      const distance = mm / BASELINE_MM;
      ctx.beginPath();
      ctx.strokeStyle = distance === 1 ? '#4b6886' : '#273d55';
      ctx.arc(originX, originY, radius * distance, Math.PI, 2 * Math.PI);
      ctx.stroke();
    }
    ctx.font = '13px system-ui, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    for (let angle = 0; angle <= 180; angle += 30) {
      ctx.beginPath();
      ctx.strokeStyle = angle === 90 ? '#4b6886' : '#273d55';
      ctx.moveTo(originX, originY);
      ctx.lineTo(...project(angle));
      ctx.stroke();
      const [x, y] = project(angle, 1 + 15 / radius);
      ctx.fillStyle = angle === 90 ? '#ecf6ff' : '#acc4de';
      ctx.fillText(`${angle}°`, x, y + (angle % 180 === 0 ? 16 : 0));
    }
    ctx.fillStyle = '#acc4de';
    ctx.fillText('L · +Y', originX - radius + 25, originY + 18);
    ctx.fillText('+X', originX, originY + 18);
    ctx.fillText('R · −Y', originX + radius - 25, originY + 18);
    ctx.font = '11px system-ui, sans-serif';
    for (const mm of [10, 20, BASELINE_MM]) {
      const [x, y] = project(45, mm / BASELINE_MM);
      ctx.fillText(`${mm.toFixed(0)} mm`, x + 5, y - 8);
    }
    ctx.fillText('0 mm', originX + 24, originY + 2);

    const visible = trailFrame(history, now, lifetimeMs);
    let previous;
    for (const sample of visible) {
      const position = project(sample.angle, sample.radius);
      if (sample.linked) {
        ctx.globalAlpha = sample.opacity * .8;
        ctx.strokeStyle = sample.colour;
        ctx.lineWidth = 2.4;
        ctx.beginPath();
        ctx.moveTo(...previous);
        ctx.lineTo(...position);
        ctx.stroke();
      }
      ctx.globalAlpha = sample.opacity;
      ctx.fillStyle = sample.colour;
      ctx.beginPath();
      ctx.arc(...position, sample === visible.at(-1) ? 5.5 : 2.8, 0, Math.PI * 2);
      ctx.fill();
      previous = position;
    }
    const latest = visible.at(-1);
    if (latest) {
      // Direction marker on the rim stays readable even when |dL-dR| is zero.
      const [x, y] = project(latest.angle);
      ctx.globalAlpha = latest.opacity;
      ctx.fillStyle = latest.colour;
      ctx.beginPath();
      ctx.arc(x, y, 4, 0, Math.PI * 2);
      ctx.fill();
      refresh();
    }
    ctx.globalAlpha = 1;
  }

  const resize = new ResizeObserver(refresh);
  resize.observe(canvas);
  return {
    refresh,
    setDuration(seconds) {
      lifetimeMs = seconds * 1000;
      refresh();
    },
    dispose() {
      resize.disconnect();
      if (request !== null) cancelAnimationFrame(request);
    },
  };
}
