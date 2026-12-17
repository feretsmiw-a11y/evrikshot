import { shade } from './utils.js';
import { SHOP_ITEM_BY_ID } from './shop.js';

const STYLES = {
  starter: { shaft: '#81502f', grip: '#3c2b23', head: '#b9c5d3', edge: '#f4f7fb', gem: '#ffd166' },
  ember: { shaft: '#3b2730', grip: '#241820', head: '#702f27', edge: '#ff7548', gem: '#ffd166' },
  frost: { shaft: '#364d68', grip: '#1e344e', head: '#6bc8ee', edge: '#e8fbff', gem: '#9ef3ff' },
  star: { shaft: '#8a5c20', grip: '#4b3216', head: '#d98b19', edge: '#fff0a8', gem: '#fff6c9' },
  rift: { shaft: '#382c69', grip: '#211a45', head: '#6745bb', edge: '#b995ff', gem: '#58edff' },
};

function polygon(ctx, points, fill, stroke = null, width = 1) {
  ctx.beginPath();
  ctx.moveTo(points[0][0], points[0][1]);
  for (let i = 1; i < points.length; i++) ctx.lineTo(points[i][0], points[i][1]);
  ctx.closePath();
  ctx.fillStyle = fill;
  ctx.fill();
  if (stroke) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = width;
    ctx.stroke();
  }
}

function drawHead(ctx, style, model) {
  const { head, edge, gem } = model;
  const outer = shade(head, -0.68);
  const mid = shade(head, -0.12);
  if (style === 'star') {
    // Compact eight-point star head with a separate gold collar.
    polygon(ctx, [[20, -10], [24, -17], [28, -11], [36, -13], [33, -6], [38, 0],
      [30, 2], [27, 9], [22, 3], [14, 5], [17, -3], [12, -8]], outer, '#2a1b0c', 1.2);
    polygon(ctx, [[21, -9], [24, -14], [27, -9], [33, -11], [31, -5], [35, 0],
      [29, 1], [26, 6], [22, 2], [16, 4], [18, -3], [15, -7]], head, edge, 0.9);
    ctx.fillStyle = gem;
    ctx.fillRect(23, -5, 5, 6);
    ctx.fillStyle = '#fff8d4';
    ctx.fillRect(24, -4, 2, 2);
  } else if (style === 'frost') {
    // Ice pick: sharp forward point and a crystalline rear spike.
    polygon(ctx, [[19, -7], [25, -13], [29, -10], [39, -12], [34, -6], [38, -2],
      [30, -1], [24, 5], [21, 1], [14, 4], [17, -3], [11, -8]], outer, '#10283d', 1.3);
    polygon(ctx, [[20, -7], [25, -11], [28, -8], [36, -10], [32, -5], [35, -2],
      [29, 0], [24, 3], [21, 0], [16, 2], [18, -3], [13, -7]], head, edge, 1);
    polygon(ctx, [[23, -8], [26, -8], [24, -1], [21, -2]], '#f4ffff');
    polygon(ctx, [[29, -5], [34, -7], [31, -3]], gem);
  } else if (style === 'rift') {
    // Split violet blade, with a glowing energy seam instead of plain steel.
    polygon(ctx, [[20, -8], [25, -17], [28, -10], [37, -9], [32, -3], [37, 2],
      [28, 2], [23, 9], [20, 2], [13, 5], [17, -2], [12, -7]], outer, '#20173e', 1.4);
    polygon(ctx, [[21, -8], [25, -14], [27, -9], [34, -8], [30, -3], [34, 1],
      [27, 1], [23, 6], [21, 1], [16, 3], [19, -2], [15, -6]], head, edge, 1);
    ctx.strokeStyle = gem;
    ctx.lineWidth = 1.7;
    ctx.beginPath();
    ctx.moveTo(23, -10); ctx.lineTo(25, -5); ctx.lineTo(22, -1); ctx.lineTo(26, 3);
    ctx.stroke();
  } else if (style === 'ember') {
    // Forged crescent head; hot facets are brighter than the dark steel core.
    polygon(ctx, [[19, -8], [24, -16], [29, -11], [38, -10], [35, -4], [39, 2],
      [30, 1], [24, 7], [21, 2], [14, 5], [17, -2], [11, -8]], outer, '#28171b', 1.4);
    polygon(ctx, [[20, -7], [25, -13], [28, -9], [35, -8], [32, -4], [36, 1],
      [29, 0], [24, 5], [22, 1], [17, 3], [19, -2], [14, -7]], head, edge, 1);
    polygon(ctx, [[25, -11], [28, -9], [35, -8], [29, -6], [23, -5]], '#ffb05d');
    ctx.fillStyle = gem;
    ctx.fillRect(23, -4, 4, 4);
  } else {
    // Reliable starter tool: steel double-bevel head with a bright cutting edge.
    polygon(ctx, [[20, -8], [24, -15], [28, -10], [37, -8], [32, -2], [36, 3],
      [27, 2], [23, 7], [20, 2], [13, 5], [17, -2], [11, -8]], outer, '#17202c', 1.4);
    polygon(ctx, [[21, -7], [24, -12], [27, -9], [34, -7], [30, -2], [33, 1],
      [27, 0], [23, 5], [21, 1], [16, 3], [19, -2], [14, -7]], head, edge, 1);
    polygon(ctx, [[25, -10], [28, -8], [34, -7], [28, -6]], '#f8fbff');
    ctx.fillStyle = gem;
    ctx.fillRect(21, -4, 5, 4);
  }

  // Shared collar under the head joins the blade to the timber shaft.
  polygon(ctx, [[18, -8], [22, -10], [27, -4], [24, 2], [19, 0]], shade(model.grip, 0.25), '#181a23', 1);
  ctx.fillStyle = gem;
  ctx.fillRect(20, -6, 2, 4);
}

/** Draw a detailed cosmetic pickaxe in local space, with its head pointing right. */
export function drawPickaxeModel(ctx, pickaxeId, x, y, length = 40) {
  if (!ctx || !Number.isFinite(length) || length <= 0) return;
  const item = SHOP_ITEM_BY_ID[pickaxeId];
  const style = item?.style || (STYLES[pickaxeId] ? pickaxeId : 'starter');
  const model = STYLES[style] || STYLES.starter;
  const scale = length / 40;
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(scale, scale);
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';

  // Thick, tapered shaft, with a dark underside, wood grain and wrapped grip.
  polygon(ctx, [[-2, 13], [1, 10], [22, -12], [26, -10], [4, 16]], '#171820');
  polygon(ctx, [[-1, 11], [2, 8], [22, -13], [25, -10], [3, 14]], model.shaft, shade(model.shaft, -0.55), 0.8);
  ctx.strokeStyle = shade(model.shaft, 0.38);
  ctx.lineWidth = 1.25;
  ctx.beginPath();
  ctx.moveTo(3, 10); ctx.lineTo(21, -9);
  ctx.stroke();
  ctx.strokeStyle = model.grip;
  ctx.lineWidth = 3.1;
  ctx.beginPath();
  ctx.moveTo(0, 10); ctx.lineTo(6, 4);
  ctx.stroke();
  ctx.strokeStyle = shade(model.grip, 0.24);
  ctx.lineWidth = 0.85;
  ctx.beginPath();
  ctx.moveTo(-0.7, 8); ctx.lineTo(4.5, 3);
  ctx.moveTo(1.2, 11); ctx.lineTo(6.2, 6);
  ctx.stroke();

  // Metal pommel and a narrow clamp secure the head and the handle end.
  polygon(ctx, [[-3, 11], [0, 9], [4, 13], [1, 17]], shade(model.grip, -0.2), '#161a21', 0.8);
  polygon(ctx, [[19, -12], [22, -15], [27, -10], [24, -7]], '#c9d2de', '#202733', 0.9);
  ctx.strokeStyle = '#e6edf6';
  ctx.lineWidth = 0.7;
  ctx.beginPath(); ctx.moveTo(21, -12); ctx.lineTo(24, -9); ctx.stroke();

  drawHead(ctx, style, model);
  if (style !== 'starter') {
    // Small colored inlays make the cosmetic readable at both menu and game scale.
    ctx.fillStyle = model.gem;
    ctx.globalAlpha = 0.82;
    ctx.beginPath();
    ctx.arc(18.5, -4.5, 1.6, 0, Math.PI * 2);
    ctx.fill();
    ctx.globalAlpha = 1;
  }
  ctx.restore();
}

export function pickaxeStyle(id) {
  return SHOP_ITEM_BY_ID[id]?.style || 'starter';
}
