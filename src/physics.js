// Collision + raycasting helpers. Everything in the world is either a circle
// (props, players, bullets) or a rect (buildings, builds, structures).

// Push a circle out of an axis-aligned rect. Returns true if it collided.
export function resolveCircleRect(c, rect) {
  const cx = Math.max(rect.x, Math.min(c.x, rect.x + rect.w));
  const cy = Math.max(rect.y, Math.min(c.y, rect.y + rect.h));
  const dx = c.x - cx;
  const dy = c.y - cy;
  const d2 = dx * dx + dy * dy;
  if (d2 >= c.r * c.r) return false;
  const d = Math.sqrt(d2);
  if (d > 0.0001) {
    const push = c.r - d;
    c.x += (dx / d) * push;
    c.y += (dy / d) * push;
  } else {
    // Center inside the rect: push out through the nearest side.
    const left = c.x - rect.x;
    const right = rect.x + rect.w - c.x;
    const top = c.y - rect.y;
    const bottom = rect.y + rect.h - c.y;
    const m = Math.min(left, right, top, bottom);
    if (m === left) c.x = rect.x - c.r;
    else if (m === right) c.x = rect.x + rect.w + c.r;
    else if (m === top) c.y = rect.y - c.r;
    else c.y = rect.y + rect.h + c.r;
  }
  return true;
}

export function circleHitsRect(cx, cy, r, rect) {
  const nx = Math.max(rect.x, Math.min(cx, rect.x + rect.w));
  const ny = Math.max(rect.y, Math.min(cy, rect.y + rect.h));
  const dx = cx - nx, dy = cy - ny;
  return dx * dx + dy * dy < r * r;
}

export function pointInRect(x, y, rect) {
  return x >= rect.x && x <= rect.x + rect.w && y >= rect.y && y <= rect.y + rect.h;
}

export function rectCircle(rect, cx, cy, r) {
  return circleHitsRect(cx, cy, r, rect);
}

// Ray vs circle: returns distance along ray or Infinity.
export function rayCircle(x, y, dx, dy, cx, cy, r) {
  const ox = x - cx, oy = y - cy;
  const b = ox * dx + oy * dy;
  const c = ox * ox + oy * oy - r * r;
  if (c > 0 && b > 0) return Infinity;
  const disc = b * b - c;
  if (disc < 0) return Infinity;
  const t = -b - Math.sqrt(disc);
  return t < 0 ? 0 : t;
}

// Ray vs axis-aligned rect (slab method).
export function rayRect(x, y, dx, dy, rect) {
  let tmin = 0;
  let tmax = Infinity;
  if (Math.abs(dx) < 1e-8) {
    if (x < rect.x || x > rect.x + rect.w) return Infinity;
  } else {
    let t1 = (rect.x - x) / dx;
    let t2 = (rect.x + rect.w - x) / dx;
    if (t1 > t2) [t1, t2] = [t2, t1];
    tmin = Math.max(tmin, t1);
    tmax = Math.min(tmax, t2);
    if (tmin > tmax) return Infinity;
  }
  if (Math.abs(dy) < 1e-8) {
    if (y < rect.y || y > rect.y + rect.h) return Infinity;
  } else {
    let t1 = (rect.y - y) / dy;
    let t2 = (rect.y + rect.h - y) / dy;
    if (t1 > t2) [t1, t2] = [t2, t1];
    tmin = Math.max(tmin, t1);
    tmax = Math.min(tmax, t2);
    if (tmin > tmax) return Infinity;
  }
  return tmin;
}

export function segmentHitsRect(x1, y1, x2, y2, rect) {
  const dx = x2 - x1, dy = y2 - y1;
  const len = Math.hypot(dx, dy);
  if (len < 0.001) return pointInRect(x1, y1, rect);
  const t = rayRect(x1, y1, dx / len, dy / len, rect);
  return t <= len;
}

/** Exact swept-circle test against an axis-aligned rectangle (rounded corners). */
export function segmentHitsRoundedRect(x1, y1, x2, y2, radius, rect) {
  const r = Math.max(0, radius);
  if (segmentHitsRect(x1, y1, x2, y2, rect)) return true;
  const pointRectDistance2 = (x, y) => {
    const dx = Math.max(rect.x - x, 0, x - (rect.x + rect.w));
    const dy = Math.max(rect.y - y, 0, y - (rect.y + rect.h));
    return dx * dx + dy * dy;
  };
  const vx = x2 - x1, vy = y2 - y1;
  const len2 = vx * vx + vy * vy;
  const pointSegmentDistance2 = (x, y) => {
    if (len2 < 1e-8) return (x - x1) ** 2 + (y - y1) ** 2;
    const t = Math.max(0, Math.min(1, ((x - x1) * vx + (y - y1) * vy) / len2));
    const dx = x - (x1 + vx * t), dy = y - (y1 + vy * t);
    return dx * dx + dy * dy;
  };
  let best = Math.min(pointRectDistance2(x1, y1), pointRectDistance2(x2, y2));
  for (const [x, y] of [
    [rect.x, rect.y], [rect.x + rect.w, rect.y],
    [rect.x, rect.y + rect.h], [rect.x + rect.w, rect.y + rect.h],
  ]) best = Math.min(best, pointSegmentDistance2(x, y));
  return best < r * r;
}

export function segmentHitsCircle(x1, y1, x2, y2, cx, cy, r) {
  const dx = x2 - x1, dy = y2 - y1;
  const len = Math.hypot(dx, dy);
  if (len < 0.001) return Math.hypot(x1 - cx, y1 - cy) < r;
  const t = rayCircle(x1, y1, dx / len, dy / len, cx, cy, r);
  return t <= len;
}
