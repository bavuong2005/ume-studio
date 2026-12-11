(() => {
  const allowed = new Set(["hacker", "pastel-os"]);
  let root;
  try { root = window.parent.document.documentElement; } catch (_) { root = document.documentElement; }
  const button = document.getElementById("theme-toggle");
  const broadcast = (theme) => {
    try { window.parent.document.querySelectorAll('iframe[title="Gemma Terminal Studio"]').forEach(frame => frame.contentWindow?.postMessage({ type: "ui-theme", theme }, "*")); } catch (_) {}
  };
  const read = () => {
    try {
      const value = window.parent.localStorage.getItem("ui_theme");
      return allowed.has(value) ? value : "hacker";
    } catch (_) { return root.dataset.theme === "pastel-os" ? "pastel-os" : "hacker"; }
  };
  const apply = (theme, persist) => {
    root.dataset.theme = theme;
    if (persist) { try { window.parent.localStorage.setItem("ui_theme", theme); } catch (_) {} }
    button.textContent = theme === "pastel-os" ? "✦ PASTEL OS  /  >_ HACKER" : "[ THEME: HACKER ]  > PASTEL_OS";
    button.setAttribute("aria-pressed", String(theme === "pastel-os"));
    button.setAttribute("aria-label", `Switch to ${theme === "pastel-os" ? "Hacker" : "Pastel OS"} theme`);
    broadcast(theme);
    if (theme === "pastel-os") {
      button.style.cssText = "cursor:pointer;padding:8px 12px;border:2px solid #3B235A;border-radius:9999px;background:#FAF6EB;color:#3B235A;font:700 12px ui-monospace,Consolas,monospace;box-shadow:2px 2px 0 #3B235A";
    } else {
      button.style.cssText = "cursor:pointer;padding:8px 10px;border:1px solid #41534a;border-radius:8px;background:#172124;color:#f4f6ef;font:12px ui-monospace,Consolas,monospace";
    }
  };
  apply(read(), false);
  try { window.parent.document.addEventListener("load", () => broadcast(read()), true); } catch (_) {}
  button.addEventListener("click", () => apply(read() === "hacker" ? "pastel-os" : "hacker", true));
})();
