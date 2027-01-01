"""네이버 AI 조사기 — Streamlit UI.

Pipeline: AI plan → Naver search (+ map) → date-balanced sampling → blog body
reading → per-chunk fact extraction → streamed final analysis with linked sources.
The pipeline itself is research.py, shared with the Android app (android/);
logic lives in research.py / naver.py / crawler.py / gemini.py / prompts.py / report.py / history.py.
"""
from __future__ import annotations

import hashlib
import hmac
import html
import io
import ipaddress
import os
import socket
import time
from typing import Any
from urllib.parse import urlsplit

import requests
import streamlit as st
from streamlit.errors import StreamlitAuthError

import auth
import config
import gemini
import history
import naver
import prompts
import report
import research
from config import get_setting
from research import RECENCY_OPTIONS, SORT_OPTIONS, SOURCE_ORDER

PAGE_SIZE = 30

MODE_ICONS = {
    prompts.AUTO: ":material/auto_awesome:", "food": ":material/restaurant:",
    "tech": ":material/devices:", "travel": ":material/flight_takeoff:",
}

st.set_page_config(
    page_title="네이버 리서치", page_icon=":material/travel_explore:", layout="centered",
    initial_sidebar_state="collapsed",
)
# Colours, radius and borders come from .streamlit/config.toml; this adds type and layout.
st.markdown(
    """<style>
    @import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css');
    .stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea, .stApp button,
    .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp td, .stApp th, .stApp summary {
      font-family: 'Pretendard Variable', Pretendard, -apple-system, BlinkMacSystemFont, system-ui,
                   'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif !important;
    }
    .stApp {letter-spacing: -0.01em;}
    /* Korean: break lines between words, not inside them; still wrap long URLs. */
    .stApp p, .stApp li, .stApp label, .stApp td, .stApp th, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
    .stApp summary, .stApp .stCaption, .stApp [data-testid="stMarkdownContainer"], .stApp button,
    .hero, .result-head, .chip {word-break: keep-all; overflow-wrap: anywhere;}
    /* Solid header so the toolbar never sits on top of scrolled text. */
    header[data-testid="stHeader"] {background: rgba(250, 250, 248, 0.94); backdrop-filter: blur(6px);
                                    border-bottom: 1px solid #E3E5DF;}
    div[data-testid="stDecoration"] {display: none;}
    .block-container {max-width: 820px; padding-top: 4rem; padding-bottom: 6rem;}
    .stMarkdown table {display: block; overflow-x: auto; font-size: 0.92rem;}
    .stMarkdown h3 {font-size: 1.12rem; font-weight: 700; margin-top: 1.4rem;}
    .stMarkdown h4 {font-size: 1.02rem; font-weight: 700;}
    input, textarea {font-size: 16px !important;}  /* iPhone: no auto-zoom on focus */
    textarea {word-break: keep-all;}

    .hero {margin: 0 0 1.4rem;}
    .hero .eyebrow {font-size: 0.72rem; font-weight: 700; letter-spacing: 0.16em; color: #1F6F5C;}
    .hero h1 {font-size: 2.1rem; font-weight: 800; letter-spacing: -0.035em; line-height: 1.2; margin: 0.35rem 0 0.4rem; padding: 0;}
    .hero p {color: #5B635F; margin: 0; font-size: 0.98rem;}

    .result-head {margin: 0.4rem 0 0.2rem;}
    .result-head .label {font-size: 0.72rem; font-weight: 700; letter-spacing: 0.16em; color: #1F6F5C;}
    .result-head h2 {font-size: 1.55rem; font-weight: 800; letter-spacing: -0.03em; margin: 0.25rem 0 0.3rem; padding: 0;}
    .result-head .meta {color: #6B736F; font-size: 0.86rem;}
    .chips {display: flex; flex-wrap: wrap; gap: 0.4rem; margin: 0.8rem 0 0.4rem;}
    .chip {background: #FFFFFF; border: 1px solid #E3E5DF; border-radius: 999px; padding: 0.22rem 0.75rem;
           font-size: 0.84rem; color: #5B635F;}
    .chip b {color: #1D2321; font-weight: 700; margin-left: 0.2rem;}
    .section-title {font-size: 0.78rem; font-weight: 700; letter-spacing: 0.14em; color: #6B736F;
                    margin: 2rem 0 0.6rem; text-transform: uppercase;}

    div[data-testid="stButtonGroup"], div[data-testid="stButtonGroup"] > div {flex-wrap: wrap; row-gap: 0.4rem;}

    @media (max-width: 640px) {
      .block-container {padding-left: 0.9rem; padding-right: 0.9rem; padding-top: 3.6rem;}
      .hero h1 {font-size: 1.7rem;}
      .result-head h2 {font-size: 1.3rem;}
      div[data-testid="stButton"] button, div[data-testid="stDownloadButton"] button,
      div[data-testid="stFormSubmitButton"] button {min-height: 2.9rem;}
    }
    </style>""",
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------- access
def login_title() -> None:
    st.markdown('<div class="hero"><div class="eyebrow">NAVER RESEARCH</div><h1>네이버 리서치</h1></div>', unsafe_allow_html=True)


def require_login() -> None:
    """Stop here unless the visitor may use the app: Google login when it is set up, else APP_PASSWORD."""
    if auth.google_login_required():
        require_google_login()
    else:
        require_password()


def require_google_login() -> None:
    if not auth.allowed_emails():
        login_title()
        st.error("Secrets에 ALLOWED_EMAILS(허용할 Google 이메일)가 없어 앱을 잠갔습니다.")
        st.stop()
    if st.user.get("is_logged_in"):
        if auth.is_allowed(st.user):
            return
        login_title()
        st.error(f"{st.user.get('email') or '이 계정'}은(는) 이 앱을 쓸 수 있는 계정이 아닙니다.")
        if st.button("다른 계정으로 로그인", icon=":material/logout:", width="stretch"):
            st.logout()
        st.stop()
    login_title()
    if st.button("Google 계정으로 로그인", type="primary", icon=":material/login:", width="stretch"):
        try:
            st.login()
        except StreamlitAuthError:
            st.error("Google 로그인 설정이 완성되지 않았습니다. Secrets의 [auth] 항목을 확인하세요.")
    st.stop()


def require_password() -> None:
    """If APP_PASSWORD is set (.env or Secrets), ask for it before anything else."""
    password = get_setting("APP_PASSWORD")
    if not password or st.session_state.get("authed"):
        return
    login_title()
    with st.form("login"):
        entered = st.text_input("비밀번호", type="password")
        submitted = st.form_submit_button("들어가기", type="primary", width="stretch")
    if submitted:
        fails = st.session_state.get("login_fails", 0)
        if fails >= 3:
            time.sleep(min(fails, 10))  # slow down guessing
        if hmac.compare_digest(entered.encode("utf-8"), password.encode("utf-8")):
            st.session_state["authed"] = True
            st.session_state.pop("login_fails", None)
            st.rerun()
        st.session_state["login_fails"] = fails + 1
        st.error("비밀번호가 맞지 않습니다.")
    st.stop()


# ---------------------------------------------------------------- cached API calls
class _PartialResult(Exception):
    """Raised inside the cached function so results with failed searches are not cached."""

    def __init__(self, payload: Any):
        super().__init__("partial")
        self.payload = payload


@st.cache_data(ttl=600, show_spinner=False)
def _cached_collect(queries, sources, client_id, client_secret, display, sorts, api_base):
    payload = naver.collect_results(list(queries), list(sources), client_id, client_secret, display, list(sorts), api_base)
    if payload[2]:
        raise _PartialResult(payload)
    return payload


def collect(queries, sources, client_id, client_secret, display, sorts, api_base):
    try:
        return _cached_collect(tuple(queries), tuple(sources), client_id, client_secret, display, tuple(sorts), api_base)
    except _PartialResult as partial:
        return partial.payload


@st.cache_data(ttl=600, show_spinner=False)
def cached_local(query: str, client_id: str, client_secret: str, api_base: str) -> list[dict[str, str]]:
    return naver.search_local(query, client_id, client_secret, api_base)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_models(api_key: str) -> list[dict[str, Any]]:
    return gemini.list_models(api_key)


# ---------------------------------------------------------------- phone access helpers
def lan_url() -> str | None:
    """This PC's network address, for opening the app on a phone on the same Wi-Fi."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))  # UDP connect sends nothing; it just picks the default-route interface
            ip = s.getsockname()[0]
    except OSError:
        return None
    address = ipaddress.ip_address(ip)
    if address.is_loopback or not address.is_private:
        return None
    return f"http://{ip}:{st.get_option('server.port')}"


def qr_png(url: str) -> bytes | None:
    try:
        import segno
    except ImportError:
        return None
    buffer = io.BytesIO()
    segno.make(url, error="m").save(buffer, kind="png", scale=6, border=2)
    return buffer.getvalue()


# ---------------------------------------------------------------- sidebar
def load_run(run_id: str) -> None:
    run = history.load(run_id)
    if run:
        st.session_state["run"] = run
        st.session_state["topic_input"] = run["topic"]
        st.session_state["request_input"] = run.get("request", "")
        st.session_state["mode"] = run.get("mode", prompts.AUTO)
        st.session_state["page_limit"] = PAGE_SIZE


def delete_run(run_id: str) -> None:
    history.delete(run_id)
    current = st.session_state.get("run")
    if current and current.get("id") == run_id:
        st.session_state.pop("run", None)


def sidebar() -> tuple[str, str, str]:
    with st.sidebar:
        st.markdown('<div class="section-title" style="margin-top:0">연결 상태</div>', unsafe_allow_html=True)
        naver_id = get_setting("NAVER_API_KEY_ID")
        naver_secret = get_setting("NAVER_API_KEY")
        gemini_key = get_setting("GEMINI_API_KEY")
        if naver_id and naver_secret:
            st.markdown(":material/check_circle: NAVER 검색")
        else:
            st.markdown(":red[:material/error:] NAVER 키 없음")
            naver_id = st.text_input("NAVER API HUB Client ID", key="naver_id_input")
            naver_secret = st.text_input("NAVER API HUB Client Secret", type="password", key="naver_secret_input")
        if gemini_key:
            st.markdown(":material/check_circle: Gemini AI")
        else:
            st.markdown(":red[:material/error:] Gemini 키 없음")
            gemini_key = st.text_input("Gemini API Key", type="password", key="gemini_key_input")
        names = config.secret_names()
        if names and not (naver_id and naver_secret and gemini_key):
            st.caption(
                "Secrets에 있는 이름: " + ", ".join(names) +
                " — 키 이름을 NAVER_CLIENT_ID, NAVER_CLIENT_SECRET, GEMINI_API_KEY로 맞춰 주세요."
            )

        if os.name == "nt":  # running on the Windows PC, not on Streamlit Cloud
            with st.expander("휴대폰에서 열기", icon=":material/smartphone:"):
                url = lan_url()
                if url:
                    png = qr_png(url)
                    if png:
                        st.image(png, width=180)
                    st.code(url, language=None)
                    st.caption(
                        "휴대폰을 이 PC와 같은 Wi-Fi에 연결하고 카메라로 QR을 찍으세요. "
                        "열리지 않으면 allow_phone_access.bat을 한 번 실행하세요."
                    )
                    if not get_setting("APP_PASSWORD"):
                        st.warning("같은 Wi-Fi의 누구나 접속할 수 있습니다. .env에 APP_PASSWORD를 설정하세요.")
                else:
                    st.caption("이 PC의 네트워크 주소를 찾지 못했습니다.")

        with st.expander("API 사용량 확인", icon=":material/monitoring:"):
            st.caption("한도는 키 기준으로 Google·네이버가 셉니다. 웹과 폰 앱에서 쓴 양이 함께 보입니다.")
            for link in research.USAGE_LINKS:
                st.link_button(link["label"], link["url"], width="stretch")
                st.caption(link["hint"])

        with st.expander("최근 조사 기록", icon=":material/history:"):
            records = history.list_records()
            if not records:
                st.caption("아직 기록이 없습니다.")
            for record in records:
                st.button(
                    f"{record['created'][5:16]} · {record['topic'][:24]}",
                    key=f"hist_{record['id']}",
                    on_click=load_run,
                    args=(record["id"],),
                    width="stretch",
                )
            if records and os.name != "nt":
                st.caption("클라우드에서는 앱이 재시작되면 기록이 지워집니다. 필요한 결과는 내려받아 두세요.")

        google = auth.google_login_required()
        if google:
            st.caption(f"로그인: {st.user.get('email')}")
        if (google or get_setting("APP_PASSWORD")) and st.button("로그아웃", icon=":material/logout:", width="stretch"):
            st.session_state.clear()
            if google:
                st.logout()
            else:
                st.rerun()
    return naver_id.strip(), naver_secret.strip(), gemini_key.strip()


# ---------------------------------------------------------------- voice input
def mic_allowed() -> bool:
    """Browsers give a page the microphone only over https or on the PC itself, not at http://192.168..."""
    url = urlsplit(st.context.url or "")
    return url.scheme != "http" or url.hostname in ("localhost", "127.0.0.1", "::1")


def listen(recording: Any, kind: str, gemini_key: str) -> dict[str, Any] | None:
    """What was said in `recording`, or None after telling the user why not."""
    try:
        with st.spinner("말씀하신 내용을 글로 옮기고 있어요..."):
            return research.transcribe(recording.getvalue(), kind, gemini_key, services=services())
    except research.ResearchError as exc:
        st.warning(str(exc))
        return None


def topic_by_voice(gemini_key: str) -> bool:
    """Fill the search form from a new recording; True when the research should start right away.
    Must run before the form: its fields cannot be set after they are drawn."""
    if not mic_allowed():
        st.caption(":material/mic_off: 이 주소(http)에서는 브라우저가 마이크를 막습니다. https 주소로 열면 말로 입력할 수 있어요.")
        return False
    recording = st.audio_input(
        "말로 조사하기", key="voice_topic",
        help="마이크를 눌러 말하고, 다시 눌러 끝내면 바로 조사를 시작합니다. 녹음은 글로 옮기려고 Google Gemini로 보내며 이 앱에는 저장하지 않습니다.",
    )
    # The recorder keeps its recording, and every click on the page runs all of this again.
    if recording is None or st.session_state.get("voice_done") == recording.file_id:
        return False
    st.session_state["voice_done"] = recording.file_id
    heard = listen(recording, "topic", gemini_key)
    if not heard:
        return False
    st.session_state["topic_input"] = heard["topic"]
    # Also when empty: a request left from the last research must not go into this one unseen.
    st.session_state["request_input"] = heard["request"]
    said = f"들은 말: “{report.escape_md(heard.get('heard') or heard['topic'])}”"
    if not heard.get("clear", True):
        st.warning(f"{said}\n\n주변 소리가 커서 잘못 들었을 수 있어요. 아래 칸이 맞으면 **조사 시작**을 누르고, 아니면 다시 말해 주세요.")
        return False
    st.caption(f":material/check: {said} — 조사를 시작했어요. 잘못 들었으면 다시 말하거나 고쳐서 **조사 시작**을 누르세요.")
    return True


# ---------------------------------------------------------------- research run
class StreamlitReporter(research.Reporter):
    """Shows pipeline progress in an st.status box and streams the answer into a placeholder."""

    def __init__(self, status: Any = None, live: Any = None):
        self.status = status
        self.live = live
        self.bar: Any = None
        self.text = ""

    def stage(self, label: str) -> None:
        if self.status is not None:
            self.status.update(label=label)

    def note(self, text: str, icon: str = "") -> None:
        if self.status is not None:
            self.status.write(f":material/{icon}: {text}" if icon else text)

    def progress(self, fraction: float, text: str) -> None:
        if self.status is None:
            return
        if self.bar is None:
            self.bar = self.status.progress(0.0, text=text)
        self.bar.progress(min(max(fraction, 0.0), 1.0), text=text)

    def answer_delta(self, text: str) -> None:
        self.text += text
        if self.live is not None:
            self.live.markdown(report.for_display(self.text))

    def answer_reset(self, message: str) -> None:
        self.text = ""
        if self.live is not None:
            self.live.info(message, icon=":material/refresh:")


def services() -> research.Services:
    return research.Services(
        collect=collect, search_local=cached_local, list_models=cached_models,
        api_base=get_setting("NAVER_API_BASE", naver.DEFAULT_API_BASE),
        free_models=get_setting("GEMINI_FREE_MODELS"),
    )


def run_research(options: research.Options, keys: research.Keys) -> None:
    status = st.status("조사를 시작합니다...", expanded=True)
    live = st.empty()
    try:
        outcome = research.run(options, keys, StreamlitReporter(status, live), services())
    except research.ResearchError as exc:
        live.empty()
        status.update(label="조사 실패", state="error", expanded=True)
        st.error(str(exc))
        return
    live.empty()
    if outcome["type"] == "direct":
        # Not something to research (e.g. a question about the app): answered, not searched.
        status.update(label="검색할 주제가 아니라서 바로 답했습니다", state="complete", expanded=False)
        st.session_state["direct_reply"] = {"question": outcome["question"], "reply": outcome["reply"]}
        return
    status.update(label="조사 완료", state="complete", expanded=False)
    run = outcome["run"]
    st.session_state["run"] = run
    st.session_state["page_limit"] = PAGE_SIZE
    try:
        history.save(run)
    except OSError as exc:
        st.toast(f"조사 기록 저장 실패: {exc}")


# ---------------------------------------------------------------- result view
def render_run(run: dict[str, Any], model: str, gemini_key: str) -> None:
    results = run["results"]
    linked, cited, invalid = report.link_citations(run["summary"], results)

    meta = " · ".join(html.escape(x) for x in (
        run["created"], run.get("mode_label", ""), ", ".join(run["source_labels"]), run["recency_label"]) if x)
    chips = research.summary_chips(run, len(cited))
    st.markdown(
        f"""<div class="result-head">
          <div class="label">RESULT</div>
          <h2>{html.escape(run['topic'])}</h2>
          <div class="meta">{meta}</div>
          <div class="chips">{''.join(f'<span class="chip">{html.escape(name)}<b>{value}</b></span>' for name, value in chips)}</div>
        </div>""",
        unsafe_allow_html=True,
    )

    if run["errors"]:
        with st.expander(f"일부 검색 실패 {len(run['errors'])}건 — 나머지 결과로 분석했습니다", icon=":material/warning:"):
            for error in run["errors"]:
                st.text(error)
    with st.expander("검색 상세", icon=":material/info:"):
        st.markdown(research.details_markdown(run))

    st.markdown('<div class="section-title">AI 분석</div>', unsafe_allow_html=True)
    for notice in research.answer_notices(run):
        (st.info if notice["level"] == "info" else st.warning)(notice["text"])
    with st.container(border=True):
        st.markdown(report.for_display(linked))
        st.caption(f"분석 모델 {run['model_version'] or run['model_id']}")
    if invalid:
        st.warning(f"AI가 없는 출처 번호 {invalid}를 썼습니다. 그 문장은 근거가 확인되지 않은 것으로 보세요.")
    if cited:
        with st.expander(f"인용된 출처 {len(cited)}개", icon=":material/link:"):
            st.markdown(report.cited_sources_markdown(results, cited))
    if run.get("places"):
        with st.expander(f"지도 정보 {len(run['places'])}곳", icon=":material/map:"):
            st.markdown(report.places_markdown(run["places"]))
    elif run.get("map_note"):
        st.caption(f":material/map: {run['map_note']}")
    if run.get("extracts"):
        with st.expander(f"1차 추출 자료 {len(run['extracts'])}묶음", icon=":material/fact_check:"):
            for i, text in enumerate(run["extracts"], start=1):
                st.markdown(f"**묶음 {i}**")
                st.markdown(report.for_display(report.link_citations(text, results)[0]))

    d1, d2, d3 = st.columns(3)
    safe_name = research.safe_filename(run["topic"])
    d1.download_button("보고서", report.to_markdown(run).encode("utf-8"), f"{safe_name}.md", "text/markdown",
                       icon=":material/description:", width="stretch")
    d2.download_button("엑셀(CSV)", report.to_csv(run), f"{safe_name}.csv", "text/csv",
                       icon=":material/table_chart:", width="stretch")
    d3.download_button("원본 JSON", report.to_json(run), f"{safe_name}.json", "application/json",
                       icon=":material/data_object:", width="stretch")

    render_sources(run)
    render_chat(run, model, gemini_key)
    st.button("이 조사 기록 삭제", icon=":material/delete:", type="tertiary", on_click=delete_run, args=(run["id"],))


def render_sources(run: dict[str, Any]) -> None:
    results = run["results"]
    if not results:
        return
    st.markdown('<div class="section-title">수집된 자료</div>', unsafe_allow_html=True)
    st.caption("'본문' 표시는 원문까지 읽은 글입니다. 나머지는 네이버 검색 API의 짧은 요약문만 사용했습니다.")
    labels = sorted({item["source_label"] for item in results}, key=SOURCE_ORDER.index)
    chosen = st.pills("종류", labels, selection_mode="multi", default=labels, key=f"src_filter_{run['id']}")
    hide_ads = st.toggle("광고·협찬 의심 글 숨기기", key=f"hide_ads_{run['id']}")
    visible = [
        (number, item) for number, item in enumerate(results, start=1)
        if item["source_label"] in (chosen or []) and not (hide_ads and item["ad_flag"] == "sponsored")
    ]
    limit = st.session_state.get("page_limit", PAGE_SIZE)
    for number, item in visible[:limit]:
        with st.container(border=True):
            st.markdown(report.source_line(number, item))
            note = "" if number <= run["analyzed_count"] else " (AI 분석에 쓰지 않음)"
            st.caption(report.escape_md(item["description"]) + note)
    if len(visible) > limit:
        if st.button(f"더 보기 ({len(visible) - limit}개 남음)", width="stretch"):
            st.session_state["page_limit"] = limit + PAGE_SIZE
            st.rerun()


def render_chat(run: dict[str, Any], model: str, gemini_key: str) -> None:
    results = run["results"]
    st.markdown('<div class="section-title">추가 질문</div>', unsafe_allow_html=True)
    st.caption("새로 검색하지 않고, 위에서 모은 자료 안에서 답합니다. 자료에 없는 내용은 '일반 정보'로 구분해 답합니다.")
    for message in run["chat"]:
        with st.chat_message(message["role"]):
            st.markdown(report.for_display(report.link_citations(message["content"], results)[0]))

    said = st.chat_input("예: 주차 편한 곳만 골라줘 / 가장 많이 나온 단점은?", accept_audio=mic_allowed())
    if not said:
        return
    question = said if isinstance(said, str) else said.text.strip()
    if not isinstance(said, str) and said.audio:
        heard = listen(said.audio, "question", gemini_key)
        if not heard:
            return
        question = f"{question} {heard['question']}".strip()
    if not question:
        return
    with st.chat_message("user"):
        st.markdown(report.for_display(question))
    try:
        with st.chat_message("assistant"):
            research.followup(run, question, model, gemini_key, StreamlitReporter(live=st.empty()), services())
    except research.ResearchError as exc:
        st.error(str(exc))
        return
    try:
        history.save(run)
    except OSError:
        pass
    st.rerun()  # redraw so citations in the new answer become links


# ---------------------------------------------------------------- page
require_login()
naver_id, naver_secret, gemini_key = sidebar()

st.markdown(
    """<div class="hero">
      <div class="eyebrow">NAVER RESEARCH</div>
      <h1>무엇이든 찾아서<br>근거와 함께 정리해 드려요</h1>
      <p>네이버 블로그 본문과 지도 정보를 읽고, 출처를 달아 요약합니다.</p>
    </div>""",
    unsafe_allow_html=True,
)

mode = st.pills(
    "목적", options=list(prompts.MODES),
    format_func=lambda key: f"{MODE_ICONS[key]} {prompts.MODES[key]['label']}",
    selection_mode="single", default=prompts.AUTO, key="mode", label_visibility="collapsed",
) or prompts.AUTO

spoken = topic_by_voice(gemini_key)

with st.form("search_form", border=True):
    topic = st.text_input(
        "조사 주제",
        key="topic_input",
        placeholder="예: 삼척 해변 맛집",
        label_visibility="collapsed",
    )
    request = st.text_area(
        "추가 요청 (선택)", key="request_input", height=68,
        placeholder="추가 요청 (선택) — 예: 주차 편하고 조용한 곳으로 2~3곳만",
        label_visibility="collapsed",
    )
    start = st.form_submit_button("조사 시작", icon=":material/search:", type="primary", width="stretch")

with st.expander("상세 설정", icon=":material/tune:"):
    sources = st.pills(
        "검색할 곳", options=list(naver.SOURCES), format_func=lambda key: naver.SOURCES[key]["label"],
        selection_mode="multi", default=["blog"], key="sources",
    )
    st.caption("카페·지식iN·뉴스는 NAVER API HUB의 Application에서 해당 API를 켜야 결과가 나옵니다. 웹문서·카페·지식iN은 날짜가 없습니다.")
    use_body = st.toggle("블로그 본문까지 읽기 (더 정확, 1~2분 소요)", value=True, key="use_body")
    use_local = st.toggle(
        "네이버 지도 정보 함께 보기", value=prompts.MODES[mode]["use_local"], key=f"use_local_{mode}",
    )
    use_ai_plan = st.toggle("AI가 검색어와 확인 항목 만들기", value=True, key="use_ai_plan")

    rule_queries = prompts.suggest_search_queries(topic, mode)
    custom_queries: list[str] = []
    if st.checkbox("검색어를 직접 입력할게요", key="custom_queries_enabled"):
        topic_key = hashlib.sha1(f"{mode}:{topic}".encode("utf-8")).hexdigest()[:12]
        text = st.text_area(
            "검색어 (한 줄에 하나)", value="\n".join(rule_queries), height=120, key=f"custom_queries_{topic_key}"
        )
        custom_queries = [q.strip() for q in text.splitlines() if q.strip()]
    elif use_ai_plan:
        st.caption("검색할 때 AI가 주제에 맞는 검색어를 만듭니다.")
    elif topic.strip():
        st.caption("아래 검색어로 검색합니다.")
        st.code("\n".join(rule_queries), language=None)

    col1, col2 = st.columns(2)
    display = col1.selectbox("검색어당 수집 개수", research.DISPLAY_OPTIONS, index=2)
    sort_label = col2.selectbox("정렬", list(SORT_OPTIONS))
    col3, col4 = st.columns(2)
    analyze_count = col3.selectbox(
        "분석할 글 수", research.ANALYZE_OPTIONS, index=2, disabled=not use_body,
        help="본문 읽기를 켰을 때 시기별로 고르게(최근 3개월 40% · 1년 이내 40% · 그 이전 20%) 뽑습니다.",
    )
    recency_label = col4.selectbox("기간", list(RECENCY_OPTIONS), help="웹문서·카페·지식iN은 날짜가 없어 항상 포함됩니다.")
    st.caption(f"조사 1번에 Gemini 호출 약 {research.estimated_calls(use_body, use_ai_plan, int(analyze_count))}회")

    default_question = prompts.default_research_question(topic)
    research_question = default_question
    if st.checkbox("AI 분석 질문을 직접 쓸게요", key="custom_question_enabled"):
        question_key = hashlib.sha1(topic.encode("utf-8")).hexdigest()[:12]
        research_question = st.text_area("AI 분석 질문", value=default_question, height=110, key=f"custom_question_{question_key}").strip() or default_question

    st.markdown("**AI 모델**")
    catalog: list[dict[str, Any]] = []
    if gemini_key:
        if st.button("모델 목록 새로고침", width="stretch"):
            cached_models.clear()
        try:
            catalog = cached_models(gemini_key)
        except (gemini.GeminiError, requests.RequestException) as exc:
            st.caption(f"모델 목록 조회 실패: {research.short_error(exc)}")
    options = [gemini.AUTO_FREE_MODEL] + [m["id"] for m in catalog]
    labels = {gemini.AUTO_FREE_MODEL: "자동 선택 · 무료 등급 우선 (권장)"}
    labels.update({m["id"]: f"{m['display_name']} · {m['id']}" for m in catalog})
    configured_model = get_setting("GEMINI_MODEL", gemini.AUTO_FREE_MODEL)
    model = st.selectbox(
        "분석 모델", options, index=options.index(configured_model) if configured_model in options else 0,
        format_func=lambda value: labels.get(value, value),
    )
    if model != gemini.AUTO_FREE_MODEL:
        st.caption("직접 고른 모델은 무료 한도가 작거나 유료일 수 있습니다. Google AI Studio의 Rate limits를 확인하세요.")

# Show which Gemini models will actually be tried first: answer, and planning/extraction.
try:
    candidates = gemini.build_candidates(model, catalog, gemini.free_model_priority(get_setting("GEMINI_FREE_MODELS")))
except gemini.GeminiError:
    candidates = []
if candidates:
    usable = [m for m in candidates if not gemini.quota.is_exhausted(m)] or candidates
    answer_model = gemini.answer_order(usable, keep_first=model != gemini.AUTO_FREE_MODEL)[0]
    light_model = gemini.light_order(usable)[0]
    st.sidebar.caption(
        f":material/smart_toy: AI 모델: Google Gemini · 답변 `{answer_model}`"
        + (f" · 자료 정리 `{light_model}`" if light_model != answer_model else "")
        + (" (자동 선택)" if model == gemini.AUTO_FREE_MODEL else "")
    )
    used_up = [m for m in candidates if gemini.quota.is_exhausted(m)]
    if used_up:
        st.sidebar.caption(
            f":material/hourglass_top: 오늘 하루 한도를 다 쓴 모델: {', '.join(used_up)} "
            f"(한국 시간 {gemini.reset_label(gemini.quota.reset_time())} 초기화)"
        )

if start or spoken:
    st.session_state.pop("direct_reply", None)
    research_options = research.Options(
        topic=topic, mode=mode, request=request, sources=list(sources or []),
        use_ai_plan=use_ai_plan, use_body=use_body, use_local=use_local, custom_queries=custom_queries,
        display=int(display), sort_label=sort_label, analyze_count=int(analyze_count),
        recency_label=recency_label, question=research_question, model=model,
    )
    keys = research.Keys(naver_id, naver_secret, gemini_key)
    problem = research.validate(research_options, keys)
    if problem:
        where = " 사이드바에서 입력하거나 .env / Secrets에 저장하세요." if "키" in problem else ""
        st.error(problem + where)
    else:
        run_research(research_options, keys)

if st.session_state.get("direct_reply"):
    direct = st.session_state["direct_reply"]
    with st.chat_message("user"):
        st.markdown(report.for_display(direct["question"]))
    with st.chat_message("assistant"):
        st.markdown(report.for_display(direct["reply"]))
elif st.session_state.get("run"):
    render_run(st.session_state["run"], model, gemini_key)
