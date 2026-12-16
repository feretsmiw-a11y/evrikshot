// Rendering may run faster than the fixed 60 Hz simulation. Keep the previous
// tick's visual state so frames between ticks can interpolate instead of
// drawing the same world position twice on a 120 Hz display.
import { clamp } from './utils.js';

const PREVIOUS_FIELDS = {
  x: 'renderPrevX',
  y: 'renderPrevY',
  angle: 'renderPrevAngle',
  stepPhase: 'renderPrevStepPhase',
  r: 'renderPrevR',
  timer: 'renderPrevTimer',
  shrinkT: 'renderPrevShrinkT',
  life: 'renderPrevLife',
  rot: 'renderPrevRot',
};
const previousField = (field) => PREVIOUS_FIELDS[field] || `renderPrev${field[0].toUpperCase()}${field.slice(1)}`;

export function interpolateRenderValue(object, field, alpha = 1) {
  const current = object?.[field];
  const previous = object?.[previousField(field)];
  if (!Number.isFinite(current) || !Number.isFinite(previous)) return current;
  const t = clamp(Number.isFinite(alpha) ? alpha : 1, 0, 1);
  if (t <= 0) return previous;
  if (t >= 1) return current;
  return previous + (current - previous) * t;
}

export function interpolateRenderAngle(object, alpha = 1) {
  const current = object?.angle;
  const previous = object?.renderPrevAngle;
  if (!Number.isFinite(current) || !Number.isFinite(previous)) return current;
  const t = clamp(Number.isFinite(alpha) ? alpha : 1, 0, 1);
  if (t <= 0) return previous;
  if (t >= 1) return current;
  const delta = ((current - previous + Math.PI * 3) % (Math.PI * 2)) - Math.PI;
  return previous + delta * t;
}

function capture(object, fields) {
  if (!object) return;
  for (const field of fields) {
    const value = object[field];
    if (Number.isFinite(value)) object[previousField(field)] = value;
  }
}

/** Save only values that move visually; gameplay always reads authoritative state. */
export function captureRenderState(game) {
  capture(game.camera, ['x', 'y']);
  capture(game.storm, ['x', 'y', 'r', 'timer', 'shrinkT']);
  for (const player of game.players || []) capture(player, ['x', 'y', 'angle', 'stepPhase']);
  for (const bullet of game.bullets?.list || []) capture(bullet, ['x', 'y']);
  for (const mark of game.bullets?.marks || []) capture(mark, ['life']);
  for (const particle of game.particles?.active || []) capture(particle, ['x', 'y', 'life', 'rot']);
  for (const text of game.particles?.texts || []) capture(text, ['x', 'y', 'life']);
  for (const wave of game.particles?.waves || []) capture(wave, ['life']);
}
