'use strict';
/* A bounded, independent decorative renderer; no application data or API calls. */
(() => {
  const canvas = document.createElement('canvas');
  canvas.id = 'pastel-bg-canvas'; canvas.setAttribute('aria-hidden', 'true');
  document.body.prepend(canvas);
  const ctx = canvas.getContext('2d');
  const palette = ['#FAF6EB', '#F2A2C6', '#9EC5FE', '#FFE599', '#D7C4FA', '#FF8FB8', '#94E8D0', '#FFC78F'];
  let enabled = true;
  try { enabled = localStorage.getItem('pastel_skyline_enabled') !== 'false'; } catch { }
  let raf = 0, last = 0, time = 0, nextLaunch = .15, w = 0, h = 0, buildings = [], rockets = [], particles = [];
  const random = (a, b) => a + Math.random() * (b - a);
  const allowed = () => enabled && !document.hidden;
  function resize() {
    w = innerWidth; h = innerHeight; const dpr = Math.min(devicePixelRatio || 1, 1.5);
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    buildings = [0, 1].map(layer => {
      const row = []; let x = -10;
      while (x < w) {
        const width = random(32, 80), height = random(layer ? 45 : 70, layer ? 155 : 205); const windows = [];
        for (let y = 15; y < height - 10; y += 16)for (let wx = 8; wx < width - 7; wx += 13)if (Math.random() > .35) windows.push({ x: wx, y, phase: random(0, 7), pink: Math.random() > .7 });
        row.push({ x, width, height, roof: Math.random() > .6, windows }); x += width + random(2, 9);
      } return row;
    });
    if (enabled && !raf) draw();
  }
  function star(x, y, r, alpha, color) { ctx.globalAlpha = alpha; ctx.fillStyle = color; ctx.beginPath(); ctx.moveTo(x, y - r); ctx.lineTo(x + r * .25, y - r * .25); ctx.lineTo(x + r, y); ctx.lineTo(x + r * .25, y + r * .25); ctx.lineTo(x, y + r); ctx.lineTo(x - r * .25, y + r * .25); ctx.lineTo(x - r, y); ctx.lineTo(x - r * .25, y - r * .25); ctx.closePath(); ctx.fill(); ctx.globalAlpha = 1; }
  function launch() { rockets.push({ x: random(w * .12, w * .94), y: h - 75, target: random(h * .15, h * .52), speed: random(190, 280), color: palette[Math.floor(random(0, palette.length))], shape: Math.floor(random(0, 6)) }); }
  function explode(r) {
    const count = r.shape === 3 ? 96 : 72, scale = Math.min(1, Math.max(.65, w / 900)), base = random(85, 125) * scale;
    const offset = Math.floor(random(0, palette.length)), turn = random(-.3, .3);
    for (let i = 0; i < count; i++) {
      const a = i / count * Math.PI * 2; let vx = Math.cos(a), vy = Math.sin(a), radius = 1;
      // Ring, five-point star, daisy, double ring, heart and willow.
      if (r.shape === 1) radius = .6 + .4 * Math.cos(a * 5);
      if (r.shape === 2) radius = .75 + .25 * Math.cos(a * 8);
      if (r.shape === 3) radius = i % 2 ? 1 : .52;
      if (r.shape === 4) { vx = Math.pow(Math.sin(a), 3); vy = -(13 * Math.cos(a) - 5 * Math.cos(2 * a) - 2 * Math.cos(3 * a) - Math.cos(4 * a)) / 16; }
      const speed = base * radius * random(.94, 1.06), life = random(2, 2.8);
      const x = vx * Math.cos(turn) - vy * Math.sin(turn), y = vx * Math.sin(turn) + vy * Math.cos(turn);
      const color = palette[(offset + (r.shape === 3 ? i % 2 * 3 : Math.floor(i / (count / 5)))) % palette.length];
      particles.push({ x: r.x, y: r.y, vx: x * speed, vy: y * speed, life, max: life, color, star: i % 9 === 0, gravity: r.shape === 5 ? 37 : 13, trail: r.shape === 5 ? .22 : .1 });
    }
    for (let i = 0; i < 10; i++) { const a = random(0, Math.PI * 2), life = random(.4, .8); particles.push({ x: r.x, y: r.y, vx: Math.cos(a) * base * .3, vy: Math.sin(a) * base * .3, life, max: life, color: '#FAF6EB', star: true, gravity: 8, trail: .06 }); }
  }
  function update(dt) {
    time += dt; nextLaunch -= dt; if (nextLaunch <= 0) { launch(); if (Math.random() < .35) launch(); nextLaunch = random(.3, .65); }
    for (const r of rockets) { r.y -= r.speed * dt; if (r.y <= r.target) { explode(r); r.done = true; } }
    rockets = rockets.filter(r => !r.done);
    for (const p of particles) { p.x += p.vx * dt; p.y += p.vy * dt; p.vy += p.gravity * dt; p.vx *= Math.exp(-.22 * dt); p.life -= dt; }
    particles = particles.filter(p => p.life > 0).slice(-1000);
  }
  function draw() {
    const dark = document.documentElement.dataset.theme === 'dark'; const sky = ctx.createLinearGradient(0, 0, 0, h); sky.addColorStop(0, dark ? '#1B1333' : '#9E7BFF'); sky.addColorStop(.55, dark ? '#352159' : '#B892FF'); sky.addColorStop(1, dark ? '#4E2A69' : '#F2B8D4'); ctx.fillStyle = sky; ctx.fillRect(0, 0, w, h);
    for (let i = 0; i < (dark ? 3 : 8); i++) { const x = ((i * 211 + time * (2 + i % 3)) % (w + 240)) - 120, y = 85 + (i * 89) % Math.max(100, h * .5); ctx.globalAlpha = .18; ctx.fillStyle = i % 2 ? '#FAF6EB' : '#D7C4FA'; ctx.beginPath(); ctx.ellipse(x, y, 65, 12, 0, 0, Math.PI * 2); ctx.ellipse(x - 20, y - 9, 28, 20, 0, 0, Math.PI * 2); ctx.ellipse(x + 17, y - 6, 34, 20, 0, 0, Math.PI * 2); ctx.fill(); ctx.globalAlpha = 1; }
    for (let i = 0; i < (dark ? 48 : 25); i++)star((i * 173 + 41) % w, 35 + (i * 97) % Math.max(80, h * .7), i % 4 === 0 ? 5 : 2.5, .35 + .25 * Math.sin(time * .7 + i), dark ? '#FFE599' : '#FAF6EB');
    ctx.lineCap = 'round';
    for (const r of rockets) { const trail = ctx.createLinearGradient(r.x, r.y, r.x, r.y + 32); trail.addColorStop(0, r.color); trail.addColorStop(1, 'transparent'); ctx.strokeStyle = trail; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(r.x, r.y); ctx.lineTo(r.x, r.y + 32); ctx.stroke(); }
    ctx.globalCompositeOperation = 'screen';
    for (const p of particles) { const alpha = Math.min(1, p.life / p.max * 1.5); const tail = ctx.createLinearGradient(p.x - p.vx * p.trail, p.y - p.vy * p.trail, p.x + .01, p.y + .01); tail.addColorStop(0, 'transparent'); tail.addColorStop(1, p.color); ctx.globalAlpha = alpha; ctx.strokeStyle = tail; ctx.lineWidth = 2.4; ctx.beginPath(); ctx.moveTo(p.x - p.vx * p.trail, p.y - p.vy * p.trail); ctx.lineTo(p.x, p.y); ctx.stroke(); ctx.fillStyle = p.color; ctx.beginPath(); ctx.arc(p.x, p.y, 1.8, 0, Math.PI * 2); ctx.fill(); if (p.star) star(p.x, p.y, 4.5, alpha, p.color); ctx.globalAlpha = 1; }
    ctx.globalCompositeOperation = 'source-over';
    buildings.forEach((row, layer) => { const baseline = h + (layer ? 10 : -18); for (const b of row) { const top = baseline - b.height; ctx.fillStyle = dark ? (layer ? '#120B1F' : '#1D1333') : (layer ? '#3B235A' : '#4A2E70'); ctx.fillRect(b.x, top, b.width, b.height); if (b.roof) { ctx.beginPath(); ctx.moveTo(b.x - 2, top); ctx.lineTo(b.x + b.width / 2, top - 12); ctx.lineTo(b.x + b.width + 2, top); ctx.fill(); } for (const v of b.windows) { ctx.globalAlpha = .45 + .35 * (.5 + .5 * Math.sin(time * .6 + v.phase)); ctx.fillStyle = v.pink ? '#F2A2C6' : (dark ? '#FFE599' : '#FAF6EB'); ctx.fillRect(b.x + v.x, top + v.y, 4, 6); } ctx.globalAlpha = 1; } });
    ctx.strokeStyle = '#FAF6EB'; ctx.globalAlpha = .16; ctx.lineWidth = 6; ctx.strokeRect(7, 7, w - 14, h - 14); ctx.lineWidth = 1; ctx.strokeRect(17, 17, w - 34, h - 34); ctx.beginPath(); ctx.moveTo(w * .83, 20); ctx.lineTo(w * .66, h * .65); ctx.moveTo(w * .86, 20); ctx.lineTo(w * .69, h * .65); ctx.stroke(); ctx.globalAlpha = 1;
  }
  function tick(now) { raf = 0; if (!allowed()) return sync(); const dt = Math.min(.05, (now - (last || now)) / 1000); last = now; update(dt); draw(); canvas.dataset.frames = String(Number(canvas.dataset.frames || 0) + 1); raf = requestAnimationFrame(tick); }
  function sync() {
    const visible = enabled; canvas.hidden = !visible;
    const running = allowed(); canvas.dataset.running = String(running); canvas.dataset.enabled = String(enabled);
    if (!running) { if (raf) cancelAnimationFrame(raf); raf = 0; last = 0; rockets = []; particles = []; if (visible) draw(); }
    else if (!raf) raf = requestAnimationFrame(tick);
  }
  function addControl() {
    const label = document.createElement('label'); label.className = 'skyline-control';
    const input = document.createElement('sakuga-toggle'); input.id = 'pastel-bg-toggle'; input.dataset.dual = 'skip'; input.setAttribute('label', 'Phố thị và pháo hoa động'); input.checked = enabled;
    const host = document.querySelector('#sidebar, #skyline-slot');
    if (!host) return;
    label.append(input, document.createTextNode('Phố thị & pháo hoa động')); host.append(label);
    input.addEventListener('change', () => { enabled = input.checked; try { localStorage.setItem('pastel_skyline_enabled', String(enabled)); } catch { } sync(); });
  }
  addControl(); resize(); sync(); window.addEventListener('resize', resize);
  document.addEventListener('themechange', sync); document.addEventListener('visibilitychange', sync);
})();
