// File version: 0.4.0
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

// Body coordinates in metres: +X forward, +Y left, +Z up. The grid
// is the body XY plane. At zero orbit, screen-right is body -Y.
const GRID_METRES = 6;
const AXIS_COLOURS = ['#ff8190', '#8feaab', '#69baff'];
const DEFAULT_VIEW = Object.freeze({yaw: -.48, pitch: .48, zoom: 1, panX: 0, panY: 0});

export function cloudProjection(view, width, height) {
  const scale = Math.min(width / 13.8, height / 9) * view.zoom;
  const sinYaw = Math.sin(view.yaw), cosYaw = Math.cos(view.yaw);
  const sinPitch = Math.sin(view.pitch), cosPitch = Math.cos(view.pitch);
  return ([x, y, z]) => {
    const right = -y, ahead = x - 2.5;
    const forward = right * sinYaw + ahead * cosYaw;
    return {
      x: width / 2 + view.panX + scale * (right * cosYaw - ahead * sinYaw),
      y: height / 2 + view.panY - scale * (z * cosPitch + forward * sinPitch),
      depth: forward * cosPitch - z * sinPitch,
    };
  };
}

export function pointCloudView(canvas) {
  const ctx = canvas.getContext('2d');
  let view = {...DEFAULT_VIEW}, points = [], drag;
  function draw() {
    const {width, height} = canvas.getBoundingClientRect();
    if (width === 0 || height === 0) return;
    const ratio = window.devicePixelRatio || 1;
    const pixelWidth = Math.round(width * ratio), pixelHeight = Math.round(height * ratio);
    if (canvas.width !== pixelWidth) canvas.width = pixelWidth;
    if (canvas.height !== pixelHeight) canvas.height = pixelHeight;
    ctx.setTransform(pixelWidth / width, 0, 0, pixelHeight / height, 0, 0);
    ctx.clearRect(0, 0, width, height);

    const project = cloudProjection(view, width, height);
    function line(from, to, colour, weight = 1) {
      const a = project(from), b = project(to);
      ctx.strokeStyle = colour;
      ctx.lineWidth = weight;
      ctx.beginPath();
      ctx.moveTo(a.x, a.y);
      ctx.lineTo(b.x, b.y);
      ctx.stroke();
    }
    function label(text, point, colour, dx = 5, dy = -5) {
      const {x, y} = project(point);
      ctx.fillStyle = colour;
      ctx.fillText(text, x + dx, y + dy);
    }

    ctx.font = '12px system-ui, sans-serif';
    const gridColour = '#263951', tickColour = '#a9bfd7';
    for (let m = -GRID_METRES; m <= GRID_METRES; m++) {
      line([0, m, 0], [GRID_METRES, m, 0], gridColour);
      if (m !== 0) label(String(m), [0, m, 0], tickColour, -6, 16);
    }
    for (let m = 1; m <= GRID_METRES; m++) {
      line([m, -GRID_METRES, 0], [m, GRID_METRES, 0], gridColour);
      label(String(m), [m, GRID_METRES, 0], tickColour, -16, 4);
    }
    for (const m of [-3, -2, -1, 1, 2, 3]) {
      line([0, -.08, m], [0, .08, m], tickColour);
      label(String(m), [0, 0, m], tickColour, -19, 4);
    }
    line([0, 0, 0], [GRID_METRES, 0, 0], AXIS_COLOURS[0], 1.6);
    line([0, -GRID_METRES, 0], [0, GRID_METRES, 0], AXIS_COLOURS[1], 1.6);
    line([0, 0, -3.2], [0, 0, 3.2], AXIS_COLOURS[2], 1.6);
    ctx.font = '600 12px system-ui, sans-serif';
    label('X (m)', [GRID_METRES, 0, 0], AXIS_COLOURS[0]);
    label('Y (m)', [0, GRID_METRES, 0], AXIS_COLOURS[1]);
    label('Z (m)', [0, 0, 3.2], AXIS_COLOURS[2]);
    label('0', [0, 0, 0], '#fff', 4, 15);

    for (const {xyz, opacity} of points) {
      ctx.globalAlpha = opacity;
      const [x, y] = xyz;
      const floor = [x, y, 0];
      line(floor, xyz, '#508da7');
      const footprint = project(floor);
      ctx.fillStyle = '#508da7';
      ctx.fillRect(footprint.x - 2, footprint.y - 2, 4, 4);
    }
    const visible = points.map(({xyz, opacity}) => ({...project(xyz), opacity})).sort((a, b) => b.depth - a.depth);
    for (const {x, y, opacity} of visible) {
      ctx.globalAlpha = opacity;
      ctx.fillStyle = '#60ddfc';
      ctx.strokeStyle = '#e5faff';
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(x, y, 4.8, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }

  function rotate(dx, dy) {
    view.yaw -= dx * .009;
    view.pitch = Math.max(-1.45, Math.min(1.45, view.pitch + dy * .009));
    draw();
  }

  function zoom(factor) {
    view.zoom = Math.max(.25, Math.min(10, view.zoom * factor));
    draw();
  }

  function reset() {
    view = {...DEFAULT_VIEW};
    draw();
  }

  canvas.addEventListener('pointerdown', event => {
    if (event.button !== 0) return;
    canvas.focus({preventScroll: true});
    canvas.setPointerCapture(event.pointerId);
    drag = {id: event.pointerId, x: event.clientX, y: event.clientY, pan: event.shiftKey};
  });
  canvas.addEventListener('pointermove', event => {
    if (drag?.id !== event.pointerId) return;
    const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
    drag.x = event.clientX;
    drag.y = event.clientY;
    if (drag.pan) {
      view.panX += dx;
      view.panY += dy;
      draw();
    } else rotate(dx, dy);
  });
  canvas.addEventListener('lostpointercapture', event => {
    if (drag?.id === event.pointerId) drag = undefined;
  });
  canvas.addEventListener('wheel', event => {
    event.preventDefault();
    const delta = event.deltaY * (event.deltaMode === 1 ? 16 : 1);
    zoom(Math.exp(-Math.sign(delta) * Math.min(Math.abs(delta) / 450, .45)));
  }, {passive: false});
  canvas.addEventListener('keydown', event => {
    const steps = {ArrowLeft: [-12, 0], ArrowRight: [12, 0], ArrowUp: [0, -12], ArrowDown: [0, 12]};
    if (Object.hasOwn(steps, event.key)) rotate(...steps[event.key]);
    else if (event.key === '+' || event.key === '=') zoom(1.2);
    else if (event.key === '-') zoom(1 / 1.2);
    else if (event.key === 'Home') reset();
    else return;
    event.preventDefault();
  });
  new ResizeObserver(draw).observe(canvas);

  return {
    update(measurements) {
      points = measurements.filter(({xyz_m}) => xyz_m?.length === 3 && xyz_m.every(Number.isFinite))
        .map(({xyz_m, opacity = 1}) => ({xyz: xyz_m, opacity}));
      draw();
    },
    reset,
  };
}
