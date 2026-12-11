"""Static visual assets. The isolated GSAP hero receives no application data."""
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote
import streamlit as st
import streamlit.components.v1 as components

ASSETS = Path(__file__).with_name("assets")

@lru_cache(maxsize=1)
def matrix_uri() -> str:
    return "data:image/svg+xml," + quote((ASSETS / "matrix.svg").read_text(encoding="utf-8"))

def hero_html() -> str:
    # Read the template on rerun so UI text edits do not stay in a stale cache.
    html = (ASSETS / "hero.html").read_text(encoding="utf-8").replace("__MATRIX_BG__", matrix_uri()).replace(
        "__GSAP__", (ASSETS / "vendor" / "gsap.min.js").read_text(encoding="utf-8")
    )
    pastel_css = '''
[data-theme="pastel-os"] body{background:#B892FF;color:#3B235A;font-family:"Be Vietnam Pro","Segoe UI",Arial,sans-serif}
[data-theme="pastel-os"] .hero{height:448px;border:2px solid #3B235A;border-radius:8px;background:#FAF6EB;padding-top:58px;box-shadow:4px 4px 0 #3B235A}
[data-theme="pastel-os"] .hero:before{content:"GEMMA / TERMINAL STUDIO                                      −   □   ×";position:absolute;z-index:5;left:0;right:0;top:0;height:40px;padding:11px 18px;background:#C7A8FF;border-bottom:2px solid #3B235A;color:#3B235A;font:700 12px ui-monospace,Consolas,monospace;letter-spacing:.5px;pointer-events:none}
[data-theme="pastel-os"] .grid{background-image:linear-gradient(#3B235A0d 1px,transparent 1px),linear-gradient(90deg,#3B235A0d 1px,transparent 1px);background-size:24px 24px}
[data-theme="pastel-os"] .rain,[data-theme="pastel-os"] .scan{display:none!important}
[data-theme="pastel-os"] .top{color:#3B235A}
[data-theme="pastel-os"] .mark{background:#F2A2C6;color:#3B235A}
[data-theme="pastel-os"] .tool,[data-theme="pastel-os"] .mode{background:#EFE6FF;color:#3B235A;border:2px solid #3B235A;box-shadow:2px 2px 0 #3B235A}
[data-theme="pastel-os"] .tool:hover,[data-theme="pastel-os"] .mode:hover{background:#F2A2C6;border-color:#3B235A}
[data-theme="pastel-os"] .mode[aria-pressed="true"]{background:#C7A8FF;color:#3B235A;border-color:#3B235A}
[data-theme="pastel-os"] h1,[data-theme="pastel-os"] .spec b{color:#3B235A}
[data-theme="pastel-os"] .accent,[data-theme="pastel-os"] .prompt,[data-theme="pastel-os"] .cursor{color:#B875A7;background-color:#F2A2C6}
[data-theme="pastel-os"] .sub,[data-theme="pastel-os"] .spec,[data-theme="pastel-os"] .preview,[data-theme="pastel-os"] .preview small{color:#6E5494}
[data-theme="pastel-os"] .footer{border-color:#3B235A}
[data-theme="pastel-os"] .orbit,[data-theme="pastel-os"] .core{border-color:#9A7BC5;background-color:#EFE6FF;box-shadow:none}
[data-theme="pastel-os"] .aura{background:radial-gradient(circle,#F2A2C655,transparent 65%)}
[data-theme="pastel-os"] .glyph{color:#3B235A}
[data-theme="pastel-os"] .float-label{background:#EFE6FF;border:2px solid #3B235A;color:#3B235A}
@media(max-width:610px){[data-theme="pastel-os"] .hero{padding-top:58px}}
'''
    html = html.replace("</style>", pastel_css + "</style>", 1)
    html = html.replace("<style>", "<script>try{document.documentElement.dataset.theme=window.parent.document.documentElement.dataset.theme||window.parent.localStorage.getItem('ui_theme')||'hacker';}catch(_){document.documentElement.dataset.theme='hacker';}</script><style>", 1)
    html = html.replace("const root=document.documentElement, stage=document.querySelector('.hero'), mm=gsap.matchMedia();", "const root=document.documentElement, stage=document.querySelector('.hero'), mm=gsap.matchMedia();" + chr(10) + "const syncTheme=()=>{try{root.dataset.theme=window.parent.document.documentElement.dataset.theme||'hacker';}catch(_){root.dataset.theme='hacker';}};window.addEventListener('message',e=>{if(e.data?.type==='ui-theme')root.dataset.theme=e.data.theme;});syncTheme();try{new MutationObserver(syncTheme).observe(window.parent.document.documentElement,{attributes:true,attributeFilter:['data-theme']});}catch(_){}")
    return html

def apply_theme() -> None:
    css = (ASSETS / "theme.css").read_text(encoding="utf-8").replace("__MATRIX_BG__", matrix_uri())
    # Keep all theme rules inside one style element; the source file historically
    # carried its own closing tag for Streamlit's markdown renderer.
    css = css.replace("<style>", "", 1).replace("</style>", "")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)

def render_theme_toggle() -> None:
    """Theme bridge runs in a same-origin component and updates the parent document in place."""
    script = (ASSETS / "theme.js").read_text(encoding="utf-8")
    components.html(f'''<div class="theme-control"><button id="theme-toggle" type="button" aria-label="Switch theme"></button></div>
    <style>html,body{{margin:0;background:transparent;font:12px ui-monospace,Consolas,monospace}}.theme-control{{padding:4px 0}}button{{cursor:pointer;padding:8px 10px;border:1px solid #41534a;border-radius:8px;background:#172124;color:#f4f6ef;font:inherit}}</style>
    <script>{script}</script>''', height=48, scrolling=False)

def set_matrix_visibility(enabled: bool) -> None:
    if not enabled:
        st.markdown('<style>.stApp::before{opacity:0!important;animation-play-state:paused!important}</style>', unsafe_allow_html=True)

def render_workspace_transition(workspace: str) -> None:
    """Run a short GSAP wipe only when the selected workspace changes."""
    previous = st.session_state.get("workspace_transition_previous")
    st.session_state.workspace_transition_previous = workspace
    if previous is None or previous == workspace:
        return
    gsap = (ASSETS / "vendor" / "gsap.min.js").read_text(encoding="utf-8")
    components.html(f'''<div id="workspace-wipe" aria-hidden="true"></div><script>{gsap}</script>
    <style>#workspace-wipe{{position:fixed;inset:0;background:#b8ff5c;z-index:999999;pointer-events:none;transform-origin:left center}}</style>
    <script>gsap.fromTo('#workspace-wipe',{{scaleX:1}},{{scaleX:0,duration:.62,ease:'power3.inOut',transformOrigin:'right center'}});</script>''', height=0)


def render_hero(rain_enabled: bool = True) -> None:
    first_entrance = not st.session_state.get('gemma_entrance_played', False)
    st.session_state.gemma_entrance_played = True
    html = hero_html().replace('__RAIN_ENABLED__', str(rain_enabled).lower()).replace('__ENTRANCE__', str(first_entrance).lower())
    if hasattr(st, "iframe"):
        st.iframe(html, height=456, alt="Gemma Terminal Studio")
    else:
        components.html(html, height=456, scrolling=False)



