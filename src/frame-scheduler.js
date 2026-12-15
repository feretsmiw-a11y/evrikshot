/**
 * Schedules the next game update/draw without bypassing the browser's
 * requestAnimationFrame clock. A timer reduces unnecessary RAF callbacks for
 * caps below the display refresh rate, but the frame itself is always drawn
 * by RAF, so selecting 120 on a 60 Hz display cannot pretend to show 120
 * distinct frames (and cannot burn CPU rendering invisible extra frames).
 */
export function scheduleNextFrame({
  frame,
  now,
  limit,
  nextFrameAt = 0,
  requestFrame,
  setTimer,
}) {
  if (!limit) {
    requestFrame(frame);
    return 0;
  }

  const interval = 1000 / limit;
  const target = Math.max(now + 0.1, nextFrameAt || now + interval);
  const nextTarget = target + interval;
  const wait = target - now;
  const onRefresh = () => requestFrame(frame);

  // Wake close to the target, then let RAF align the actual draw to the next
  // display refresh. RAF naturally caps 120/"no limit" to a 60 Hz screen.
  if (wait > 1) setTimer(onRefresh, wait - 1);
  else onRefresh();
  return nextTarget;
}
