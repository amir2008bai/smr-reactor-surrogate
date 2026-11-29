/* SMR · 3-D reactor tube.
 *
 * A software 3-D renderer on a plain 2-D canvas: no WebGL, no libraries, no
 * network. The tube is a cutaway cylinder painted with the simulator's own
 * axial field, so the visitor can rotate it with a mouse or a finger.
 *
 *   var view = SMR3D.mount(element, window.SMR, {});
 *   view.setVariable('T');      // 'T' | 'CH4' | 'H2O' | 'CO' | 'CO2' | 'H2'
 *   view.setSnapshot(12);       // index into SMR.transient.t, or null = steady
 *   view.range();               // {min, max, unit, decimals, variable}
 *   view.resetView();
 */
(function () {
  'use strict';

  var TAU = Math.PI * 2;
  var CUT = 1.95;               // radians of shell removed, centred on +Y
  var NTH = 44;                // facets around the circumference
  var NZ = 40;                 // facets along the bed
  var PITCH_LIMIT = 1.25;
  var DPR_MAX = 2;

  var RAMP_T = [[0, '#0f2c52'], [0.35, '#1d6fa8'], [0.6, '#22d3ee'], [0.82, '#fbbf24'], [1, '#fb7185']];
  var SPECIES_EDGE = { CH4: '#fb7185', H2O: '#38bdf8', CO: '#a78bfa', CO2: '#fbbf24', H2: '#34d399' };

  function hexToRgb(hex) {
    var n = parseInt(hex.slice(1), 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }

  function buildStops(list) {
    return list.map(function (s) { return [s[0], hexToRgb(s[1])]; });
  }

  var STOPS_T = buildStops(RAMP_T);
  var SPECIES_STOPS = {};
  Object.keys(SPECIES_EDGE).forEach(function (k) {
    var edge = hexToRgb(SPECIES_EDGE[k]);
    var panel = hexToRgb('#0b1322');
    var mid = [
      Math.round(panel[0] * 0.45 + edge[0] * 0.55),
      Math.round(panel[1] * 0.45 + edge[1] * 0.55),
      Math.round(panel[2] * 0.45 + edge[2] * 0.55)
    ];
    SPECIES_STOPS[k] = [[0, panel], [0.5, mid], [1, edge]];
  });

  function sampleRamp(stops, t) {
    t = Math.min(1, Math.max(0, t));
    for (var i = 1; i < stops.length; i++) {
      if (t <= stops[i][0]) {
        var a = stops[i - 1], b = stops[i];
        var f = (t - a[0]) / ((b[0] - a[0]) || 1);
        return [
          a[1][0] + (b[1][0] - a[1][0]) * f,
          a[1][1] + (b[1][1] - a[1][1]) * f,
          a[1][2] + (b[1][2] - a[1][2]) * f
        ];
      }
    }
    return stops[stops.length - 1][1];
  }

  function rotPoint(p, cy, sy, cp, sp) {
    // yaw about Y, then pitch about X
    var x = p[0] * cy + p[2] * sy;
    var z = -p[0] * sy + p[2] * cy;
    var y = p[1] * cp - z * sp;
    var z2 = p[1] * sp + z * cp;
    return [x, y, z2];
  }

  function mount(host, S, opts) {
    opts = opts || {};
    if (!host || !S || !S.steady || !S.transient) return null;

    var st = S.steady, tr = S.transient;
    var NZD = st.z.length;
    var AXIS = 3.3;                            // world length of the drawn tube
    var RAD = 0.31;                            // outer radius
    var RIN = RAD * 0.86;                      // inner wall of the cutaway

    var canvas = document.createElement('canvas');
    canvas.className = 'viewer3d-canvas';
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label',
      'Rotatable 3-D model of the reformer tube with a quarter of the wall cut away, coloured by the axial field.');
    canvas.setAttribute('tabindex', '0');
    host.appendChild(canvas);
    var ctx = canvas.getContext('2d');

    var varKey = opts.variable || 'T';
    var snapshot = null;
    var yaw = 0.5, pitch = 0.78, dist = 4.9;
    var dragging = false, lastX = 0, lastY = 0;
    var autoRotate = true, raf = null, lastDraw = 0;
    var W = 800, H = 420, dpr = 1;

    var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce) autoRotate = false;

    function series() {
      if (varKey === 'T') {
        return snapshot == null
          ? { values: st.T, unit: 'K', decimals: 0 }
          : { values: tr.T[snapshot], unit: 'K', decimals: 0 };
      }
      return snapshot == null
        ? { values: st.species[varKey], unit: '%', decimals: 1 }
        : { values: tr.species[varKey][snapshot], unit: '%', decimals: 1 };
    }

    function limits() {
      // one range across steady and every snapshot, so a colour keeps its
      // meaning while the visitor scrubs time
      var lo = Infinity, hi = -Infinity;
      function scan(arr) {
        for (var i = 0; i < arr.length; i++) {
          if (arr[i] < lo) lo = arr[i];
          if (arr[i] > hi) hi = arr[i];
        }
      }
      if (varKey === 'T') {
        scan(st.T);
        for (var i = 0; i < tr.T.length; i++) scan(tr.T[i]);
      } else {
        scan(st.species[varKey]);
        for (var j = 0; j < tr.species[varKey].length; j++) scan(tr.species[varKey][j]);
      }
      if (!isFinite(lo)) { lo = 0; hi = 1; }
      if (hi - lo < 1e-9) hi = lo + 1;
      return { min: lo, max: hi };
    }

    function colorAt(v, lim) {
      var t = (v - lim.min) / (lim.max - lim.min);
      return varKey === 'T' ? sampleRamp(STOPS_T, t) : sampleRamp(SPECIES_STOPS[varKey], t);
    }

    function resize() {
      var rect = host.getBoundingClientRect ? host.getBoundingClientRect() : null;
      var w = Math.max(240, Math.round((rect && rect.width) || host.clientWidth || 640));
      var h = Math.round(Math.max(240, Math.min(460, w * 0.55)));
      dpr = Math.min(DPR_MAX, window.devicePixelRatio || 1);
      W = w; H = h;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      canvas.style.width = w + 'px';
      canvas.style.height = h + 'px';
      draw();
    }

    function project(p, cy, sy, cp, sp) {
      var v = rotPoint(p, cy, sy, cp, sp);
      var depth = dist - v[2];
      if (depth < 0.05) return null;
      var f = 1.42 * Math.min(W, H);
      return { x: W / 2 + (v[0] * f) / depth, y: H * 0.52 - (v[1] * f) / depth, z: depth };
    }

    function draw() {
      var lim = limits();
      var cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);

      var bg = ctx.createRadialGradient
        ? ctx.createRadialGradient(W * 0.5, H * 0.5, 12, W * 0.5, H * 0.5, Math.max(W, H) * 0.66)
        : null;
      if (bg) {
        bg.addColorStop(0, '#111d33');
        bg.addColorStop(1, '#070b16');
        ctx.fillStyle = bg;
        ctx.fillRect(0, 0, W, H);
      }

      var faces = [];
      var xs = [], ringY = [], ringZ = [], ringYi = [], ringZi = [];
      for (var i = 0; i <= NZ; i++) xs.push(-AXIS / 2 + (AXIS * i) / NZ);
      for (var j = 0; j <= NTH; j++) {
        var th = (TAU * j) / NTH;
        ringY.push(RAD * Math.cos(th));
        ringZ.push(RAD * Math.sin(th));
        ringYi.push(RIN * Math.cos(th));
        ringZi.push(RIN * Math.sin(th));
      }

      var LGT = [-0.34, 0.74, 0.58];
      var ln = Math.sqrt(LGT[0] * LGT[0] + LGT[1] * LGT[1] + LGT[2] * LGT[2]);
      LGT = [LGT[0] / ln, LGT[1] / ln, LGT[2] / ln];

      function nodeIndex(k) { return Math.round((k * (NZD - 1)) / NZ); }
      function fieldMid(a) {
        var vi = (nodeIndex(a) + nodeIndex(a + 1)) / 2;
        var i0 = Math.floor(vi), i1 = Math.ceil(vi), ft = vi - i0;
        var s = series().values;
        return s[i0] + (s[i1] - s[i0]) * ft;
      }
      function addFace(pts, rgb, shade, depth) {
        if (!pts[0] || !pts[1] || !pts[2] || !pts[3]) return;
        faces.push({ pts: pts, rgb: rgb, shade: shade, depth: depth });
      }

      var cutA = CUT / 2, cutB = TAU - CUT / 2;

      for (var a = 0; a < NZ; a++) {
        var x0 = xs[a], x1 = xs[a + 1];
        var rgbMid = colorAt(fieldMid(a), lim);
        for (var b = 0; b < NTH; b++) {
          var th0 = (TAU * b) / NTH, th1 = (TAU * (b + 1)) / NTH;
          if (th0 >= cutB || th1 <= cutA) continue;      // the removed wedge
          var midTh = (th0 + th1) / 2;

          // outer wall
          var n = rotPoint([0, Math.cos(midTh), Math.sin(midTh)], cy, sy, cp, sp);
          var shade = 0.30 + 0.72 * Math.max(0, n[0] * LGT[0] + n[1] * LGT[1] + n[2] * LGT[2]);
          var o0 = project([x0, ringY[b], ringZ[b]], cy, sy, cp, sp);
          var o1 = project([x1, ringY[b], ringZ[b]], cy, sy, cp, sp);
          var o2 = project([x1, ringY[b + 1], ringZ[b + 1]], cy, sy, cp, sp);
          var o3 = project([x0, ringY[b + 1], ringZ[b + 1]], cy, sy, cp, sp);
          if (o0 && o1 && o2 && o3) addFace([o0, o1, o2, o3], rgbMid, shade, (o0.z + o1.z + o2.z + o3.z) / 4);

          // inner wall of the cutaway, lit from the opposite side
          var shadeIn = 0.62 + 0.34 * Math.max(0, -(n[0] * LGT[0] + n[1] * LGT[1] + n[2] * LGT[2]));
          var i0p = project([x0, ringYi[b], ringZi[b]], cy, sy, cp, sp);
          var i1p = project([x1, ringYi[b], ringZi[b]], cy, sy, cp, sp);
          var i2p = project([x1, ringYi[b + 1], ringZi[b + 1]], cy, sy, cp, sp);
          var i3p = project([x0, ringYi[b + 1], ringZi[b + 1]], cy, sy, cp, sp);
          if (i0p && i1p && i2p && i3p) addFace([i0p, i1p, i2p, i3p], rgbMid, shadeIn, (i0p.z + i1p.z + i2p.z + i3p.z) / 4);
        }
      }

      // the two radial cut faces, annulus shaped
      [cutA, cutB].forEach(function (th) {
        var oy = RAD * Math.cos(th), oz = RAD * Math.sin(th);
        var iy = RIN * Math.cos(th), iz = RIN * Math.sin(th);
        for (var a = 0; a < NZ; a++) {
          var rgb = colorAt(fieldMid(a), lim);
          addFace([
            project([xs[a], iy, iz], cy, sy, cp, sp),
            project([xs[a + 1], iy, iz], cy, sy, cp, sp),
            project([xs[a + 1], oy, oz], cy, sy, cp, sp),
            project([xs[a], oy, oz], cy, sy, cp, sp)
          ], rgb, 0.9, 0);
        }
      });

      // end annuli, so the tube reads as a solid body from either end
      [-AXIS / 2, AXIS / 2].forEach(function (x, side) {
        var vv = series().values;
        var rgb = colorAt(side === 0 ? vv[0] : vv[vv.length - 1], lim);
        var shade = side === 0 ? 0.55 : 0.7;
        for (var b = 0; b < NTH; b++) {
          var o0 = project([x, ringY[b], ringZ[b]], cy, sy, cp, sp);
          var o1 = project([x, ringY[b + 1], ringZ[b + 1]], cy, sy, cp, sp);
          var i0p = project([x, ringYi[b], ringZi[b]], cy, sy, cp, sp);
          var i1p = project([x, ringYi[b + 1], ringZi[b + 1]], cy, sy, cp, sp);
          if (o0 && o1 && i1p && i0p) addFace([o0, o1, i1p, i0p], rgb, shade, (o0.z + o1.z + i0p.z + i1p.z) / 4);
        }
      });

      faces.sort(function (p, q) { return q.depth - p.depth; });

      for (var f = 0; f < faces.length; f++) {
        var face = faces[f];
        var c = face.rgb;
        var fill = 'rgb(' + Math.round(Math.min(255, c[0] * face.shade)) + ',' +
          Math.round(Math.min(255, c[1] * face.shade)) + ',' +
          Math.round(Math.min(255, c[2] * face.shade)) + ')';
        var pts = face.pts;
        ctx.beginPath();
        ctx.moveTo(pts[0].x, pts[0].y);
        for (var p = 1; p < pts.length; p++) ctx.lineTo(pts[p].x, pts[p].y);
        ctx.closePath();
        ctx.fillStyle = fill;
        ctx.fill();
        ctx.strokeStyle = fill;          // same-colour hairline hides facet seams
        ctx.lineWidth = 0.7;
        ctx.stroke();
      }

      // bright contour along both cut edges: the classic sectioned-model cue
      ctx.strokeStyle = 'rgba(226,236,250,0.45)';
      ctx.lineWidth = 1.1;
      [cutA, cutB].forEach(function (th) {
        [RAD, RIN].forEach(function (r) {
          var yy = r * Math.cos(th), zz = r * Math.sin(th);
          ctx.beginPath();
          var started = false;
          for (var k = 0; k <= NZ; k++) {
            var pt = project([xs[k], yy, zz], cy, sy, cp, sp);
            if (!pt) { started = false; continue; }
            if (!started) { ctx.moveTo(pt.x, pt.y); started = true; } else ctx.lineTo(pt.x, pt.y);
          }
          ctx.stroke();
        });
      });

      // annotations kept clear of the body
      ctx.font = '10px Consolas, Menlo, monospace';
      ctx.fillStyle = '#8fa3c8';
      ctx.textAlign = 'right';
      ctx.textBaseline = 'middle';
      var left = project([-AXIS / 2 - 0.16, -RAD * 1.35, 0], cy, sy, cp, sp);
      if (left) ctx.fillText('inlet', left.x, left.y);
      var right = project([AXIS / 2 + 0.16, -RAD * 1.35, 0], cy, sy, cp, sp);
      ctx.textAlign = 'left';
      if (right) ctx.fillText('outlet', right.x, right.y);
      ctx.textAlign = 'center';
      ctx.fillStyle = '#7c8db5';
      ctx.fillText(st.z[0].toFixed(0) + '–' + st.z[NZD - 1].toFixed(0) + ' m catalyst bed · drag to orbit', W / 2, 15);
    }

    function loop(ts) {
      raf = window.requestAnimationFrame(loop);
      if (dragging) return;
      if (!autoRotate) { stopLoop(); return; }
      if (ts - lastDraw < 42) return;
      lastDraw = ts;
      yaw += 0.0035;
      draw();
    }

    function startLoop() {
      if (raf != null || reduce || !autoRotate) return;
      raf = window.requestAnimationFrame(loop);
    }

    function stopLoop() {
      if (raf != null) { window.cancelAnimationFrame(raf); raf = null; }
    }

    function pointerDown(ev) {
      dragging = true;
      lastX = ev.clientX || 0;
      lastY = ev.clientY || 0;
      autoRotate = false;
      stopLoop();
      if (canvas.setPointerCapture && ev.pointerId != null) {
        try { canvas.setPointerCapture(ev.pointerId); } catch (e) { /* ignore */ }
      }
    }

    function pointerMove(ev) {
      if (!dragging) return;
      var x = ev.clientX || 0, y = ev.clientY || 0;
      yaw += (x - lastX) * 0.008;
      pitch = Math.max(-PITCH_LIMIT, Math.min(PITCH_LIMIT, pitch + (y - lastY) * 0.006));
      lastX = x; lastY = y;
      draw();
      if (ev.preventDefault) ev.preventDefault();
    }

    function pointerUp() { dragging = false; }

    function wheel(ev) {
      dist = Math.max(2.9, Math.min(9, dist + (ev.deltaY || 0) * 0.0016));
      draw();
      if (ev.preventDefault) ev.preventDefault();
    }

    function keyDown(ev) {
      var k = ev.key;
      if (k === 'ArrowLeft') yaw -= 0.12;
      else if (k === 'ArrowRight') yaw += 0.12;
      else if (k === 'ArrowUp') pitch = Math.min(PITCH_LIMIT, pitch + 0.08);
      else if (k === 'ArrowDown') pitch = Math.max(-PITCH_LIMIT, pitch - 0.08);
      else if (k === '+' || k === '=') dist = Math.max(2.9, dist - 0.35);
      else if (k === '-') dist = Math.min(9, dist + 0.35);
      else if (k === '0') { resetView(); return; }
      else return;
      autoRotate = false;
      stopLoop();
      draw();
      if (ev.preventDefault) ev.preventDefault();
    }

    function resetView() {
      yaw = 0.5; pitch = 0.78; dist = 4.9;
      autoRotate = !reduce;
      draw();
      startLoop();
    }

    canvas.addEventListener('pointerdown', pointerDown);
    canvas.addEventListener('pointermove', pointerMove);
    canvas.addEventListener('pointerup', pointerUp);
    canvas.addEventListener('pointercancel', pointerUp);
    canvas.addEventListener('pointerleave', pointerUp);
    canvas.addEventListener('wheel', wheel, { passive: false });
    canvas.addEventListener('keydown', keyDown);
    canvas.addEventListener('dblclick', resetView);

    var ro = null;
    if (window.ResizeObserver) {
      ro = new window.ResizeObserver(function () { resize(); });
      ro.observe(host);
    } else {
      window.addEventListener('resize', resize);
    }

    function refresh() {
      draw();
      startLoop();
    }

    resize();
    startLoop();

    return {
      canvas: canvas,
      setVariable: function (k) { varKey = k; refresh(); },
      setSnapshot: function (i) {
        snapshot = (i == null) ? null : Math.max(0, Math.min(tr.t.length - 1, i | 0));
        refresh();
      },
      resetView: resetView,
      cssGradient: function () {
        var stops = varKey === 'T' ? STOPS_T : SPECIES_STOPS[varKey];
        return 'linear-gradient(90deg,' + stops.map(function (s) {
          var c = s[1];
          return 'rgb(' + c[0] + ',' + c[1] + ',' + c[2] + ') ' + Math.round(s[0] * 100) + '%';
        }).join(',') + ')';
      },
      range: function () {
        var lim = limits();
        var s = series();
        var scale = s.unit === '%' ? 100 : 1;
        return {
          variable: varKey,
          unit: s.unit,
          decimals: s.decimals,
          min: lim.min * scale,
          max: lim.max * scale
        };
      },
      destroy: function () {
        stopLoop();
        if (ro) ro.disconnect();
        if (canvas.parentNode) canvas.parentNode.removeChild(canvas);
      }
    };
  }

  window.SMR3D = { mount: mount };
})();
