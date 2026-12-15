import { useEffect, useRef } from 'react';

type Point = [number, number];
type Curve = [Point, Point, Point];
type Pen = CanvasRenderingContext2D;
const tau = Math.PI * 2;

function curve([x, y]: Point, [[a, b], [c, d], [e, f]]: Curve, t: number): Point {
  const v = 1 - t;
  return [
    v ** 3 * x + 3 * v * v * t * a + 3 * v * t * t * c + t ** 3 * e,
    v ** 3 * y + 3 * v * v * t * b + 3 * v * t * t * d + t ** 3 * f,
  ];
}

function dot(ctx: Pen, [x, y]: Point, radius: number, color: string) {
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, tau);
  ctx.fill();
}

function iris(ctx: Pen) {
  // Each petal is a ruled surface between two cubic curves with a fluted edge.
  const center: Point = [363, 299];
  function petal(left: Curve, right: Curve, bend: Point, color: string, tip: string, phase: number) {
    function position(t: number, u: number): Point {
      const [x1, y1] = curve(center, left, t);
      const [x2, y2] = curve(center, right, t);
      const rise = Math.sin(u * Math.PI) * Math.pow(t, 1.6);
      const ripple = (Math.sin(u * 18 + phase + t * 4) * 9 + Math.cos(u * 31 - t * 3) * 4) * t ** 3;
      return [x1 + (x2 - x1) * u + bend[0] * rise + ripple * 0.6, y1 + (y2 - y1) * u + bend[1] * rise + ripple];
    }
    const end = position(1, 0.5);
    const shade = ctx.createLinearGradient(...center, ...end);
    shade.addColorStop(0, '#e1ecff');
    shade.addColorStop(0.2, color);
    shade.addColorStop(0.74, color);
    shade.addColorStop(1, tip);
    ctx.beginPath();
    for (let i = 0; i <= 80; i++) ctx.lineTo(...position(i / 80, 0));
    for (let i = 1; i <= 80; i++) ctx.lineTo(...position(1, i / 80));
    for (let i = 80; i >= 0; i--) ctx.lineTo(...position(i / 80, 1));
    ctx.fillStyle = '#081b56';
    ctx.globalAlpha = 0.88;
    ctx.fill();
    ctx.fillStyle = shade;
    ctx.globalAlpha = 0.18;
    ctx.fill();
    ctx.strokeStyle = shade;
    ctx.lineWidth = 1.6;
    ctx.globalAlpha = 0.95;
    ctx.stroke();
    for (let i = 0; i <= 78; i++) {
      const u = i / 78;
      ctx.beginPath();
      for (let j = 0; j <= 70; j++) ctx.lineTo(...position(j / 70, u));
      ctx.lineWidth = i % 5 === 0 ? 1.1 : 0.68;
      ctx.globalAlpha = 0.2 + (0.5 + 0.5 * Math.sin(u * 10 + phase)) * 0.55;
      ctx.stroke();
    }
    for (let i = 1; i <= 34; i++) {
      const t = Math.sqrt(i / 34);
      ctx.beginPath();
      for (let j = 0; j <= 80; j++) ctx.lineTo(...position(t, j / 80));
      ctx.globalAlpha = 0.21;
      ctx.lineWidth = 0.7;
      ctx.stroke();
      for (let j = 1; j <= 11; j++) {
        ctx.globalAlpha = 0.4 + 0.4 * Math.sin(i * 17 + j * 5);
        dot(ctx, position(t, j / 12), (i + j) % 17 === 0 ? 1.5 : 0.65, '#e7f9ff');
      }
    }
    ctx.globalAlpha = 1;
  }
  petal(
    [
      [310, 257],
      [203, 234],
      [238, 93],
    ],
    [
      [402, 195],
      [460, 107],
      [339, 42],
    ],
    [-20, -36],
    '#8175ff',
    '#dfccff',
    1,
  );
  petal(
    [
      [384, 145],
      [465, 180],
      [492, 73],
    ],
    [
      [390, 299],
      [546, 247],
      [546, 153],
    ],
    [56, -40],
    '#3c8dff',
    '#87e8ff',
    4,
  );
  petal(
    [
      [303, 158],
      [223, 137],
      [115, 191],
    ],
    [
      [308, 346],
      [139, 267],
      [151, 264],
    ],
    [-60, -18],
    '#6495ff',
    '#97ecff',
    2,
  );
  petal(
    [
      [336, 204],
      [319, 122],
      [355, 99],
    ],
    [
      [446, 221],
      [419, 149],
      [413, 118],
    ],
    [0, -45],
    '#867cff',
    '#dbd3ff',
    5,
  );
  petal(
    [
      [455, 202],
      [554, 159],
      [598, 240],
    ],
    [
      [452, 366],
      [493, 277],
      [573, 308],
    ],
    [64, 35],
    '#4a70fe',
    '#a8d8ff',
    1.3,
  );
  petal(
    [
      [230, 233],
      [176, 288],
      [148, 392],
    ],
    [
      [310, 298],
      [233, 417],
      [273, 428],
    ],
    [-57, 42],
    '#567cff',
    '#9ecbff',
    3,
  );
  petal(
    [
      [385, 300],
      [556, 296],
      [499, 382],
    ],
    [
      [395, 305],
      [428, 350],
      [423, 422],
    ],
    [53, 32],
    '#548cff',
    '#64dbff',
    0,
  );
  petal(
    [
      [299, 310],
      [284, 427],
      [289, 448],
    ],
    [
      [447, 350],
      [392, 411],
      [414, 441],
    ],
    [-5, 56],
    '#9074ff',
    '#dbbbff',
    0.2,
  );
  ctx.lineWidth = 1.25;
  for (let i = 0; i < 21; i++) {
    const x = 334 + 3 * i;
    const y = 289 + 21 * Math.sin(i * 0.34);
    ctx.strokeStyle = '#ffe098';
    ctx.beginPath();
    ctx.moveTo(362, 325);
    ctx.quadraticCurveTo(364, 304, x, y);
    ctx.stroke();
    dot(ctx, [x, y], 1.6, '#fff6c7');
  }
}

function network(ctx: Pen) {
  const layers = [4, 9, 7, 3].map((count, i) =>
    Array.from({ length: count }, (_, j): Point => [106 + 166 * i, 270 + (j - (count - 1) / 2) * 50]),
  );
  layers.forEach((layer, i) => {
    const color = ['#61ddff', '#809bff', '#b99cff', '#91ffed'][i];
    layer.forEach((point) => {
      layers[i + 1]?.forEach((target) => {
        ctx.strokeStyle = color;
        ctx.globalAlpha = 0.36;
        ctx.beginPath();
        ctx.moveTo(...point);
        ctx.bezierCurveTo(point[0] + 68, point[1], target[0] - 68, target[1], ...target);
        ctx.stroke();
      });
    });
  });
  ctx.globalAlpha = 1;
  layers.forEach((layer, i) =>
    layer.forEach((p) => {
      const color = ['#61ddff', '#809bff', '#b99cff', '#91ffed'][i];
      ctx.shadowBlur = 15;
      ctx.shadowColor = color;
      dot(ctx, p, 13, color);
      ctx.shadowBlur = 0;
      dot(ctx, p, 10, '#162966');
      dot(ctx, p, 4, '#def4ff');
    }),
  );
}

function clusters(ctx: Pen) {
  // Schematic of three decision regions, not a reported model result.
  [
    [207, 200, 0],
    [472, 180, 1],
    [331, 374, 2],
  ].forEach(([x, y, i]) => {
    const color = ['#67e7ff', '#bd9bff', '#8ea6ff'][i];
    for (let j = 1; j <= 10; j++) {
      ctx.globalAlpha = 0.5 - j * 0.038;
      ctx.strokeStyle = color;
      ctx.beginPath();
      ctx.ellipse(x, y, 104 + j * 5, 72 + j * 5, i - 1.45, 0, tau);
      ctx.stroke();
    }
    for (let j = 0; j < 60; j++) {
      ctx.globalAlpha = 0.5 + 0.5 * Math.abs(Math.sin(j * 15));
      const r = 93 * Math.sqrt(j / 60);
      dot(ctx, [x + r * Math.sin(j * 2.4), y + 0.8 * r * Math.cos(j * 2.4)], 3 + Math.sin(j * 8) * 2, color);
    }
  });
  ctx.globalAlpha = 1;
}

export function StudioArt({ index }: { index: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.setTransform(2, 0, 0, 2, 0, 0);
    ctx.clearRect(0, 0, 720, 540);
    ctx.save();
    for (let i = 0; i < 135; i++) {
      const r = 145 + 174 * Math.abs(Math.sin(i * 31));
      const x = 360 + r * Math.cos(i * 23);
      const y = 265 + 0.8 * r * Math.sin(i * 23);
      ctx.globalAlpha = 0.3 + 0.4 * Math.sin(i * 3) ** 2;
      dot(ctx, [x, y], i % 9 === 0 ? 2.4 : 1, i % 2 ? '#c3b6ff' : '#74cdff');
    }
    ctx.globalAlpha = 0.25;
    ctx.strokeStyle = '#9dd6ff';
    ctx.setLineDash([3, 7]);
    for (const r of [205, 255]) {
      ctx.beginPath();
      ctx.arc(360, 265, r, 0, tau);
      ctx.stroke();
    }
    ctx.restore();
    [iris, network, clusters][index](ctx);
  }, [index]);
  return (
    <div className="studio-art" aria-hidden="true">
      <canvas width="1440" height="1080" ref={ref} />
    </div>
  );
}
