"""Optimize Vivi avatar PNGs from artifacts/assets/ into transparent 256x256 WebP in web/assets/."""
import base64
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'artifacts/assets'
DST = ROOT / 'web/assets'
DST.mkdir(parents=True, exist_ok=True)
os.environ['PLAYWRIGHT_BROWSERS_PATH'] = str(ROOT / '.tools/browsers')

JS_PROCESS = """async (dataUrl) => {
  const img = new Image();
  await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = dataUrl; });
  const size = 256;
  const c = document.createElement('canvas');
  c.width = size; c.height = size;
  const ctx = c.getContext('2d');
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = 'high';
  // Center-crop square if needed
  const side = Math.min(img.width, img.height);
  const sx = (img.width - side) / 2, sy = (img.height - side) / 2;
  ctx.drawImage(img, sx, sy, side, side, 0, 0, size, size);

  const id = ctx.getImageData(0, 0, size, size);
  const d = id.data;
  const idx = (x, y) => (y * size + x) * 4;
  const corners = [[0,0], [size-1,0], [0,size-1], [size-1,size-1]];
  let removed = 0;

  // Check if corners are opaque near-white; if so, flood-fill from 4 corners.
  const isBgSeed = (x, y) => {
    const i = idx(x, y);
    return d[i+3] > 200 && d[i] > 230 && d[i+1] > 230 && d[i+2] > 230;
  };
  if (corners.some(([x, y]) => isBgSeed(x, y))) {
    const visited = new Uint8Array(size * size);
    const q = [];
    for (const [cx, cy] of corners) {
      if (isBgSeed(cx, cy)) { visited[cy * size + cx] = 1; q.push(cx, cy); }
    }
    const tol = 34; // gentle tolerance: clears white/near-white outside the dark purple outline
    let head = 0;
    while (head < q.length) {
      const x = q[head++], y = q[head++];
      const i = idx(x, y);
      d[i+3] = 0;
      removed++;
      const dirs = [[1,0],[-1,0],[0,1],[0,-1]];
      for (const [dx, dy] of dirs) {
        const nx = x + dx, ny = y + dy;
        if (nx < 0 || ny < 0 || nx >= size || ny >= size) continue;
        const k = ny * size + nx;
        if (visited[k]) continue;
        const ni = k * 4;
        if (d[ni+3] === 0) { visited[k] = 1; q.push(nx, ny); continue; }
        const nearWhite = (255 - d[ni] <= tol) && (255 - d[ni+1] <= tol) && (255 - d[ni+2] <= tol);
        if (nearWhite) { visited[k] = 1; q.push(nx, ny); }
      }
    }
    ctx.putImageData(id, 0, 0);
  }
  const cornerAlphas = corners.map(([x, y]) => id.data[idx(x, y) + 3]);
  const webp = c.toDataURL('image/webp', 0.90);
  return { webp, removed, cornerAlphas, srcW: img.width, srcH: img.height };
}"""

def main():
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        for name in ['vivi-idle', 'vivi-thinking', 'vivi-happy', 'vivi-dizzy', 'vivi-angry', 'vivi-panic', 'user-npc']:
            src_path = SRC / f'{name}.png'
            assert src_path.is_file(), f'Missing {src_path}'
            b64 = base64.b64encode(src_path.read_bytes()).decode('ascii')
            res = page.evaluate(JS_PROCESS, f'data:image/png;base64,{b64}')
            out_bytes = base64.b64decode(res['webp'].split(',', 1)[1])
            dst_path = DST / f'{name}.webp'
            dst_path.write_bytes(out_bytes)
            print(f"{name}: {res['srcW']}x{res['srcH']} -> 256x256 webp ({len(out_bytes)/1024:.1f} KB), bg pixels cleared={res['removed']}, cornerAlphas={res['cornerAlphas']}")
        b.close()

if __name__ == '__main__':
    main()
