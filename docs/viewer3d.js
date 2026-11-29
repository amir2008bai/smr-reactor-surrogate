/* SMR · 3-D reformer tube in its firebox.
 *
 * A software 3-D renderer on a plain 2-D canvas: no WebGL, no libraries, no
 * network. The model is a top-fired steam-methane reformer tube: a vertical
 * catalyst-filled tube standing in a refractory firebox, with burner flames
 * along its length and a wedge of the wall cut away to show the packed bed,
 * which is painted with the simulator's own axial field.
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
  var PITCH_LIMIT = 1.2;
  var DPR_MAX = 2;

  /* ---- scene dimensions, in arbitrary world units ---------------------- */

  var Y_B = -1.45, Y_T = 1.45;            // tube ends (also the firebox roof/floor)
  var TUBE_H = Y_T - Y_B;
  var RO = 0.44;                          // tube outer radius (exaggerated: a real
  var RW = 0.055;                         // 0.1 m tube on a 10 m length is a needle)
  var RI = RO - RW;                       // inner radius = catalyst bed
  var FLANGE_R = 0.58, FLANGE_H = 0.16;
  var PIPE_R = 0.15, PIPE_X = 0.95, PIPE_Y = 1.76;

  var NTH = 36;                           // facets around the tube (10° each)
  var NZ = 32;                            // facets along the bed
  var TH0 = Math.PI / NTH;                // half-facet phase: puts a facet edge
  var CUT_FROM = 3, CUT_TO = 15;          // on 30° and 150°, a 120° bed window

  var WALL_Z = -1.00;                     // back wall of the firebox
  var WALL_X = 1.58;                      // side walls
  var FRONT_Z = 0.26;

  var BURNER_X = 0.93, BURNER_Z = -0.44, BURNER_Y = Y_T - 0.14;

  /* ---- colour ---------------------------------------------------------- */

  // thermal (incandescent) ramp: cold catalyst is dull, hot catalyst glows
  var RAMP_T = [[0, '#2b1b46'], [0.30, '#7a2c58'], [0.55, '#c2452f'],
    [0.78, '#f08a24'], [1, '#ffe6a3']];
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

  var STEEL = hexToRgb('#78849b');        // unheated tube metal
  var STEEL_HOT = hexToRgb('#a3927f');    // cut face, catching the furnace glow
  var STEEL_DARK = hexToRgb('#4d5666');   // burners, fittings
  var REFRACT = hexToRgb('#4b3327');      // refractory brick
  var PELLET = hexToRgb('#5f6a7e');       // catalyst carrier

  var LGT = norm([-0.46, 0.60, 0.66]);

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

  function mix(a, b, t) {
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  }

  function css(c, k, a) {
    k = k == null ? 1 : k;
    var r = Math.round(Math.min(255, Math.max(0, c[0] * k)));
    var g = Math.round(Math.min(255, Math.max(0, c[1] * k)));
    var b = Math.round(Math.min(255, Math.max(0, c[2] * k)));
    if (a != null && a < 0.999) {
      return 'rgba(' + r + ',' + g + ',' + b + ',' + Math.round(a * 100) / 100 + ')';
    }
    return 'rgb(' + r + ',' + g + ',' + b + ')';
  }

  /* ---- small vector helpers -------------------------------------------- */

  function norm(v) {
    var l = Math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) || 1;
    return [v[0] / l, v[1] / l, v[2] / l];
  }

  function hash3(a, b, c) {
    var h = Math.sin(a * 12.9898 + b * 78.233 + c * 37.719) * 43758.5453;
    return h - Math.floor(h);
  }

  function cross(a, b) {
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  }

  function rotPoint(p, cy, sy, cp, sp) {
    // yaw about Y, then pitch about X
    var x = p[0] * cy + p[2] * sy;
    var z = -p[0] * sy + p[2] * cy;
    var y = p[1] * cp - z * sp;
    var z2 = p[1] * sp + z * cp;
    return [x, y, z2];
  }

  /* ---- collision-free catalyst lattice (built once) -------------------- */

  var PELLET_STEP = 0.090;
  var PELLET_R = 0.050;
  var PELLETS = (function () {
    var out = [];
    var rows = Math.floor((TUBE_H - 0.16) / PELLET_STEP);
    var span = Math.ceil(RI / PELLET_STEP) + 1;
    var lim = (RI - PELLET_R * 0.55) * (RI - PELLET_R * 0.55);
    for (var iy = 0; iy <= rows; iy++) {
      var y = -TUBE_H / 2 + 0.10 + iy * PELLET_STEP;
      var shift = (iy % 2) ? PELLET_STEP * 0.5 : 0;
      for (var ix = -span; ix <= span; ix++) {
        for (var iz = -span + 1; iz <= span; iz++) {
          var x = ix * PELLET_STEP + shift;
          var z = iz * PELLET_STEP;
          if (x * x + z * z > lim) continue;
          if (z < -RI * 0.55) continue;      // keep the front half: the rest is hidden
          // deterministic jitter: a dumped bed is not a lattice
          var h1 = hash3(ix, iy, iz), h2 = hash3(iy + 11, iz + 7, ix + 3), h3 = hash3(iz + 5, ix + 19, iy + 23);
          var jx = x + (h1 - 0.5) * PELLET_STEP * 0.55;
          var jz = z + (h2 - 0.5) * PELLET_STEP * 0.55;
          var jy = y + (h3 - 0.5) * PELLET_STEP * 0.45;
          if (jx * jx + jz * jz > lim) continue;
          out.push([jx, jy, jz, PELLET_R * (0.82 + 0.36 * h1)]);
        }
      }
    }
    return out;
  })();

  function mount(host, S, opts) {
    opts = opts || {};
    if (!host || !S || !S.steady || !S.transient) return null;

    var st = S.steady, tr = S.transient;
    var NZD = st.z.length;

    var canvas = document.createElement('canvas');
    canvas.className = 'viewer3d-canvas';
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label',
      'Rotatable 3-D reformer tube standing in a refractory firebox: burner flames ' +
      'run down the outside, a wedge of the wall is cut away to show the catalyst ' +
      'pellets coloured by the axial field.');
    canvas.setAttribute('tabindex', '0');
    host.appendChild(canvas);
    var ctx = canvas.getContext('2d');

    var varKey = opts.variable || 'T';
    var snapshot = null;
    var animT = 0;                 // seconds of animation time, drives flame flicker
    var yaw = 0.15, pitch = 0.20, dist = 5.7;
    var dragging = false, lastX = 0, lastY = 0;
    var autoRotate = true, raf = null, lastDraw = 0;
    var sway = 0, yawBase = yaw;   // drift a little around the front, never behind the wall
    var W = 800, H = 470, dpr = 1;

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

    function fieldAtY(y) {
      var s = series().values;
      var t = (y - Y_B) / TUBE_H;                 // 0 at the inlet end
      var vi = Math.min(s.length - 1, Math.max(0, t * (s.length - 1)));
      var i0 = Math.floor(vi), i1 = Math.min(s.length - 1, i0 + 1);
      return s[i0] + (s[i1] - s[i0]) * (vi - i0);
    }

    // canvas gradients, with a flat-colour fallback for contexts that lack them
    function vGrad(y0, y1, stops) {
      if (!ctx.createLinearGradient) return null;
      var g = ctx.createLinearGradient(0, y0, 0, y1);
      for (var i = 0; i < stops.length; i++) g.addColorStop(stops[i][0], stops[i][1]);
      return g;
    }

    function cGrad(cx, cy, r, stops) {
      if (!ctx.createRadialGradient) return null;
      var g = ctx.createRadialGradient(cx, cy, 0, cx, cy, Math.max(1, r));
      for (var i = 0; i < stops.length; i++) g.addColorStop(stops[i][0], stops[i][1]);
      return g;
    }

    function resize() {
      var rect = host.getBoundingClientRect ? host.getBoundingClientRect() : null;
      var w = Math.max(240, Math.round((rect && rect.width) || host.clientWidth || 640));
      var h = Math.round(Math.max(300, Math.min(520, w * 0.72)));
      dpr = Math.min(DPR_MAX, window.devicePixelRatio || 1);
      W = w; H = h;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      canvas.style.width = w + 'px';
      canvas.style.height = h + 'px';
      draw();
    }

    /* ---- one frame ------------------------------------------------------ */

    function draw() {
      var lim = limits();
      var cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
      var f = 1.20 * Math.min(W, H);

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);

      var bg = ctx.createRadialGradient
        ? ctx.createRadialGradient(W * 0.5, H * 0.46, 20, W * 0.5, H * 0.46, Math.max(W, H) * 0.7)
        : null;
      if (bg) {
        bg.addColorStop(0, '#141d2e');
        bg.addColorStop(1, '#070a12');
        ctx.fillStyle = bg;
        ctx.fillRect(0, 0, W, H);
      }

      var faces = [];

      function project(p) {
        var v = rotPoint(p, cy, sy, cp, sp);
        var depth = dist - v[2];
        if (depth < 0.1) return null;
        return { x: W / 2 + (v[0] * f) / depth, y: H * 0.5 - (v[1] * f) / depth, z: depth };
      }

      function depthOf(p) {
        return dist - rotPoint(p, cy, sy, cp, sp)[2];
      }

      function add(pts3, rgb, shade, at, alpha, grad) {
        var pr = [], d = 0;
        for (var i = 0; i < pts3.length; i++) {
          var q = project(pts3[i]);
          if (!q) return;
          pr.push(q);
          d += q.z;
        }
        faces.push({
          pts: pr, rgb: rgb,
          shade: shade == null ? 1 : shade,
          alpha: alpha == null ? 1 : alpha,
          grad: grad || null,
          depth: at != null ? at : d / pts3.length
        });
      }

      function shadeN(nw) {
        var n = rotPoint(nw, cy, sy, cp, sp);
        var d = n[0] * LGT[0] + n[1] * LGT[1] + n[2] * LGT[2];
        return 0.32 + 0.74 * Math.max(0, d);
      }

      function basisFor(u) {
        var h = Math.abs(u[1]) > 0.9 ? [1, 0, 0] : [0, 1, 0];
        var e1 = norm(cross(h, u));
        return [e1, cross(u, e1)];
      }

      function addCyl(A, B, r, segs, rgb, tone, caps) {
        var ax = [B[0] - A[0], B[1] - A[1], B[2] - A[2]];
        var len = Math.sqrt(ax[0] * ax[0] + ax[1] * ax[1] + ax[2] * ax[2]);
        if (len < 1e-6) return;
        var u = [ax[0] / len, ax[1] / len, ax[2] / len];
        var be = basisFor(u), e1 = be[0], e2 = be[1];
        var ring = [];
        for (var i = 0; i <= segs; i++) {
          var th = (TAU * i) / segs, ca = Math.cos(th), sa = Math.sin(th);
          ring.push([ca * e1[0] + sa * e2[0], ca * e1[1] + sa * e2[1], ca * e1[2] + sa * e2[2]]);
        }
        for (var k = 0; k < segs; k++) {
          var n0 = ring[k], n1 = ring[k + 1];
          var nm = [(n0[0] + n1[0]) / 2, (n0[1] + n1[1]) / 2, (n0[2] + n1[2]) / 2];
          var sh = shadeN(norm(nm)) * tone;
          add([
            [A[0] + n0[0] * r, A[1] + n0[1] * r, A[2] + n0[2] * r],
            [B[0] + n0[0] * r, B[1] + n0[1] * r, B[2] + n0[2] * r],
            [B[0] + n1[0] * r, B[1] + n1[1] * r, B[2] + n1[2] * r],
            [A[0] + n1[0] * r, A[1] + n1[1] * r, A[2] + n1[2] * r]
          ], rgb, sh);
        }
        if (caps) {
          [A, B].forEach(function (C, side) {
            var sgn = side === 0 ? -1 : 1;
            var nrm = [u[0] * sgn, u[1] * sgn, u[2] * sgn];
            var sh = shadeN(nrm) * tone;
            var poly = ring.slice(0, segs).map(function (nv) {
              return [C[0] + nv[0] * r, C[1] + nv[1] * r, C[2] + nv[2] * r];
            });
            add(poly, rgb, sh);
          });
        }
      }

      /* --- refractory firebox: brick back wall, side walls, floor, roof --- */

      var BROWS = 9, BCOLS = 6;
      var bh = (Y_T - Y_B) / BROWS, bw = (2 * WALL_X) / BCOLS;
      for (var r0 = 0; r0 < BROWS; r0++) {
        var off = (r0 % 2) ? bw * 0.5 : 0;
        for (var c0 = -1; c0 <= BCOLS; c0++) {
          var xa = Math.max(-WALL_X, -WALL_X + c0 * bw + off);
          var xb = Math.min(WALL_X, -WALL_X + (c0 + 1) * bw + off);
          if (xb - xa < 2e-3) continue;
          var y0 = Y_B + r0 * bh, y1 = y0 + bh;
          var yMid = (y0 + y1) / 2, xMid = (xa + xb) / 2;
          // bricks near the flames are baked brighter, and the wall darkens to
          // the floor: flat brown panels are what made the furnace look fake
          var dBurn = Math.min(
            Math.sqrt((xMid - BURNER_X) * (xMid - BURNER_X) * 1.5 + Math.pow(yMid - BURNER_Y + 0.55, 2)),
            Math.sqrt((xMid + BURNER_X) * (xMid + BURNER_X) * 1.5 + Math.pow(yMid - BURNER_Y + 0.55, 2))
          );
          var warm = Math.max(0, 1 - dBurn / 1.75) * 0.34;
          var tone = (0.74 + 0.28 * (((r0 * 7 + c0 * 3) % 5) / 4)) *
            (0.56 + 0.44 * (yMid - Y_B) / TUBE_H);
          add([[xa, y1, WALL_Z], [xb, y1, WALL_Z], [xb, y0, WALL_Z], [xa, y0, WALL_Z]],
            mix(REFRACT, hexToRgb('#d96a20'), warm), tone);
        }
      }
      [-WALL_X, WALL_X].forEach(function (x, i) {
        var zSpan = FRONT_Z - WALL_Z;
        for (var wr = 0; wr < BROWS; wr++) {
          var wy0 = Y_B + wr * bh, wy1 = wy0 + bh;
          for (var wc = 0; wc < 3; wc++) {
            var wz0 = WALL_Z + (zSpan * wc) / 3 + ((wr % 2) ? zSpan / 12 : 0);
            var wz1 = Math.min(FRONT_Z, WALL_Z + (zSpan * (wc + 1)) / 3 + ((wr % 2) ? zSpan / 12 : 0));
            if (wz1 - wz0 < 2e-3) continue;
            var wtone = ((i === 0 ? 0.62 : 0.48) + 0.10 * (((wr * 5 + wc * 2) % 4) / 3)) *
              (0.58 + 0.42 * (wy1 - Y_B) / TUBE_H);
            add([[x, wy1, wz0], [x, wy1, wz1], [x, wy0, wz1], [x, wy0, wz0]], REFRACT, wtone);
          }
        }
      });
      add([[-WALL_X, Y_B, WALL_Z], [WALL_X, Y_B, WALL_Z], [WALL_X, Y_B, FRONT_Z], [-WALL_X, Y_B, FRONT_Z]],
        mix(REFRACT, hexToRgb('#8a4a20'), 0.25), 0.44);
      add([[-WALL_X, Y_T, WALL_Z], [-0.50, Y_T, WALL_Z], [-0.50, Y_T, FRONT_Z], [-WALL_X, Y_T, FRONT_Z]],
        mix(REFRACT, hexToRgb('#c25a1c'), 0.30), 0.72);
      add([[0.50, Y_T, WALL_Z], [WALL_X, Y_T, WALL_Z], [WALL_X, Y_T, FRONT_Z], [0.50, Y_T, FRONT_Z]],
        mix(REFRACT, hexToRgb('#c25a1c'), 0.30), 0.72);

      /* --- heat filling the firebox --------------------------------------- */

      var fgY = Y_B + 0.60 * TUBE_H;
      var fgC = project([0, fgY, WALL_Z + 0.04]);
      if (fgC) {
        var fgPts = [], FG = 24;
        for (var fgi = 0; fgi < FG; fgi++) {
          var fga = (TAU * fgi) / FG;
          fgPts.push([Math.cos(fga) * 1.60, fgY + Math.sin(fga) * 1.80, WALL_Z + 0.04]);
        }
        add(fgPts, null, 1, depthOf([0, fgY, WALL_Z]) - 0.002, 1, {
          type: 'c', cx: fgC.x, cy: fgC.y, r: (1.85 * f) / fgC.z,
          stops: [[0, 'rgba(255,126,46,0.16)'], [0.5, 'rgba(198,80,26,0.07)'], [1, 'rgba(120,40,10,0)']]
        });
      }

      /* --- top-fired burners and their flames ----------------------------- */

      // a flame outline in the plane of the burner: two mirrored sides, tapering
      // to a point, with a slow sway; `len` and `wid` come from the flicker clock
      function flamePts(bx, yTop, len, wid, lean, segments, phase, seed) {
        var pts = [], N = segments, i, t, yy, rr, rag;
        var yBot = yTop - len;
        for (i = 0; i <= N; i++) {
          t = i / N;
          yy = yTop + (yBot - yTop) * t;
          // ragged, travelling pinch: the silhouette breathes instead of being a cone
          rag = 1 + 0.22 * Math.sin(t * 11 + phase + seed) * Math.sin(t * 4.3 - phase * 0.7);
          rr = wid * Math.pow(1 - t, 0.55) *
            (1 + 0.24 * Math.sin(Math.PI * Math.min(1, t * 1.15))) * rag;
          pts.push([bx - rr + lean * t * t, yy, BURNER_Z]);
        }
        for (i = N; i >= 0; i--) {
          t = i / N;
          yy = yTop + (yBot - yTop) * t;
          rag = 1 + 0.22 * Math.sin(t * 9.7 + phase * 1.3 - seed) * Math.sin(t * 3.7 + phase * 0.9);
          rr = wid * Math.pow(1 - t, 0.55) *
            (1 + 0.24 * Math.sin(Math.PI * Math.min(1, t * 1.15))) * rag;
          pts.push([bx + rr + lean * t * t, yy, BURNER_Z]);
        }
        return { pts: pts, yTop: yTop, yBot: yBot };
      }

      [-BURNER_X, BURNER_X].forEach(function (bx, bi) {
        addCyl([bx, Y_T + 0.06, BURNER_Z], [bx, BURNER_Y, BURNER_Z], 0.062, 10, STEEL_DARK, 1, false);

        // three detuned sines: cheap turbulence, no random, so it loops smoothly
        var ph = bi * 2.3;
        var f1 = Math.sin(animT * 5.1 + ph) * 0.5 + Math.sin(animT * 8.7 + ph * 1.7) * 0.3 +
          Math.sin(animT * 13.3 + ph) * 0.2;
        var f2 = Math.sin(animT * 6.7 + ph * 1.3) * 0.5 + Math.sin(animT * 11.1 + ph) * 0.5;

        // furnace light thrown on the refractory, pulsing with the flame
        var gCy = BURNER_Y - 0.40, gRx = 0.52, gRy = 0.74;
        var pulse = Math.round((0.80 + 0.20 * f1) * 100) / 100;
        var gpc = project([bx, gCy, BURNER_Z + 0.03]);
        if (gpc) {
          var ep = [], NG = 18;
          for (var gi2 = 0; gi2 < NG; gi2++) {
            var aa2 = (TAU * gi2) / NG;
            ep.push([bx + Math.cos(aa2) * gRx, gCy + Math.sin(aa2) * gRy, BURNER_Z + 0.03]);
          }
          add(ep, null, 1, depthOf([bx, gCy, BURNER_Z]) + 0.01, 1, {
            type: 'c', cx: gpc.x, cy: gpc.y, r: (gRy * f) / gpc.z * 1.25,
            stops: [
              [0, 'rgba(255,150,54,' + (0.30 * pulse) + ')'],
              [0.45, 'rgba(214,92,26,' + (0.15 * pulse) + ')'],
              [1, 'rgba(120,40,10,0)']
            ]
          });
        }

        var yTopF = BURNER_Y - 0.02;
        var lenF = (0.50 + 0.05 * f1) * TUBE_H;
        var widF = 0.105 * (1 + 0.07 * f2);
        var leanF = 0.035 * f2;
        var pA = animT * 2.2 + bi * 3.1;

        // soft halo: a wide, faint body around the flame kills the hard silhouette
        var halo = flamePts(bx, yTopF, lenF * 1.16, widF * 1.85, leanF * 1.5, 12, pA * 0.7, 0.8);
        var hT = project([bx, halo.yTop, BURNER_Z]);
        var hB = project([bx, halo.yBot, BURNER_Z]);
        if (hT && hB) {
          add(halo.pts, null, 1, depthOf([bx, (halo.yTop + halo.yBot) / 2, BURNER_Z]) + 0.01, 1, {
            type: 'v', y0: hT.y, y1: hB.y,
            stops: [
              [0, 'rgba(255,226,164,0.30)'],
              [0.35, 'rgba(252,164,52,0.18)'],
              [1, 'rgba(150,44,8,0)']
            ]
          });
        }

        // outer flame: yellow-white at the burner, fading out at the tip
        var outer = flamePts(bx, yTopF, lenF, widF, leanF, 14, pA, 0.35);
        var oT = project([bx, outer.yTop, BURNER_Z]);
        var oB = project([bx, outer.yBot, BURNER_Z]);
        if (oT && oB) {
          add(outer.pts, null, 1, depthOf([bx, (outer.yTop + outer.yBot) / 2, BURNER_Z]), 1, {
            type: 'v', y0: oT.y, y1: oB.y,
            stops: [
              [0, 'rgba(255,248,214,0.90)'],
              [0.14, 'rgba(255,208,112,0.86)'],
              [0.40, 'rgba(247,146,26,0.78)'],
              [0.72, 'rgba(186,56,10,0.42)'],
              [1, 'rgba(110,22,6,0)']
            ]
          });
        }

        // hot core, shorter and brighter
        var core = flamePts(bx, yTopF, lenF * 0.52, widF * 0.52, leanF * 0.7, 10, pA * 1.6, 1.1);
        var cT = project([bx, core.yTop, BURNER_Z]);
        var cB = project([bx, core.yBot, BURNER_Z]);
        if (cT && cB) {
          add(core.pts, null, 1, depthOf([bx, (core.yTop + core.yBot) / 2, BURNER_Z]) - 0.02, 1, {
            type: 'v', y0: cT.y, y1: cB.y,
            stops: [
              [0, 'rgba(255,255,244,0.95)'],
              [0.35, 'rgba(255,229,150,0.80)'],
              [1, 'rgba(255,170,60,0)']
            ]
          });
        }

        // cold blue root where the gas leaves the nozzle
        var bpc = project([bx, BURNER_Y - 0.08, BURNER_Z]);
        if (bpc) {
          var bp = [];
          for (var bi2 = 0; bi2 < 12; bi2++) {
            var ab = (TAU * bi2) / 12;
            bp.push([bx + Math.cos(ab) * 0.080, BURNER_Y - 0.08 + Math.sin(ab) * 0.055, BURNER_Z]);
          }
          add(bp, null, 1, depthOf([bx, BURNER_Y - 0.08, BURNER_Z]) - 0.03, 1, {
            type: 'c', cx: bpc.x, cy: bpc.y, r: (0.085 * f) / bpc.z,
            stops: [[0, 'rgba(150,200,255,0.55)'], [0.6, 'rgba(90,140,230,0.22)'], [1, 'rgba(60,100,200,0)']]
          });
        }
      });

      /* --- the tube: outer shell, bed wall, cut faces --------------------- */

      var step = TAU / NTH, yStep = TUBE_H / NZ;
      var cA = CUT_FROM * step + TH0, cB = CUT_TO * step + TH0;

      // the metal itself runs hot over the fired section, so the shell picks up
      // a warm glow where the bed is hot (a real reformer tube glows dull red)
      function tempAtY(y) {
        var s = (snapshot == null ? st.T : tr.T[snapshot]);
        var t = (y - Y_B) / TUBE_H;
        var vi = Math.min(s.length - 1, Math.max(0, t * (s.length - 1)));
        var i0 = Math.floor(vi), i1 = Math.min(s.length - 1, i0 + 1);
        return s[i0] + (s[i1] - s[i0]) * (vi - i0);
      }
      function shellRgb(y) {
        var g = Math.max(0, Math.min(1, (tempAtY(y) - 960) / 190)) * 0.62;
        return mix(STEEL, hexToRgb('#ff8748'), g);
      }

      for (var a = 0; a < NZ; a++) {
        var ya = Y_B + a * yStep, yb = ya + yStep;
        var rgbBed = colorAt(fieldAtY((ya + yb) / 2), lim);
        var rgbShell = shellRgb((ya + yb) / 2);
        for (var b = 0; b < NTH; b++) {
          if (b >= CUT_FROM && b < CUT_TO) continue;
          var t0 = b * step + TH0, t1 = t0 + step, tm = (t0 + t1) / 2;
          var ca0 = Math.cos(t0), sa0 = Math.sin(t0), ca1 = Math.cos(t1), sa1 = Math.sin(t1);
          var cm = Math.cos(tm), sm = Math.sin(tm);
          // Lambert plus a specular lobe towards the eye: that narrow bright band
          // running down a lit cylinder is what makes it read as steel
          var nv = rotPoint([cm, 0, sm], cy, sy, cp, sp);
          var hx2 = LGT[0], hy2 = LGT[1], hz2 = LGT[2] + 1;
          var hl = Math.sqrt(hx2 * hx2 + hy2 * hy2 + hz2 * hz2) || 1;
          var spec = Math.pow(Math.max(0, (nv[0] * hx2 + nv[1] * hy2 + nv[2] * hz2) / hl), 26) * 0.95;
          var near = nv[2] > 0.10;
          add([
            [ca0 * RO, ya, sa0 * RO], [ca1 * RO, ya, sa1 * RO],
            [ca1 * RO, yb, sa1 * RO], [ca0 * RO, yb, sa0 * RO]
          ], rgbShell, 0.50 + 0.52 * shadeN([cm, 0, sm]) + spec, null, near ? 0.55 : 1);
          if (!near) {
            add([
              [ca0 * RI, ya, sa0 * RI], [ca1 * RI, ya, sa1 * RI],
              [ca1 * RI, yb, sa1 * RI], [ca0 * RI, yb, sa0 * RI]
            ], mix(rgbBed, [16, 21, 33], 0.62), 0.95);
          }
        }
      }

      [cA, cB].forEach(function (th) {
        var ct = Math.cos(th), stt = Math.sin(th);
        for (var a2 = 0; a2 < NZ; a2++) {
          var ya2 = Y_B + a2 * yStep, yb2 = ya2 + yStep;
          add([
            [ct * RI, ya2, stt * RI], [ct * RO, ya2, stt * RO],
            [ct * RO, yb2, stt * RO], [ct * RI, yb2, stt * RI]
          ], STEEL_HOT, 0.95);
        }
      });

      /* --- the packed bed itself ----------------------------------------- */

      PELLETS.forEach(function (pt) {
        var pc = project(pt);
        if (!pc) return;
        var rad = (pt[3] * f) / pc.z;
        if (rad < 0.4) return;
        var rgbP = mix(colorAt(fieldAtY(pt[1]), lim), PELLET,
          varKey === 'T'
            ? 0.10 + 0.34 * (1 - (fieldAtY(pt[1]) - lim.min) / (lim.max - lim.min))
            : 0.42);
        faces.push({ kind: 'pellet', x: pc.x, y: pc.y, r: rad, rgb: rgbP, depth: pc.z });
      });

      /* --- headers, pigtails, end caps ------------------------------------ */

      [[Y_T, 1], [Y_B, -1]].forEach(function (fl) {
        var yEnd = fl[0], sgn = fl[1];
        addCyl([0, yEnd, 0], [0, yEnd + sgn * FLANGE_H, 0], FLANGE_R, 28, STEEL, 0.95, true);
        addCyl([0, yEnd, 0], [0, yEnd - sgn * 0.02, 0], RO + 0.012, 24, STEEL_DARK, 0.9, false);
        var yPipe = sgn * PIPE_Y;
        var xDir = sgn > 0 ? 1 : -1;
        // riser, welded elbow, then the horizontal pigtail leaving the tube
        addCyl([0, yEnd + sgn * FLANGE_H, 0], [0, yPipe, 0], PIPE_R, 16, STEEL, 0.95, true);
        addCyl([0, yPipe, 0], [xDir * PIPE_X, yPipe, 0], PIPE_R, 14, STEEL, 0.95, true);
        addCyl([xDir * (PIPE_X - 0.03), yPipe - PIPE_R * 1.1, 0],
          [xDir * (PIPE_X - 0.03), yPipe + PIPE_R * 1.1, 0], PIPE_R * 1.24, 12, STEEL, 1, true);
        addCyl([xDir * PIPE_X, yPipe, 0], [xDir * (PIPE_X + 0.05), yPipe, 0],
          PIPE_R * 1.25, 14, STEEL_DARK, 1, true);
        // isolation valve: bonnet stem plus a hand wheel across the line
        var vx = xDir * PIPE_X * 0.58;
        addCyl([vx, yPipe, 0], [vx, yPipe + 0.15, 0], PIPE_R * 0.5, 10, STEEL_DARK, 1, true);
        addCyl([vx, yPipe + 0.16, -0.012], [vx, yPipe + 0.16, 0.012], 0.115, 18, STEEL_DARK, 1, true);
      });

      /* --- fuel-gas header along the roof, feeding both burners ----------- */

      var FY = Y_T - 0.13, FZ = BURNER_Z - 0.30;
      addCyl([-1.24, FY, FZ], [1.24, FY, FZ], 0.042, 10, STEEL_DARK, 0.9, true);
      [-BURNER_X, BURNER_X].forEach(function (bx) {
        addCyl([bx, FY, FZ], [bx, FY, BURNER_Z + 0.02], 0.028, 8, STEEL_DARK, 0.85, false);
      });
      addCyl([0, FY - 0.02, FZ], [0, FY + 0.10, FZ], 0.058, 10, STEEL_DARK, 1, true);

      /* --- rising embers: the furnace is visibly burning ------------------- */

      var EMB = 54;
      for (var e = 0; e < EMB; e++) {
        var eSide = (e % 2) ? 1 : -1;
        var eLife = (animT * (0.13 + 0.04 * ((e * 7) % 5) / 4) + (e * 0.618034) % 1) % 1;
        var eY = BURNER_Y - 0.44 * TUBE_H + eLife * (Y_T - 0.12 - (BURNER_Y - 0.44 * TUBE_H));
        var eX = eSide * BURNER_X + Math.sin(animT * 1.7 + e * 2.1) * (0.05 + 0.13 * eLife);
        var eZ = BURNER_Z + Math.cos(animT * 1.3 + e * 1.7) * (0.04 + 0.10 * eLife);
        var epc = project([eX, eY, eZ]);
        if (!epc) continue;
        faces.push({
          kind: 'ember', x: epc.x, y: epc.y, depth: epc.z,
          r: Math.max(1.3, (0.019 * f) / epc.z),
          alpha: 0.62 * Math.sin(Math.PI * eLife)
        });
      }

      /* --- paint ---------------------------------------------------------- */

      faces.sort(function (p, q) { return q.depth - p.depth; });

      for (var fi = 0; fi < faces.length; fi++) {
        var face = faces[fi];

        if (face.kind === 'ember') {
          var eg = cGrad(face.x, face.y, face.r * 2.4, [
            [0, 'rgba(255,228,168,' + (0.9 * face.alpha) + ')'],
            [0.5, 'rgba(255,146,52,' + (0.34 * face.alpha) + ')'],
            [1, 'rgba(190,54,8,0)']
          ]);
          ctx.beginPath();
          for (var ke = 0; ke < 10; ke++) {
            var ae = (TAU * ke) / 10;
            var ex = face.x + Math.cos(ae) * face.r * 2.2;
            var ey = face.y + Math.sin(ae) * face.r * 2.2;
            if (ke === 0) ctx.moveTo(ex, ey); else ctx.lineTo(ex, ey);
          }
          ctx.closePath();
          ctx.fillStyle = eg || ('rgba(255,196,110,' + face.alpha + ')');
          ctx.fill();
          continue;
        }

        if (face.kind === 'pellet') {
          var r = face.r, px = face.x, py = face.y;
          ctx.beginPath();
          for (var k2 = 0; k2 < 9; k2++) {
            var ang = (TAU * k2) / 9;
            var xx = px + Math.cos(ang) * r, yy2 = py + Math.sin(ang) * r;
            if (k2 === 0) ctx.moveTo(xx, yy2); else ctx.lineTo(xx, yy2);
          }
          ctx.closePath();
          var body = css(face.rgb, 0.52);
          ctx.fillStyle = body;
          ctx.fill();

          // three tones per sphere: dark rim, lit body, small specular dot
          var tones = [[-0.10, 0.88, 0.92], [-0.32, 0.34, 1.34]];
          for (var ti = 0; ti < tones.length; ti++) {
            var t0 = tones[ti];
            var ox = px + t0[0] * r, oy = py + (t0[0] - 0.02) * r;
            ctx.beginPath();
            for (var k3 = 0; k3 < 8; k3++) {
              var ang3 = (TAU * k3) / 8;
              var hx = ox + Math.cos(ang3) * r * t0[1];
              var hy = oy + Math.sin(ang3) * r * t0[1];
              if (k3 === 0) ctx.moveTo(hx, hy); else ctx.lineTo(hx, hy);
            }
            ctx.closePath();
            var tc = css(face.rgb, t0[2]);
            ctx.fillStyle = tc;
            ctx.fill();
          }
          continue;
        }

        var pts = face.pts;
        var fill;
        if (face.grad) {
          var gr = face.grad;
          fill = gr.type === 'v'
            ? vGrad(gr.y0, gr.y1, gr.stops)
            : cGrad(gr.cx, gr.cy, gr.r, gr.stops);
          if (!fill) fill = gr.stops[gr.stops.length - 1][1];
        } else {
          fill = css(face.rgb, face.shade, face.alpha);
        }
        ctx.beginPath();
        ctx.moveTo(pts[0].x, pts[0].y);
        for (var p2 = 1; p2 < pts.length; p2++) ctx.lineTo(pts[p2].x, pts[p2].y);
        ctx.closePath();
        ctx.fillStyle = fill;
        ctx.fill();
        if (!face.grad && face.alpha > 0.999) {
          ctx.strokeStyle = fill;        // same-colour hairline hides facet seams
          ctx.lineWidth = 0.7;
          ctx.stroke();
        }
      }

      // bright contour along both cut edges: the classic sectioned-model cue
      ctx.strokeStyle = 'rgba(232,240,252,0.55)';
      ctx.lineWidth = 1.1;
      [cA, cB].forEach(function (th) {
        [RO, RI].forEach(function (rr) {
          var yy3 = rr * Math.cos(th), zz = rr * Math.sin(th);
          ctx.beginPath();
          var started = false;
          for (var k4 = 0; k4 <= NZ; k4++) {
            var pt2 = project([yy3, Y_B + k4 * yStep, zz]);
            if (!pt2) { started = false; continue; }
            if (!started) { ctx.moveTo(pt2.x, pt2.y); started = true; } else ctx.lineTo(pt2.x, pt2.y);
          }
          ctx.stroke();
        });
      });

      /* --- annotations ----------------------------------------------------- */

      ctx.font = '10px Consolas, Menlo, monospace';
      ctx.textBaseline = 'middle';

      ctx.fillStyle = '#93a6c9';
      ctx.textAlign = 'left';
      var outPt = project([PIPE_X + 0.05, PIPE_Y + 0.02, 0]);
      if (outPt) ctx.fillText('syngas out', outPt.x + 6, outPt.y - 10);
      var inPt = project([-PIPE_X - 0.05, -PIPE_Y - 0.02, 0]);
      if (inPt) {
        ctx.textAlign = 'right';
        ctx.fillText('process gas in', inPt.x - 6, inPt.y + 12);
      }

      ctx.textAlign = 'center';
      ctx.fillStyle = '#6f80a6';
      ctx.fillText(st.z[0].toFixed(0) + '–' + st.z[NZD - 1].toFixed(0) +
        ' m catalyst bed · top-fired firebox · drag to orbit', W / 2, 16);

      // scale bar, projected at the tube's depth
      var mPx = (f / dist) * 0.5;
      var barX = W - 26 - mPx, barY = H - 22;
      ctx.strokeStyle = 'rgba(150,168,200,0.55)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(barX, barY - 4); ctx.lineTo(barX, barY);
      ctx.lineTo(barX + mPx, barY); ctx.lineTo(barX + mPx, barY - 4);
      ctx.stroke();
      ctx.fillStyle = '#7c8db5';
      ctx.textAlign = 'center';
      ctx.fillText('0.5 m', barX + mPx / 2, barY - 12);
    }

    /* ---- interaction ---------------------------------------------------- */

    function loop(ts) {
      if (reduce) { stopLoop(); return; }
      raf = window.requestAnimationFrame(loop);
      if (!lastDraw) lastDraw = ts - 40;
      var dt = Math.min(250, ts - lastDraw);
      if (dt < 40) return;
      lastDraw = ts;
      animT += dt / 1000;
      if (dragging) return;                 // the drag handler paints its own frames
      if (autoRotate) {
        sway += 0.011 * (dt / 40);
        yaw = yawBase + 0.17 * Math.sin(sway);
      }
      draw();
    }

    function startLoop() {
      if (raf != null || reduce) return;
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
      yawBase = yaw;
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
      dist = Math.max(3.8, Math.min(9.5, dist + (ev.deltaY || 0) * 0.002));
      draw();
      if (ev.preventDefault) ev.preventDefault();
    }

    function keyDown(ev) {
      var k = ev.key;
      if (k === 'ArrowLeft') yaw -= 0.12;
      else if (k === 'ArrowRight') yaw += 0.12;
      else if (k === 'ArrowUp') pitch = Math.min(PITCH_LIMIT, pitch + 0.08);
      else if (k === 'ArrowDown') pitch = Math.max(-PITCH_LIMIT, pitch - 0.08);
      else if (k === '+' || k === '=') dist = Math.max(3.8, dist - 0.4);
      else if (k === '-') dist = Math.min(9.5, dist + 0.4);
      else if (k === '0') { resetView(); return; }
      else return;
      autoRotate = false;
      yawBase = yaw;
      draw();
      if (ev.preventDefault) ev.preventDefault();
    }

    function resetView() {
      yaw = 0.15; yawBase = 0.15; sway = 0;
      pitch = 0.20; dist = 5.7;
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
