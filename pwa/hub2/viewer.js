/*
 * Viewer — an image with a <canvas> overlay in the same coordinates (ported
 * from Kadr, bench-cam/kadr/assets/viewer.js, for the hub's camera screens).
 * Zoom = CSS transform of the layer (image and canvas together), wheel and
 * two fingers. Pan: right/middle button, or one finger when zoomed.
 * Coordinates are always fractions 0–1 of the frame, as in the camera API.
 */
var LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
var clamp = function (v, a, b) { return Math.max(a, Math.min(b, v)); };

function Viewer(host, o) {
  this.o = o;
  this.z = 1; this.tx = 0; this.ty = 0; this.W = 0; this.H = 0;
  this.hover = null; this.temp = null; this.pts = new Map();
  host.innerHTML =
    '<div class="vw' + (o.rulers === false ? ' nor' : '') + '">' +
    '<div></div><div class="rul t" aria-hidden="true"></div><div class="rul l" aria-hidden="true"></div>' +
    '<div class="vpwrap"><div class="vp"><div class="layer"><div class="imgbox"><img alt=""></div><canvas></canvas></div>' +
    '<div class="hud tl"></div><div class="hud tr"></div><div class="hud bl"></div><div class="hud br"></div><div class="slot"></div></div></div></div>';
  var r = host.firstChild;
  this.root = r; this.wrap = r.querySelector('.vpwrap'); this.vp = r.querySelector('.vp');
  this.layer = r.querySelector('.layer'); this.img = r.querySelector('img'); this.cv = r.querySelector('canvas');
  this.rt = r.querySelector('.rul.t'); this.rl = r.querySelector('.rul.l');
  this.slot = r.querySelector('.slot');
  this.img.alt = o.alt || '';
  this.setSrc(o.src, o.view);
  this._bind();
  var self = this;
  this.ro = new ResizeObserver(function () { self.fit(); });
  this.ro.observe(this.wrap);
  this.onWin = function () { self.fit(); };
  if (o.fill) window.addEventListener('resize', this.onWin);
  this.fit();
}
var V = Viewer.prototype;

V.setSrc = function (src, view) {
  this.view = view || [0, 0, 1, 1];
  this.hiDone = false;
  var v = this.view, w = v[2] - v[0], h = v[3] - v[1], im = this.img;
  im.style.width = (100 / w) + '%'; im.style.height = (100 / h) + '%';
  im.style.left = (-v[0] / w * 100) + '%'; im.style.top = (-v[1] / h * 100) + '%';
  im.style.transform = this.o.rotate ? 'rotate(' + this.o.rotate + 'deg)' : '';
  if (src) { im.src = src; im.style.display = ''; } else { im.removeAttribute('src'); im.style.display = 'none'; }
};
V.setRotate = function (deg) { this.o.rotate = deg; this.img.style.transform = deg ? 'rotate(' + deg + 'deg)' : ''; };

V.fit = function () {
  var a = this.o.aspect || 16 / 9;
  var w = this.wrap.clientWidth, h = this.wrap.clientHeight;
  var narrow = window.matchMedia('(max-width:1024px)').matches;
  var W, H;
  // `contain`: the caller gives the box (a window of its own) — fit inside it.
  if (!this.o.contain && (narrow || h < 80)) { W = w; H = w / a; this.wrap.style.height = H + 'px'; }
  else if (this.o.contain) { W = Math.min(w, h * a); H = W / a; }
  else if (this.o.fill) {
    // Fill the window: as tall as the width allows, down to the bottom of the
    // screen minus what the caller keeps below (o.fill() px).
    var top = this.wrap.getBoundingClientRect().top + window.scrollY;
    var avail = Math.max(260, window.innerHeight - top - this.o.fill());
    h = Math.min(avail, w / a);
    this.wrap.style.height = Math.floor(h) + 'px';
    W = Math.min(w, h * a); H = W / a;
  }
  else { this.wrap.style.height = ''; W = Math.min(w, h * a); H = W / a; }
  W = Math.floor(W); H = Math.floor(H);
  if (W < 10) return;
  var k = this.W ? W / this.W : 1;
  this.W = W; this.H = H;
  this.vp.style.width = W + 'px'; this.vp.style.height = H + 'px';
  this.layer.style.width = W + 'px'; this.layer.style.height = H + 'px';
  this.tx *= k; this.ty *= k;
  this.apply();
};

V.apply = function () {
  this.tx = clamp(this.tx, this.W - this.W * this.z, 0);
  this.ty = clamp(this.ty, this.H - this.H * this.z, 0);
  this.layer.style.transform = 'translate(' + this.tx + 'px,' + this.ty + 'px) scale(' + this.z + ')';
  if (this.o.srcHi && this.z > 1.6 && !this.hiDone) { this.hiDone = true; this.img.src = this.o.srcHi; }
  this.render();
  this.rulers();
  if (this.o.onZoom) this.o.onZoom(this.z);
};

V.render = function () {
  if (!this.W) return;
  var dpr = window.devicePixelRatio || 1, s = dpr * Math.min(this.z, 3);
  var cv = this.cv;
  cv.width = Math.round(this.W * s); cv.height = Math.round(this.H * s);
  var ctx = cv.getContext('2d');
  ctx.setTransform(s, 0, 0, s, 0, 0);
  ctx.clearRect(0, 0, this.W, this.H);
  if (this.o.draw) this.o.draw(ctx, this.W, this.H, this.z, this);
  if (this.temp) Viewer.drawRect(ctx, this.W, this.H, this.z, this.temp, '#EDE9E2');
};

V.rulers = function () {
  if (this.o.rulers === false || !this.W) return;
  var cols = this.o.cols ? this.o.cols() : 12, rows = this.o.rows ? this.o.rows() : 8;
  var html = '', hc = this.hover ? Math.floor(this.hover[0] * cols) : -1, hr = this.hover ? Math.floor(this.hover[1] * rows) : -1;
  var off = this.vp.offsetLeft, offT = this.vp.offsetTop, i, x, y, cw = this.W * this.z / cols, ch = this.H * this.z / rows;
  for (i = 0; i < cols; i++) {
    x = off + this.tx + (i + 0.5) * cw;
    if (x < off - 4 || x > off + this.W + 4) continue;
    html += '<span class="' + (i === hc ? 'hi' : '') + '" style="left:' + x + 'px;width:' + Math.min(cw, 26) + 'px">' + LETTERS[i] + '</span>';
  }
  this.rt.innerHTML = html; html = '';
  for (i = 0; i < rows; i++) {
    y = offT + this.ty + (i + 0.5) * ch;
    if (y < offT - 4 || y > offT + this.H + 4) continue;
    html += '<span class="' + (i === hr ? 'hi' : '') + '" style="top:' + y + 'px;height:' + Math.min(ch, 26) + 'px">' + (i + 1) + '</span>';
  }
  this.rl.innerHTML = html;
};

V.frac = function (e) {
  var r = this.layer.getBoundingClientRect();
  return [clamp((e.clientX - r.left) / r.width, 0, 1), clamp((e.clientY - r.top) / r.height, 0, 1)];
};
// the visible part of the frame (fractions), [x0,y0,x1,y1]
V.visible = function () {
  var x0 = -this.tx / (this.W * this.z), y0 = -this.ty / (this.H * this.z);
  return [x0, y0, x0 + 1 / this.z, y0 + 1 / this.z];
};
V.reset = function () { this.z = 1; this.tx = 0; this.ty = 0; this.apply(); };
V.zoomBy = function (k, cx, cy) {
  var nz = clamp(this.z * k, 1, this.o.maxZoom || 16);
  if (cx == null) { cx = this.W / 2; cy = this.H / 2; }
  var lx = (cx - this.tx) / this.z, ly = (cy - this.ty) / this.z;
  this.z = nz; this.tx = cx - lx * nz; this.ty = cy - ly * nz; this.apply();
};
// show the part [x0,y0,x1,y1] with a margin
V.focus = function (r, margin) {
  margin = margin == null ? 0.06 : margin;
  var w = r[2] - r[0] + margin * 2, h = r[3] - r[1] + margin * 2;
  var nz = clamp(Math.min(1 / w, 1 / h), 1, 6);
  var cx = (r[0] + r[2]) / 2, cy = (r[1] + r[3]) / 2;
  this.z = nz; this.tx = this.W / 2 - cx * this.W * nz; this.ty = this.H / 2 - cy * this.H * nz; this.apply();
};
V.setHud = function (pos, html) { var el = this.root.querySelector('.hud.' + pos); if (el) el.innerHTML = html; };
// Break the MJPEG stream: an image taken out of the page keeps loading, and Chrome allows only
// 6 connections per server — after a few camera switches new calls (a photo!) waited forever.
V.destroy = function () { this.ro.disconnect(); window.removeEventListener('resize', this.onWin); this.img.src = 'data:,'; };

V._bind = function () {
  var self = this, vp = this.vp, start = null, moved = false, pinch = null, mode = null;
  vp.addEventListener('contextmenu', function (e) { e.preventDefault(); });
  vp.addEventListener('wheel', function (e) {
    e.preventDefault();
    var r = vp.getBoundingClientRect();
    self.zoomBy(Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top);
  }, { passive: false });
  vp.addEventListener('dblclick', function () { self.reset(); });
  vp.addEventListener('pointerdown', function (e) {
    vp.setPointerCapture(e.pointerId);
    self.pts.set(e.pointerId, [e.clientX, e.clientY]);
    moved = false;
    if (self.pts.size === 2) {
      var p = Array.from(self.pts.values());
      pinch = { d: Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]), z: self.z };
      mode = 'pinch'; self.temp = null; return;
    }
    start = { x: e.clientX, y: e.clientY, tx: self.tx, ty: self.ty, f: self.frac(e) };
    var rect = self.o.rectMode && self.o.rectMode();
    if (e.button === 1 || e.button === 2 || (e.pointerType === 'touch' && self.z > 1 && !rect)) mode = 'pan';
    else if (e.button === 0 && rect) mode = 'rect';
    else mode = 'tap';
  });
  vp.addEventListener('pointermove', function (e) {
    if (!self.pts.has(e.pointerId)) {
      self.hover = self.frac(e); self.rulers();
      if (self.o.onHover) self.o.onHover(self.hover);
      return;
    }
    self.pts.set(e.pointerId, [e.clientX, e.clientY]);
    if (mode === 'pinch' && self.pts.size === 2) {
      var p = Array.from(self.pts.values()), r = vp.getBoundingClientRect();
      var d = Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]);
      self.zoomBy(pinch.z * d / pinch.d / self.z, (p[0][0] + p[1][0]) / 2 - r.left, (p[0][1] + p[1][1]) / 2 - r.top);
      return;
    }
    if (!start) return;
    if (Math.hypot(e.clientX - start.x, e.clientY - start.y) > 5) moved = true;
    if (mode === 'pan') { self.tx = start.tx + e.clientX - start.x; self.ty = start.ty + e.clientY - start.y; self.apply(); }
    else if (mode === 'rect' && moved) {
      var f = self.frac(e);
      self.temp = [Math.min(start.f[0], f[0]), Math.min(start.f[1], f[1]), Math.max(start.f[0], f[0]), Math.max(start.f[1], f[1])];
      self.render();
    } else if (mode === 'tap' && moved && self.z > 1 && e.pointerType !== 'mouse') {
      mode = 'pan';
    }
  });
  var end = function (e) {
    self.pts.delete(e.pointerId);
    if (mode === 'pinch') { if (self.pts.size === 0) mode = null; return; }
    if (!start) return;
    if (mode === 'rect' && self.temp) {
      var t = self.temp; self.temp = null; self.render();
      if ((t[2] - t[0]) * self.W > 8 && (t[3] - t[1]) * self.H > 8 && self.o.onRect) self.o.onRect(t);
    } else if (mode === 'tap' && !moved && e.type === 'pointerup' && self.o.onTap) {
      self.o.onTap(start.f[0], start.f[1], e);
    }
    start = null; mode = null;
  };
  vp.addEventListener('pointerup', end);
  vp.addEventListener('pointercancel', end);
  vp.addEventListener('pointerleave', function () { if (!self.pts.size) { self.hover = null; self.rulers(); if (self.o.onHover) self.o.onHover(null); } });
};

/* ---------- overlays (sizes in screen px, divided by the zoom) ---------- */
Viewer.drawGrid = function (ctx, W, H, z, cols, rows) {
  var i, x, y;
  ctx.save();
  ctx.lineWidth = 1 / z;
  ctx.beginPath();
  for (i = 1; i < cols; i++) { x = W * i / cols; ctx.moveTo(x, 0); ctx.lineTo(x, H); }
  for (i = 1; i < rows; i++) { y = H * i / rows; ctx.moveTo(0, y); ctx.lineTo(W, y); }
  ctx.strokeStyle = 'rgba(23,24,26,0.35)';
  ctx.translate(1 / z, 1 / z); ctx.stroke(); ctx.translate(-1 / z, -1 / z);
  ctx.strokeStyle = 'rgba(237,233,226,0.42)'; ctx.stroke();
  ctx.restore();
};
Viewer.drawCell = function (ctx, W, H, z, cols, rows, f) {
  if (!f) return;
  var c = Math.floor(f[0] * cols), r = Math.floor(f[1] * rows);
  ctx.save(); ctx.lineWidth = 2 / z; ctx.strokeStyle = 'rgba(237,233,226,0.8)';
  ctx.strokeRect(W * c / cols, H * r / rows, W / cols, H / rows); ctx.restore();
};
Viewer.drawMarker = function (ctx, W, H, z, m, size, hot) {
  var s = (size || 18) / z, x = m.x * W, y = m.y * H;
  ctx.save();
  ctx.beginPath(); ctx.moveTo(x, y - s); ctx.lineTo(x + s, y); ctx.lineTo(x, y + s); ctx.lineTo(x - s, y); ctx.closePath();
  ctx.fillStyle = '#E2A33B'; ctx.fill();
  ctx.lineWidth = (hot ? 3 : 2) / z; ctx.strokeStyle = hot ? '#EDE9E2' : '#17181A'; ctx.stroke();
  ctx.fillStyle = '#17181A'; ctx.font = '700 ' + (s * 0.85) + 'px "Space Grotesk", sans-serif';
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(String(m.n), x, y + s * 0.05);
  if (m.label) {
    ctx.font = '500 ' + (13 / z) + 'px "Space Grotesk", sans-serif';
    var tw = ctx.measureText(m.label).width, px = x + s + 6 / z, h = 22 / z;
    if (px + tw + 16 / z > W) px = x - s - 6 / z - tw - 16 / z;
    ctx.fillStyle = 'rgba(23,24,26,0.88)'; ctx.fillRect(px, y - h / 2, tw + 16 / z, h);
    ctx.fillStyle = '#EDE9E2'; ctx.textAlign = 'left'; ctx.fillText(m.label, px + 8 / z, y + 1 / z);
  }
  ctx.restore();
};
var FRAME = {
  proposed: { c: '#E2A33B', w: 2, dash: null, fill: null },
  stored: { c: '#2E8C86', w: 2, dash: null, fill: 'rgba(46,140,134,0.30)' },
  skipped: { c: '#8F897F', w: 2, dash: [6, 4], fill: null },
  question: { c: '#EDE9E2', w: 2, dash: [6, 4], fill: null }
};
Viewer.drawFrame = function (ctx, W, H, z, c, active) {
  var st = FRAME[c.status] || FRAME.proposed;
  var x = (c.x - c.w) * W, y = (c.y - c.h) * H, w = c.w * 2 * W, h = c.h * 2 * H;
  ctx.save();
  if (st.fill) { ctx.fillStyle = st.fill; ctx.fillRect(x, y, w, h); }
  if (active) { ctx.fillStyle = 'rgba(226,163,59,0.12)'; ctx.fillRect(x, y, w, h); }
  ctx.lineWidth = (active ? 4 : st.w) / z; ctx.strokeStyle = st.c;
  if (st.dash) ctx.setLineDash(st.dash.map(function (d) { return d / z; }));
  ctx.strokeRect(x, y, w, h); ctx.setLineDash([]);
  var label = 'K' + c.k;
  ctx.font = '700 ' + (12 / z) + 'px "Space Grotesk", sans-serif';
  var tw = ctx.measureText(label).width, th = 18 / z, pad = 6 / z, dm = 4 / z;
  var tx = x, ty = y - th - 3 / z;
  if (ty < 0) ty = y + h + 3 / z;
  ctx.fillStyle = 'rgba(23,24,26,0.9)'; ctx.fillRect(tx, ty, tw + pad * 2 + dm * 3, th);
  var dx = tx + pad + dm, dy = ty + th / 2;
  ctx.beginPath(); ctx.moveTo(dx, dy - dm); ctx.lineTo(dx + dm, dy); ctx.lineTo(dx, dy + dm); ctx.lineTo(dx - dm, dy); ctx.closePath();
  ctx.fillStyle = st.c; ctx.fill();
  ctx.fillStyle = '#EDE9E2'; ctx.textBaseline = 'middle'; ctx.fillText(label, dx + dm * 2, dy + 0.5 / z);
  ctx.restore();
};
Viewer.drawRect = function (ctx, W, H, z, r, color, label) {
  ctx.save();
  ctx.fillStyle = 'rgba(237,233,226,0.08)';
  ctx.fillRect(r[0] * W, r[1] * H, (r[2] - r[0]) * W, (r[3] - r[1]) * H);
  ctx.setLineDash([6 / z, 4 / z]); ctx.lineWidth = 2 / z; ctx.strokeStyle = color || '#EDE9E2';
  ctx.strokeRect(r[0] * W, r[1] * H, (r[2] - r[0]) * W, (r[3] - r[1]) * H);
  if (label) {
    ctx.setLineDash([]); ctx.font = '500 ' + (12 / z) + 'px "Space Grotesk", sans-serif';
    var tw = ctx.measureText(label).width;
    ctx.fillStyle = 'rgba(23,24,26,0.9)'; ctx.fillRect(r[2] * W - tw - 12 / z, r[3] * H + 3 / z, tw + 12 / z, 18 / z);
    ctx.fillStyle = '#EDE9E2'; ctx.textBaseline = 'middle'; ctx.fillText(label, r[2] * W - tw - 6 / z, r[3] * H + 12 / z);
  }
  ctx.restore();
};
Viewer.cellName = function (f, cols, rows) {
  if (!f) return '';
  return LETTERS[Math.min(cols - 1, Math.floor(f[0] * cols))] + (Math.min(rows - 1, Math.floor(f[1] * rows)) + 1);
};
Viewer.LETTERS = LETTERS;

export default Viewer;
