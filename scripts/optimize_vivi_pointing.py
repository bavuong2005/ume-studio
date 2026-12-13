"""Optimize Vivi full-body pointing PNGs from artifacts/assets/ into transparent WebP (height <= 420px) in web/assets/."""
from __future__ import annotations

import base64
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "artifacts/assets"
DST = ROOT / "web/assets"
DST.mkdir(parents=True, exist_ok=True)
os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(ROOT / ".tools/browsers")

JS_PROCESS = """async (dataUrl) => {
  const img = new Image();
  await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = dataUrl; });

  // Draw at full-ish working resolution (max 840px tall) for clean flood-fill, then trim & scale to height <= 420px
  const workH = Math.min(img.height, 840);
  const workW = Math.round(img.width * (workH / img.height));
  const c = document.createElement('canvas');
  c.width = workW;
  c.height = workH;
  const ctx = c.getContext('2d');
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(img, 0, 0, workW, workH);

  const id = ctx.getImageData(0, 0, workW, workH);
  const d = id.data;
  const idx = (x, y) => (y * workW + x) * 4;
  const corners = [[0, 0], [workW - 1, 0], [0, workH - 1], [workW - 1, workH - 1]];
  let removed = 0;

  // Sample average corner background color (for white / near-white / light solid bg)
  const isBgSeed = (x, y) => {
    const i = idx(x, y);
    return d[i + 3] > 200 && d[i] > 225 && d[i + 1] > 225 && d[i + 2] > 225;
  };

  if (corners.some(([x, y]) => isBgSeed(x, y))) {
    const visited = new Uint8Array(workW * workH);
    const q = [];
    for (const [cx, cy] of corners) {
      if (isBgSeed(cx, cy)) {
        visited[cy * workW + cx] = 1;
        q.push(cx, cy);
      }
    }
    const tol = 36;
    let head = 0;
    while (head < q.length) {
      const x = q[head++], y = q[head++];
      const i = idx(x, y);
      d[i + 3] = 0;
      removed++;
      const dirs = [[1, 0], [-1, 0], [0, 1], [0, -1]];
      for (const [dx, dy] of dirs) {
        const nx = x + dx, ny = y + dy;
        if (nx < 0 || ny < 0 || nx >= workW || ny >= workH) continue;
        const k = ny * workW + nx;
        if (visited[k]) continue;
        const ni = k * 4;
        if (d[ni + 3] === 0) {
          visited[k] = 1;
          q.push(nx, ny);
          continue;
        }
        const nearWhite = (255 - d[ni] <= tol) && (255 - d[ni + 1] <= tol) && (255 - d[ni + 2] <= tol);
        if (nearWhite) {
          visited[k] = 1;
          q.push(nx, ny);
        }
      }
    }
    ctx.putImageData(id, 0, 0);
  }

  // Find tight bounding box of non-transparent pixels
  let minX = workW, minY = workH, maxX = 0, maxY = 0;
  for (let y = 0; y < workH; y++) {
    for (let x = 0; x < workW; x++) {
      if (d[idx(x, y) + 3] > 12) {
        if (x < minX) minX = x;
        if (y < minY) minY = y;
        if (x > maxX) maxX = x;
        if (y > maxY) maxY = y;
      }
    }
  }
  const pad = 4;
  minX = Math.max(0, minX - pad);
  minY = Math.max(0, minY - pad);
  maxX = Math.min(workW - 1, maxX + pad);
  maxY = Math.min(workH - 1, maxY + pad);

  const cropW = maxX - minX + 1;
  const cropH = maxY - minY + 1;
  const outH = Math.min(420, cropH);
  const outW = Math.round(cropW * (outH / cropH));

  const out = document.createElement('canvas');
  out.width = outW;
  out.height = outH;
  const octx = out.getContext('2d');
  octx.imageSmoothingEnabled = true;
  octx.imageSmoothingQuality = 'high';
  octx.drawImage(c, minX, minY, cropW, cropH, 0, 0, outW, outH);

  const webp = out.toDataURL('image/webp', 0.90);
  return { webp, removed, srcW: img.width, srcH: img.height, outW, outH };
}"""


def main() -> None:
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        for name in ["vivi-pointing-up", "vivi-pointing-down"]:
            src_path = SRC / f"{name}.png"
            assert src_path.is_file(), f"Missing {src_path}"
            b64 = base64.b64encode(src_path.read_bytes()).decode("ascii")
            res = page.evaluate(JS_PROCESS, f"data:image/png;base64,{b64}")
            out_bytes = base64.b64decode(res["webp"].split(",", 1)[1])
            dst_path = DST / f"{name}.webp"
            dst_path.write_bytes(out_bytes)
            print(
                f"{name}: {res['srcW']}x{res['srcH']} -> {res['outW']}x{res['outH']} webp "
                f"({len(out_bytes) / 1024:.1f} KB), bg pixels cleared={res['removed']}"
            )
        b.close()


if __name__ == "__main__":
    main()
