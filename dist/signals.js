/* AuraGuard · live signal graphs. Draws only what the gateway reported; nothing is generated. */
'use strict';

const LiveSignals = (() => {
  const DELAY_MS = 1100;       // render slightly behind the gateway so a graph never waits for data
  const BREAK_MS = 900;        // a gap in the readings longer than this is drawn as a gap, not a line
  const KEEP_MS = 90000;
  const SPARK_MS = 20000;      // time span of the small card graphs
  const CHART_MS = 60000;      // time span of the activity chart
  const SERIES = {
    rssi: {index: 3, color: '#19a7b8', floor: 16, pad: 6},
    sound: {index: 2, color: '#e5536b', floor: 120, pad: 0.3, zero: true},
    motion: {index: 1, color: '#f09a2a', floor: 0.6, pad: 0.1, centre: 1}
  };
  const CHART = {motion: '#2f6fed', sound: '#f2643c'};

  const store = {samples: [], beats: [], offset: null, thresholds: {}, lastBeat: null, frame: 0, ranges: new WeakMap()};
  const finite = value => typeof value === 'number' && Number.isFinite(value);
  const reducedMotion = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

  function clean(raw) {
    if (!raw || typeof raw !== 'object') return null;
    const number = (value, low, high) => finite(value) && value >= low && value <= high ? value : null;
    const samples = (Array.isArray(raw.samples) ? raw.samples : []).slice(-400)
      .filter(s => Array.isArray(s) && finite(s[0]))
      .map(s => [s[0], number(s[1], 0, 16), number(s[2], 0, 4095), number(s[3], -120, -1)]);
    const heartbeat = raw.heartbeat && finite(raw.heartbeat.mean_ms) ? {
      mean_ms: raw.heartbeat.mean_ms, jitter_ms: number(raw.heartbeat.jitter_ms, 0, 60000) ?? 0, missed: number(raw.heartbeat.missed, 0, 1000) ?? 0
    } : null;
    const quality = ['excellent', 'good', 'fair', 'weak'].includes(raw.rssi_quality) ? raw.rssi_quality : null;
    return {
      available: raw.available === true, server_time_ms: finite(raw.server_time_ms) ? raw.server_time_ms : null, samples,
      heartbeats: (Array.isArray(raw.heartbeats) ? raw.heartbeats : []).filter(finite).slice(-120),
      rssi_dbm: number(raw.rssi_dbm, -120, -1), rssi_avg_dbm: number(raw.rssi_avg_dbm, -120, -1), rssi_min_dbm: number(raw.rssi_min_dbm, -120, -1), rssi_quality: quality,
      heartbeat,
      motion: {g: number(raw.motion?.g, 0, 16), peak_g: number(raw.motion?.peak_g, 0, 16), level: ['still', 'gentle', 'active'].includes(raw.motion?.level) ? raw.motion.level : null},
      sound: {p2p: number(raw.sound?.p2p, 0, 4095), peak_p2p: number(raw.sound?.peak_p2p, 0, 4095)},
      thresholds: {impact_g: number(raw.thresholds?.impact_g, 0, 16), cry_p2p: number(raw.thresholds?.cry_p2p, 0, 4095)}
    };
  }

  /* Append what is new. Each snapshot repeats the gateway's window, so only later timestamps are added. */
  function merge(existing, incoming, key = item => item) {
    const last = existing.length ? key(existing[existing.length - 1]) : -Infinity;
    if (incoming.length && key(incoming[incoming.length - 1]) < last - KEEP_MS) existing = [];  // gateway restarted
    const from = existing.length ? key(existing[existing.length - 1]) : -Infinity;
    const merged = existing.concat(incoming.filter(item => key(item) > from));
    const newest = merged.length ? key(merged[merged.length - 1]) : 0;
    return merged.filter(item => key(item) >= newest - KEEP_MS);
  }

  function ingest(signals, receivedAt = Date.now()) {
    if (!signals) {store.samples = []; store.beats = []; store.lastBeat = null; return;}
    store.samples = merge(store.samples, signals.samples, s => s[0]);
    store.beats = merge(store.beats, signals.heartbeats);
    store.lastBeat = store.beats.length ? store.beats[store.beats.length - 1] : null;
    store.thresholds = signals.thresholds || {};
    if (signals.server_time_ms !== null) {
      const offset = signals.server_time_ms - receivedAt;
      store.offset = store.offset === null || Math.abs(offset - store.offset) > 2000 ? offset : store.offset + (offset - store.offset) * 0.1;
    }
    start();
  }

  const renderTime = () => Date.now() + (store.offset || 0) - DELAY_MS;

  /* Share of the unit's own alert level, so motion and sound fit one axis. */
  function percent(kind, value) {
    const {impact_g: impact, cry_p2p: cry} = store.thresholds;
    if (kind === 'motion') return finite(impact) && impact > 1 ? Math.abs(value - 1) / (impact - 1) * 100 : null;
    return finite(cry) && cry > 0 ? value / cry * 100 : null;
  }

  /* [time, value] points inside the span, split wherever readings stopped. The last point is interpolated to `now`. */
  function segments(index, now, span, convert = value => value) {
    const from = now - span, groups = [];
    let group = null, previous = null;
    for (const sample of store.samples) {
      const raw = sample[index];
      if (raw === null) continue;
      const value = convert(raw);
      if (value === null) continue;
      const time = sample[0];
      if (time > now) {
        if (group && previous && time - previous[0] <= BREAK_MS) group.push([now, previous[1] + (value - previous[1]) * (now - previous[0]) / (time - previous[0])]);
        break;
      }
      if (time >= from - BREAK_MS) {
        if (!group || time - previous[0] > BREAK_MS) {group = []; groups.push(group);}
        group.push([time, value]);
      }
      previous = [time, value];
    }
    return groups.filter(points => points.length > 1);
  }

  function prepare(canvas) {
    const ratio = Math.min(window.devicePixelRatio || 1, 2), width = Math.round(canvas.clientWidth * ratio), height = Math.round(canvas.clientHeight * ratio);
    if (!width || !height) return null;
    if (canvas.width !== width || canvas.height !== height) {canvas.width = width; canvas.height = height;}
    const context = canvas.getContext('2d');
    context.clearRect(0, 0, width, height);
    return {context, ratio, width, height};
  }

  /* Ease the vertical range toward its target so the graph rescales smoothly instead of jumping. */
  function eased(canvas, low, high) {
    const current = store.ranges.get(canvas);
    const next = !current || reducedMotion() ? [low, high] : [current[0] + (low - current[0]) * 0.08, current[1] + (high - current[1]) * 0.08];
    store.ranges.set(canvas, next);
    return next;
  }

  function trace(context, points, x, y) {
    context.moveTo(x(points[0][0]), y(points[0][1]));
    for (let i = 1; i < points.length; i++) {
      const ax = x(points[i - 1][0]), ay = y(points[i - 1][1]), bx = x(points[i][0]), by = y(points[i][1]);
      context.quadraticCurveTo(ax, ay, (ax + bx) / 2, (ay + by) / 2);
    }
    const last = points[points.length - 1];
    context.lineTo(x(last[0]), y(last[1]));
  }

  function drawSpark(canvas, now) {
    const series = SERIES[canvas.dataset.spark], surface = series && prepare(canvas);
    if (!surface) return;
    const {context, ratio, width, height} = surface, groups = segments(series.index, now, SPARK_MS);
    if (!groups.length) {store.ranges.delete(canvas); return;}
    const values = groups.flat().map(point => point[1]);
    let low = Math.min(...values), high = Math.max(...values);
    if (series.zero) {low = 0; high = Math.max(series.floor, high * (1 + series.pad));}
    else {
      const middle = finite(series.centre) ? series.centre : (low + high) / 2, half = Math.max(series.floor / 2, high - middle + series.pad, middle - low + series.pad);
      low = middle - half; high = middle + half;
    }
    [low, high] = eased(canvas, low, high);
    const top = 6 * ratio, bottom = height - 2 * ratio;
    const x = time => (time - (now - SPARK_MS)) / SPARK_MS * width;
    const y = value => bottom - (Math.min(high, Math.max(low, value)) - low) / (high - low) * (bottom - top);
    const fill = context.createLinearGradient(0, top, 0, height);
    fill.addColorStop(0, series.color + '59'); fill.addColorStop(1, series.color + '00');
    for (const points of groups) {
      context.beginPath(); trace(context, points, x, y);
      context.lineTo(x(points[points.length - 1][0]), height); context.lineTo(x(points[0][0]), height); context.closePath();
      context.fillStyle = fill; context.fill();
      context.beginPath(); trace(context, points, x, y);
      context.lineWidth = 2 * ratio; context.lineJoin = 'round'; context.strokeStyle = series.color; context.stroke();
    }
    const head = groups[groups.length - 1].at(-1);
    if (now - head[0] < BREAK_MS) {
      const hx = Math.min(x(head[0]), width - 5 * ratio), hy = y(head[1]), wave = reducedMotion() ? 0.5 : (now % 1600) / 1600;
      context.beginPath(); context.arc(hx, hy, (4 + wave * 7) * ratio, 0, Math.PI * 2); context.fillStyle = series.color; context.globalAlpha = 0.28 * (1 - wave); context.fill(); context.globalAlpha = 1;
      context.beginPath(); context.arc(hx, hy, 3.2 * ratio, 0, Math.PI * 2); context.fillStyle = '#fff'; context.fill();
      context.lineWidth = 2 * ratio; context.strokeStyle = series.color; context.stroke();
    }
  }

  function drawChart(canvas, now) {
    const surface = prepare(canvas);
    if (!surface) return;
    const {context, ratio, width, height} = surface, style = getComputedStyle(canvas);
    const ink = style.color, grid = style.getPropertyValue('--grid').trim() || 'rgba(120,140,128,.28)';
    const lines = {motion: segments(1, now, CHART_MS, value => percent('motion', value)), sound: segments(2, now, CHART_MS, value => percent('sound', value))};
    // The axis follows the readings (never below 40) so a quiet room is still readable; 100 is the alert level.
    const peak = Math.max(0, ...Object.values(lines).flat(3).filter((_, i) => i % 2 === 1));
    const [, top] = eased(canvas, 0, Math.max(40, Math.ceil(peak * 1.25 / 20) * 20));
    const stride = top <= 60 ? 10 : top <= 130 ? 25 : 50;
    const left = 38 * ratio, right = width - 10 * ratio, floor = height - 24 * ratio, ceiling = 12 * ratio;
    const x = time => left + (time - (now - CHART_MS)) / CHART_MS * (right - left);
    const y = value => floor - Math.min(top, Math.max(0, value)) / top * (floor - ceiling);
    context.font = `${10.5 * ratio}px Manrope,system-ui,sans-serif`; context.textBaseline = 'middle'; context.lineWidth = 1;
    for (let level = 0; level <= top + 0.5; level += stride) {
      const py = Math.round(y(level)) + .5;
      context.beginPath(); context.setLineDash(level ? [5 * ratio, 5 * ratio] : []); context.strokeStyle = grid; context.moveTo(left, py); context.lineTo(right, py); context.stroke();
      context.fillStyle = ink; context.textAlign = 'right'; context.fillText(String(level), left - 9 * ratio, py);
    }
    context.setLineDash([]); context.textAlign = 'center'; context.textBaseline = 'top';
    for (let ago = 60; ago >= 0; ago -= 15) context.fillText(ago ? `${ago}s ago` : 'now', Math.min(right - 12 * ratio, Math.max(left + 18 * ratio, x(now - ago * 1000))), floor + 8 * ratio);
    const alert = Math.round(y(100)) + .5;
    if (top >= 100) {
    context.beginPath(); context.setLineDash([3 * ratio, 4 * ratio]); context.strokeStyle = '#e0412b'; context.globalAlpha = .7; context.moveTo(left, alert); context.lineTo(right, alert); context.stroke();
    context.setLineDash([]); context.globalAlpha = 1; context.fillStyle = '#e0412b'; context.textAlign = 'right'; context.textBaseline = 'bottom'; context.fillText('alert level', right, alert - 3 * ratio);
    }
    context.setLineDash([]); context.globalAlpha = 1;

    context.save(); context.beginPath(); context.rect(left, 0, right - left, height); context.clip();
    for (const [kind, groups] of Object.entries(lines)) {
      const color = CHART[kind], fill = context.createLinearGradient(0, ceiling, 0, floor);
      fill.addColorStop(0, color + '2e'); fill.addColorStop(1, color + '00');
      for (const points of groups) {
        context.beginPath(); trace(context, points, x, y);
        context.lineTo(x(points[points.length - 1][0]), floor); context.lineTo(x(points[0][0]), floor); context.closePath(); context.fillStyle = fill; context.fill();
        context.beginPath(); trace(context, points, x, y);
        context.lineWidth = 2.2 * ratio; context.lineJoin = 'round'; context.lineCap = 'round'; context.strokeStyle = color; context.stroke();
      }
    }
    context.restore();
    for (const [kind, groups] of Object.entries(lines)) {
      const head = groups.length ? groups[groups.length - 1].at(-1) : null;
      if (!head || now - head[0] >= BREAK_MS) continue;
      context.beginPath(); context.arc(x(head[0]), y(head[1]), 4 * ratio, 0, Math.PI * 2); context.fillStyle = '#fff'; context.fill();
      context.lineWidth = 2.2 * ratio; context.strokeStyle = CHART[kind]; context.stroke();
    }
  }

  function drawAll() {
    const now = renderTime(), sparks = document.querySelectorAll('canvas[data-spark]'), charts = document.querySelectorAll('canvas[data-chart]');
    sparks.forEach(canvas => drawSpark(canvas, now));
    charts.forEach(canvas => drawChart(canvas, now));
    return sparks.length + charts.length;
  }

  function loop() {
    store.frame = 0;
    if (document.hidden || !drawAll()) return;  // restarted by the next snapshot or view change
    store.frame = requestAnimationFrame(loop);
  }

  function start() {
    if (typeof document === 'undefined') return;
    if (reducedMotion()) {drawAll(); return;}
    if (!store.frame && typeof requestAnimationFrame === 'function') store.frame = requestAnimationFrame(loop);
  }

  /* Four-bar signal icon; `quality` is the gateway's label for the last RSSI reading. */
  function bars(quality, size = 16) {
    const lit = ({excellent: 4, good: 3, fair: 2, weak: 1})[quality] || 0;
    const tone = lit >= 3 ? 'var(--green)' : lit === 2 ? 'var(--amber)' : lit === 1 ? 'var(--red)' : 'var(--border)';
    const rects = [0, 1, 2, 3].map(i => `<rect x="${1 + i * 5.5}" y="${15 - (i + 1) * 3.5}" width="3.6" height="${(i + 1) * 3.5}" rx="1" fill="${i < lit ? tone : 'var(--border)'}"/>`).join('');
    return `<svg class="signal-bars" width="${size * 1.4}" height="${size}" viewBox="0 0 23 16" aria-hidden="true">${rects}</svg>`;
  }

  return Object.freeze({clean, merge, ingest, start, bars, percent, segments, store});
})();

if (typeof module !== 'undefined' && module.exports) module.exports = LiveSignals;
