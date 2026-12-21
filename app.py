"""Streamlit entry point. The component sends explicit commands, never render-on-rerun."""

from datetime import datetime
from html import escape
from math import gcd

import streamlit as st

from instarocket.projects import project
from instarocket.rendering.video import FPS
from instarocket.storage import ROOT, load
from instarocket.voice.catalog import VOICES
from instarocket.studio.dashboard import LAZY_ACTIONS, Jobs, command, payload, studio_jobs
from instarocket.studio.editor import Studio
from instarocket.studio.streaming import Playlist, PreviewServer
from instarocket.studio.trash import TrashCleanup

st.set_page_config(
    page_title="InstaRocket · Studio",
    page_icon="🚀",
    layout="wide",
    initial_sidebar_state="collapsed",
)
ui = ROOT / "ui"
st.html("""<style>
header[data-testid="stHeader"],#MainMenu,[data-testid="stToolbar"],footer{display:none!important}
.stMainBlockContainer{max-width:none!important;padding:0!important}
[data-testid="stMainBlockContainer"]{max-width:none!important;padding:0!important}
[data-testid="stMainBlockContainer"] > div, .stMainBlockContainer .stVerticalBlock{gap:0}
.stApp{background:#101115}
div[data-testid="stDialog"]{background:#040609aa;backdrop-filter:blur(7px)}
</style>""")
st.html(ui / "post-viewer.css")
publication = st.components.v2.component(
    "instarocket.publication",
    html=(ui / "publication.html").read_text(encoding="utf-8"),
    js=(ui / "publication.js").read_text(encoding="utf-8"),
    isolate_styles=False,
)


def current_hub(jobs):
    """Discard old worker classes when Streamlit hot-reloads the dashboard."""
    return isinstance(jobs, Jobs) and isinstance(getattr(jobs, "cleanup", None), TrashCleanup)


@st.cache_resource(validate=current_hub, show_spinner=False)
def hub():
    """Share the project workers and the trash expiry timer across sessions."""
    return studio_jobs()


@st.cache_resource(show_spinner=False)
def preview_server():
    return PreviewServer()


def render_preview(data):
    if data.get("delta") and "_clips" not in data:
        return
    movie, clips = data.pop("_render_movie", None), data.pop("_clips", [])
    data.update(render_preview="", clips=[])
    if not movie and not clips:
        st.session_state.pop("playlist", None)
        return
    if "playlist" not in st.session_state:
        playlist = Playlist()
        st.session_state.playlist = playlist, preview_server().attach(playlist)
    playlist, prefix = st.session_state.playlist
    paths = [c["path"] for c in clips]
    urls = playlist.update(paths + ([movie] if movie else []))
    if movie in urls:
        data["render_preview"] = prefix + urls[movie]
    for clip in clips:
        path = clip.pop("path")
        if path in urls:
            data["clips"].append(dict(clip, src=prefix + urls[path]))


def post_author(project, group):
    mark = escape(project[:1].upper())
    return (
        f'<div class="postAuthor"><span class="postAvatar" '
        f'aria-hidden="true">{mark}</span><div><strong>{escape(project)}</strong>'
        f"<small>{escape(group)}</small></div></div>"
    )


def close_player():
    st.session_state.pop("player", None)


def show_version(name, version, author):
    studio = Studio(project(st.session_state.project_id), name)
    variants = [*studio.versions(), "original"]
    final = studio.final_version()
    snapshot = studio.draft_for(version)
    width, height = snapshot["width"], snapshot["height"]
    speakers = {"original": studio.project.get("voice")}
    for key in variants:
        if key != "original":
            speakers[key] = load(studio.version(key) / "ready.json").get("voice")

    def label(key):
        if key == "original":
            title = "Origineel"
        else:
            title = f"Versie {len(variants) - variants.index(key)}"
            try:
                title += " · " + datetime.strptime(key, "%Y%m%d-%H%M%S-%f").strftime("%d-%m %H:%M")
            except ValueError:
                pass
        if voice := VOICES.get(speakers[key]):
            title += f" · {voice.model} · {voice.label}"
        return title + (" · Definitief" if key == final else "")

    with st.container(key="postViewer"):
        preview, details = st.columns(
            [40, 60] if width < height else [52, 48],
            gap="medium",
            vertical_alignment="top" if width < height else "center",
        )
    with details.container(
        key="postHeader", horizontal=True, vertical_alignment="center", wrap=False
    ):
        st.html(author)
        menu = st.popover("", icon=":material/more_horiz:", type="tertiary", help="Postacties")
    controls = menu.container(key="postActions", gap="xxsmall", width=250)
    version = controls.selectbox(
        "Versie", variants, index=variants.index(version), format_func=label
    )
    st.session_state.player = (name, version)
    folder = studio.version(version)
    snapshot = studio.draft_for(version)
    width, height = snapshot["width"], snapshot["height"]
    divisor = gcd(width, height)
    frames = sum(row["frames"] for row in snapshot["scenes"])
    minutes, seconds = divmod(round(frames / FPS), 60)
    preview.video(str(folder / "reel.mp4"), format="video/mp4")
    text = (folder / "post.txt").read_text(encoding="utf-8").strip()
    parts = {key: folder / f"{key}.txt" for key in ("caption", "hashtags", "credits")}
    with details:
        publication(
            key="publication",
            data={
                "version": label(version),
                "full": text,
                "parts": {
                    key: path.read_text(encoding="utf-8").strip() if path.is_file() else ""
                    for key, path in parts.items()
                },
                "portrait": width < height,
            },
        )
    controls.caption(
        f"{minutes}:{seconds:02d} · {width // divisor}:{height // divisor} · {width} × {height} px"
    )
    if controls.button(
        "Definitieve keuze wissen" if version == final else "Als definitief kiezen",
        icon=":material/undo:" if version == final else ":material/check_circle:",
        type="tertiary",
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
    with controls:
        filename = name if version == "original" else f"{name}-{snapshot.get('voice') or 'video'}-{version}"
        st.download_button(
            "MP4 downloaden",
            (folder / "reel.mp4").read_bytes(),
            file_name=f"{filename}.mp4",
            mime="video/mp4",
            icon=":material/download:",
            on_click="ignore",
            width="stretch",
            type="tertiary",
        )
        package = folder / "publicatie.zip"
        has_zip = package.is_file()
        st.download_button(
            "Publicatiepakket" if has_zip else "Publicatietekst",
            (package if has_zip else folder / "post.txt").read_bytes(),
            file_name=f"{filename}.zip" if has_zip else "post.txt",
            mime="application/zip" if has_zip else "text/plain",
            icon=":material/folder_zip:" if has_zip else ":material/description:",
            type="tertiary",
            on_click="ignore",
            width="stretch",
        )
    if controls.button(
        "Post verwijderen…",
        icon=":material/delete:",
        type="tertiary",
        width="stretch",
        key="removeViewedPost",
    ):
        # Hand off to the same confirmation and save flow as the editor and post cards.
        close_player()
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
        if "project_id" in result or cmd["action"] == "open":
            close_player()
        if "project_id" in result:
            st.session_state.project_id = result["project_id"]
            st.session_state.active = ""
            st.session_state.global_queue = False
            st.session_state.history_limit = 100
            st.session_state.job_id = None
        if cmd["action"] == "queue_scope":
            st.session_state.global_queue = cmd.get("global_queue") is True
            st.session_state.history_limit = 100
        if cmd["action"] == "older_jobs":
            st.session_state.history_limit = st.session_state.get("history_limit", 100) + 100
        if cmd["action"] == "open":
            st.session_state.active = cmd["project"]
            st.session_state.job_id = None
            st.session_state.global_queue = False
        if (
            cmd["action"] in ("image", "search", "script", "render", "revise", "fragment")
            and st.session_state.get("active") == cmd["project"]
        ):
            st.session_state.job_id = cmd["id"]
        if cmd["action"] == "video":
            st.session_state.player = (cmd["project"], cmd["version"])
        st.session_state.response = {"id": cmd["id"], "action": cmd["action"], **result}
    except Exception as exc:  # noqa: BLE001 - display command failures in the editor
        st.session_state.response = {"id": cmd["id"], "action": cmd["action"], "error": str(exc)[:500]}


editor = st.components.v2.component(
    "instarocket.editor",
    html=(ui / "editor.html").read_text(encoding="utf-8"),
    css="\n".join(
        (ui / f).read_text(encoding="utf-8")
        for f in (
            "studio.css",
            "clip-editor.css",
            "workspace.css",
            "scene-editor.css",
            "storyboard.css",
            "voice-picker.css",
            "planner.css",
            "post-menu.css",
        )
    ),
    js="\n".join(
        (ui / f).read_text(encoding="utf-8")
        for f in (
            "planner.js",
            "post-menu.js",
            "voice-picker.js",
            "scene-editor.js",
            "blueprint-changes.js",
            "job-log.js",
            "workspace.js",
            "render-preview.js",
            "clip-editor.js",
            "editor.js",
        )
    ),
)
reply = st.session_state.pop("response", {})
player = st.session_state.get("player")
# A late background request can arrive just after the viewer opens.
lazy = not player and reply.get("action") in LAZY_ACTIONS and bool(st.session_state.get("tick"))
data = payload(
    st.session_state.get("active"),
    hub(),
    poll=not player and reply.get("action") == "poll",
    project_id=st.session_state.get("project_id"),
    global_queue=st.session_state.get("global_queue", False),
    job_id=st.session_state.get("job_id"),
    previous=st.session_state.get("tick"),
    lazy=lazy,
    history_limit=st.session_state.get("history_limit", 100),
)
if not data.get("delta"):
    st.session_state.project_id = data["workspace"]["project_id"]
    st.session_state.active = data["project"]
st.session_state.tick = data["tick"]
if not lazy and not data["job"].get("running"):
    st.session_state.job_id = None
data["reply"] = reply
render_preview(data)
if player:
    workspace = data["workspace"]
    post = next((p for p in workspace["posts"] if p["id"] == player[0]), None)
    if not post:
        close_player()
        player = None
data["player_open"] = bool(player)
editor(key="studio", data=data, on_event_change=receive)
if player:
    project_id = workspace["project_id"]
    group = next((g["name"] for g in workspace["post_types"] if g["id"] == post["post_type_id"]), "Zonder posttype")
    viewer = st.dialog(post["title"], width=912, on_dismiss=close_player)(show_version)
    viewer(
        *player,
        author=post_author(workspace["projects"][project_id], group),
    )
