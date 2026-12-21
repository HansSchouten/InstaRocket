"""Streamlit entry point. The component sends explicit commands, never render-on-rerun."""

from datetime import datetime

import streamlit as st

from instarocket.storage import ROOT
from instarocket.studio.dashboard import Jobs, command, payload, studio_jobs
from instarocket.studio.editor import Studio
from instarocket.studio.trash import TrashCleanup

st.set_page_config(
    page_title="InstaRocket · Studio",
    page_icon="🚀",
    layout="wide",
    initial_sidebar_state="collapsed",
)
st.html("""<style>
header[data-testid="stHeader"],#MainMenu,[data-testid="stToolbar"],footer{display:none!important}
.stMainBlockContainer{max-width:none!important;padding:0!important}
[data-testid="stMainBlockContainer"]{max-width:none!important;padding:0!important}
[data-testid="stMainBlockContainer"] > div, .stMainBlockContainer .stVerticalBlock{gap:0}
.stApp{background:#101115}
[data-testid="stDialog"] video{max-height:61vh;background:black}
</style>""")


def current_hub(jobs):
    """Discard old worker classes when Streamlit hot-reloads the dashboard."""
    return isinstance(jobs, Jobs) and isinstance(getattr(jobs, "cleanup", None), TrashCleanup)


@st.cache_resource(validate=current_hub, show_spinner=False)
def hub():
    """Share a serial job runner and one trash expiry timer across Studio sessions."""
    return studio_jobs()


@st.dialog("Post bekijken", width="small")
def show_version(name, version):
    studio = Studio(name)
    variants = [*studio.versions(), "original"]
    final = studio.final_version()

    def label(key):
        if key == "original":
            title = "Origineel"
        else:
            title = f"Versie {len(variants) - variants.index(key)}"
            try:
                title += " · " + datetime.strptime(key, "%Y%m%d-%H%M%S-%f").strftime("%d-%m %H:%M")
            except ValueError:
                pass
        return title + (" · Definitief" if key == final else "")

    version = st.selectbox("Render", variants, index=variants.index(version), format_func=label)
    folder = studio.version(version)
    if st.button(
        "Definitieve keuze wissen" if version == final else "Kies deze versie als definitief",
        width="stretch",
    ):
        command(
            {
                "action": "final",
                "project": name,
                "project_id": st.session_state.project_id,
                "version": "" if version == final else version,
            },
            hub(),
        )
        st.rerun()
    st.video(str(folder / "reel.mp4"), format="video/mp4")
    col1, col2 = st.columns(2)
    with col1:
        st.download_button(
            "Download MP4",
            (folder / "reel.mp4").read_bytes(),
            file_name=f"{name}.mp4",
            mime="video/mp4",
            on_click="ignore",
            width="stretch",
            type="primary",
        )
    with col2:
        if (folder / "publicatie.zip").exists():
            st.download_button(
                "Publicatiepakket",
                (folder / "publicatie.zip").read_bytes(),
                file_name=f"{name}.zip",
                mime="application/zip",
                on_click="ignore",
                width="stretch",
            )
        else:
            st.download_button(
                "Publicatietekst",
                (folder / "post.txt").read_bytes(),
                file_name="post.txt",
                mime="text/plain",
                on_click="ignore",
                width="stretch",
            )
    with st.expander("Caption, hashtags en credits"):
        st.code((folder / "post.txt").read_text(encoding="utf-8"), language=None, wrap_lines=True)
    if st.button("Post verwijderen…", icon=":material/delete:", type="tertiary"):
        # Hand off to the same confirmation and save flow as the editor and post cards.
        st.session_state.response = {"action": "request_trash", "post": name}
        st.rerun()


def receive():
    cmd = st.session_state["studio"]["event"]
    if not cmd or st.session_state.get("last_event") == cmd["id"]:
        return
    st.session_state.last_event = cmd["id"]
    try:
        if cmd.get("project_id") and cmd["project_id"] != st.session_state.get("project_id"):
            raise ValueError("Je bent van project gewisseld. Heropen de post.")
        result = command(cmd, hub())
        if "project_id" in result:
            st.session_state.project_id = result["project_id"]
            st.session_state.active = ""
            st.session_state.global_queue = False
            st.session_state.job_id = None
        if cmd["action"] == "queue_scope":
            st.session_state.global_queue = cmd.get("global_queue") is True
        if cmd["action"] == "open":
            st.session_state.active = cmd["project"]
            st.session_state.job_id = None
            st.session_state.global_queue = False
        if (
            cmd["action"] in ("image", "text", "search", "script", "render", "revise")
            and st.session_state.get("active") == cmd["project"]
        ):
            st.session_state.job_id = cmd["id"]
        if cmd["action"] == "video":
            st.session_state.player = (cmd["project"], cmd["version"])
        st.session_state.response = {"id": cmd["id"], "action": cmd["action"], **result}
    except Exception as exc:  # noqa: BLE001 - display command failures in the editor
        st.session_state.response = {"id": cmd["id"], "error": str(exc)[:500]}


ui = ROOT / "ui"
editor = st.components.v2.component(
    "instarocket.editor",
    html=(ui / "editor.html").read_text(encoding="utf-8"),
    css="\n".join(
        (ui / f).read_text(encoding="utf-8")
        for f in ("studio.css", "workspace.css", "voice-picker.css", "planner.css", "post-menu.css")
    ),
    js="\n".join(
        (ui / f).read_text(encoding="utf-8")
        for f in ("planner.js", "post-menu.js", "voice-picker.js", "workspace.js", "editor.js")
    ),
)
reply = st.session_state.pop("response", {})
data = payload(
    st.session_state.get("active"),
    hub(),
    poll=reply.get("action") == "poll",
    project_id=st.session_state.get("project_id"),
    global_queue=st.session_state.get("global_queue", False),
    job_id=st.session_state.get("job_id"),
    previous=st.session_state.get("tick"),
)
if not data.get("delta"):
    st.session_state.project_id = data["workspace"]["project_id"]
    st.session_state.active = data["project"]
st.session_state.tick = data["tick"]
if not data["job"].get("running"):
    st.session_state.job_id = None
data["reply"] = reply
editor(key="studio", data=data, on_event_change=receive)
if player := st.session_state.pop("player", None):
    show_version(*player)
