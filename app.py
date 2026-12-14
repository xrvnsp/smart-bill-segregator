"""Smart Bill Segregator - Streamlit Web Application
Renders the exact, authentic, mobile-and-PC responsive web dashboard.
Strict Zero-Disk Security Architecture:
  - Uploaded PDFs are processed 100% in RAM (io.BytesIO) and NEVER written to disk.
  - Decrypted PDFs are NEVER saved to 'Statements_*' or 'temp_uploaded_statements' folders on the server.
  - Dashboard HTML is generated strictly in RAM per browser session.
  - Passwords are stored strictly in the user's client browser localStorage (never on the server).
"""

import io
import re
import os
import sys
import time
import json
import base64
import shutil
import subprocess
import importlib
from datetime import datetime, timezone, timedelta
import html as html_lib
import streamlit as st
import streamlit.components.v1 as components
import unlock_statements

# Force reload of unlock_statements on every run so Streamlit Cloud never caches an older version in sys.modules
importlib.reload(unlock_statements)

def get_git_last_updated_info():
    """Returns the latest Git commit timestamp (in IST), short hash, and commit message."""
    ist_tz = timezone(timedelta(hours=5, minutes=30))
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    try:
        out = subprocess.check_output(
            ["git", "log", "-1", "--format=%ct|%h|%s"],
            cwd=repo_dir,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2
        ).strip()
        if out and "|" in out:
            parts = out.split("|", 2)
            ts = int(parts[0].strip())
            short_hash = parts[1].strip()
            subject = parts[2].strip() if len(parts) > 2 else "Updated"
            dt_ist = datetime.fromtimestamp(ts, tz=ist_tz)
            return {
                "time_str": dt_ist.strftime("%d %b %Y, %I:%M %p IST"),
                "hash": short_hash,
                "msg": subject
            }
    except Exception:
        pass

    # Fallback to latest file modification time in IST if git CLI is unavailable
    try:
        latest_mtime = max(
            os.path.getmtime(os.path.join(repo_dir, f))
            for f in ["app.py", "unlock_statements.py"]
            if os.path.exists(os.path.join(repo_dir, f))
        )
        dt_ist = datetime.fromtimestamp(latest_mtime, tz=ist_tz)
        return {
            "time_str": dt_ist.strftime("%d %b %Y, %I:%M %p IST"),
            "hash": "local",
            "msg": "File system sync"
        }
    except Exception:
        now_ist = datetime.now(tz=ist_tz)
        return {
            "time_str": now_ist.strftime("%d %b %Y, %I:%M %p IST"),
            "hash": "live",
            "msg": "Active session"
        }

# --- Automatic Cleanup of Any Legacy Server Disk Artifacts ---
for _legacy_dir in ["Statements_October_2026", "temp_uploaded_statements"]:
    if os.path.exists(_legacy_dir):
        try:
            shutil.rmtree(_legacy_dir, ignore_errors=True)
        except Exception:
            pass

# --- Page Configuration (Collapsed Sidebar for Clean Native App Experience) ---
st.set_page_config(
    page_title="Smart Bill Segregator",
    page_icon="💳",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# --- Initialize Session State ---
if "session_passwords" not in st.session_state:
    st.session_state.session_passwords = {"icici": "", "hdfc": "", "sbi": "", "scapia": "", "payslip": "", "sheets_webhook_url": "", "gemini_api_key": ""}
if "emi_nicknames" not in st.session_state:
    st.session_state.emi_nicknames = {}
if "emi_phones" not in st.session_state:
    st.session_state.emi_phones = {}
if "ai_chat_history" not in st.session_state:
    st.session_state.ai_chat_history = []
if "bills_ai_history" not in st.session_state:
    st.session_state.bills_ai_history = []
if "show_ai_chat" not in st.session_state:
    st.session_state.show_ai_chat = False
if "show_shafana_tracker" not in st.session_state:
    st.session_state.show_shafana_tracker = False
if "show_kayal_roster" not in st.session_state:
    st.session_state.show_kayal_roster = False
if "active_special_view" not in st.session_state:
    st.session_state.active_special_view = None
if "active_nav" not in st.session_state:
    st.session_state.active_nav = "statements"
if "ui_theme" not in st.session_state:
    st.session_state.ui_theme = "dark"
if "statements_data" not in st.session_state:
    st.session_state.statements_data = {}

is_dark = (st.session_state.ui_theme == "dark")

# --- Apple / Fintech Adaptive Stylesheet (Dark & Light Mode) ---
bg_main = "#090d16" if is_dark else "#f8fafc"
bg_surface = "#111827" if is_dark else "#ffffff"
bg_elevated = "#1e293b" if is_dark else "#ffffff"
border_subtle = "rgba(148, 163, 184, 0.22)" if is_dark else "#cbd5e1"
text_primary = "#f8fafc" if is_dark else "#0f172a"
text_secondary = "#94a3b8" if is_dark else "#475569"
accent_primary = "linear-gradient(135deg, #4f46e5 0%, #6366f1 100%)"
accent_border = "#4f46e5"
accent_text = "#ffffff"
btn_sec_bg = "#1e293b" if is_dark else "#ffffff"
btn_sec_border = "#334155" if is_dark else "#cbd5e1"
btn_sec_text = "#f8fafc" if is_dark else "#0f172a"

st.markdown(f"""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap');

    .stApp, [data-testid="stAppViewContainer"], .main {{
        background-color: {bg_main} !important;
        color: {text_primary} !important;
    }}

    .stMarkdown, .stText, h1, h2, h3, h4, h5, h6, label, [data-testid="stCaptionContainer"], [data-testid="stWidgetLabel"] p {{
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        color: {text_primary} !important;
    }}

    /* Hide bulky left sidebar & Streamlit chrome completely */
    [data-testid="stSidebar"],
    [data-testid="collapsedControl"],
    [data-testid="stSidebarCollapsedControl"],
    #MainMenu,
    [data-testid="stDecoration"],
    .stAppDeployButton,
    [data-testid="stAppDeployButton"],
    [data-testid="stStatusWidget"],
    header[data-testid="stHeader"],
    header,
    footer {{
        display: none !important;
        visibility: hidden !important;
        height: 0 !important;
    }}

    .block-container {{
        padding-top: 1rem !important;
        padding-bottom: 2.5rem !important;
        padding-left: 1.25rem !important;
        padding-right: 1.25rem !important;
        max-width: 1240px !important;
        margin: 0 auto !important;
    }}

    /* Apple-style buttons with explicit child text colors so Light Mode never has black-on-black */
    .stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {{
        border-radius: 12px !important;
        font-weight: 700 !important;
        font-size: 13px !important;
        letter-spacing: -0.01em !important;
        padding: 0.52rem 0.9rem !important;
        transition: transform 100ms ease-out, background-color 150ms ease, border-color 150ms ease, box-shadow 150ms ease !important;
    }}
    .stButton > button:active, .stDownloadButton > button:active {{
        transform: scale(0.97) !important;
    }}
    .stButton > button[kind="secondary"], .stDownloadButton > button {{
        background: {btn_sec_bg} !important;
        color: {btn_sec_text} !important;
        border: 1.5px solid {btn_sec_border} !important;
        box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05) !important;
    }}
    .stButton > button[kind="secondary"] *, .stDownloadButton > button * {{
        color: {btn_sec_text} !important;
    }}
    .stButton > button[kind="secondary"]:hover, .stDownloadButton > button:hover {{
        border-color: #6366f1 !important;
    }}
    .stButton > button[kind="primary"], .stFormSubmitButton > button {{
        background: {accent_primary} !important;
        color: #ffffff !important;
        border: 1.5px solid {accent_border} !important;
        box-shadow: 0 4px 14px rgba(79, 70, 229, 0.28) !important;
    }}
    .stButton > button[kind="primary"] *, .stFormSubmitButton > button * {{
        color: #ffffff !important;
    }}

    /* Sleek File Uploader Dropzone with High-Contrast Button & Helper Text in Both Modes */
    [data-testid="stFileUploader"] {{
        background: {bg_surface} !important;
        border: 1.5px solid {border_subtle} !important;
        border-radius: 16px !important;
        padding: 12px 16px !important;
        box-shadow: 0 2px 10px rgba(0, 0, 0, 0.04) !important;
    }}
    [data-testid="stFileUploader"] label, [data-testid="stFileUploader"] label p {{
        color: {text_primary} !important;
        font-weight: 600 !important;
    }}
    [data-testid="stFileUploaderDropzone"] {{
        background: {bg_main} !important;
        border: 1.5px dashed {border_subtle} !important;
        border-radius: 12px !important;
        padding: 12px 16px !important;
    }}
    [data-testid="stFileUploaderDropzone"] span,
    [data-testid="stFileUploaderDropzone"] small,
    [data-testid="stFileUploaderDropzone"] div,
    [data-testid="stFileUploaderDropzoneInstructions"] * {{
        color: {text_secondary} !important;
        opacity: 1 !important;
    }}
    [data-testid="stFileUploaderDropzone"] button {{
        background: linear-gradient(135deg, #4f46e5 0%, #6366f1 100%) !important;
        color: #ffffff !important;
        border: none !important;
        border-radius: 10px !important;
        padding: 6px 16px !important;
        font-weight: 700 !important;
        box-shadow: 0 2px 8px rgba(79, 70, 229, 0.25) !important;
    }}
    [data-testid="stFileUploaderDropzone"] button * {{
        color: #ffffff !important;
    }}

    /* Uploaded file pills inside file uploader */
    [data-testid="stFileUploaderFile"] {{
        background: {bg_elevated} !important;
        border: 1px solid {border_subtle} !important;
        border-radius: 10px !important;
    }}
    [data-testid="stFileUploaderFile"] * {{
        color: {text_primary} !important;
    }}

    /* Inputs, Chat Messages & Expanders */
    .stTextInput input, .stNumberInput input, .stTextArea textarea {{
        background: {bg_elevated} !important;
        color: {text_primary} !important;
        border: 1.5px solid {border_subtle} !important;
        border-radius: 10px !important;
        font-size: 13px !important;
    }}
    [data-testid="stChatMessage"] {{
        background: {bg_surface} !important;
        border: 1px solid {border_subtle} !important;
        border-radius: 14px !important;
        padding: 10px 14px !important;
    }}
    [data-testid="stChatMessage"] * {{
        color: {text_primary} !important;
    }}
    [data-testid="stExpander"] {{
        background: {bg_surface} !important;
        border: 1px solid {border_subtle} !important;
        border-radius: 16px !important;
        overflow: hidden !important;
    }}

    iframe {{
        border-radius: 20px;
        box-shadow: 0 10px 30px -5px rgba(0, 0, 0, 0.18);
        border: 1px solid {border_subtle};
        width: 100% !important;
    }}

    @media (max-width: 640px) {{
        .block-container {{
            padding-top: 0.6rem !important;
            padding-left: 0.65rem !important;
            padding-right: 0.65rem !important;
        }}
    }}
    @media (max-width: 768px) {{
        [data-testid="stHorizontalBlock"]:has([class*="st-key-top_seg_nav_"]) {{
            display: grid !important;
            grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
            gap: 8px !important;
        }}
        [data-testid="stHorizontalBlock"]:has([class*="st-key-top_seg_nav_"]) > [data-testid="stColumn"] {{
            width: 100% !important;
            min-width: 0 !important;
            flex: unset !important;
        }}
        [data-testid="stHorizontalBlock"]:has([class*="st-key-top_seg_nav_"]) .stButton > button {{
            padding: 0.48rem 0.4rem !important;
            font-size: 12px !important;
            white-space: nowrap !important;
            overflow: hidden !important;
            text-overflow: ellipsis !important;
        }}
    }}
</style>
""", unsafe_allow_html=True)

def get_ist_kayal_greeting():
    """Returns time-of-day romantic greeting for Dr Cuteuh Pattuh in Indian Standard Time (IST)."""
    ist_tz = timezone(timedelta(hours=5, minutes=30))
    now_ist = datetime.now(tz=ist_tz)
    hr = now_ist.hour
    if 5 <= hr < 12:
        g = "🌅 Good Morning, Dr Cuteuh Pattuh! 💖"
    elif 12 <= hr < 17:
        g = "☀️ Good Afternoon, Dr Cuteuh Pattuh! 💖"
    elif 17 <= hr < 21:
        g = "🌆 Good Evening, Dr Cuteuh Pattuh! 💖"
    else:
        g = "🌙 Good Night, Dr Cuteuh Pattuh! 💖"
    return g, now_ist.strftime("%d %b %Y, %I:%M %p IST")

@st.cache_resource
def _cached_kayal_store(_mtime):
    """Cross-session shared store for Dr. Kayalvizhi's duty roster, auto-invalidated when kayal_duty.json updates."""
    return unlock_statements.load_kayal_web_roster()

def get_shared_kayal_store():
    mtime = os.path.getmtime(unlock_statements.KAYAL_WEB_FILE) if os.path.exists(unlock_statements.KAYAL_WEB_FILE) else 0
    return _cached_kayal_store(mtime)

def update_shared_kayal_store(new_roster, gh_token=""):
    """Updates the shared server store, writes kayal_duty.json, and optionally pushes to GitHub."""
    import copy
    snapshot = copy.deepcopy(dict(new_roster))
    store = get_shared_kayal_store()
    store.clear()
    store.update(snapshot)
    unlock_statements.save_kayal_web_roster(snapshot)
    token = _get_github_token(gh_token)
    if token:
        try:
            import urllib.request
            api_url = "https://api.github.com/repos/xrvnsp/smart-bill-segregator/contents/kayal_duty.json"
            req_get = urllib.request.Request(api_url, headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "SmartBillSegregator"})
            sha = None
            try:
                with urllib.request.urlopen(req_get, timeout=4) as resp:
                    sha = json.loads(resp.read().decode("utf-8")).get("sha")
            except Exception:
                pass
            content_b64 = base64.b64encode(json.dumps(store, indent=2, ensure_ascii=False).encode("utf-8")).decode("utf-8")
            body = {"message": "Sync Dr. Kayalvizhi duty roster", "content": content_b64, "branch": "main"}
            if sha:
                body["sha"] = sha
            req_put = urllib.request.Request(
                api_url,
                data=json.dumps(body).encode("utf-8"),
                method="PUT",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "Content-Type": "application/json", "User-Agent": "SmartBillSegregator"}
            )
            urllib.request.urlopen(req_put, timeout=5)
        except Exception:
            pass
    return store

@st.cache_resource
def get_shared_expenses_store():
    return unlock_statements.load_expenses_web_ledger()

def update_shared_expenses_store(new_ledger, commit_msg="Sync Expense Calculator ledger"):
    import copy
    snapshot = copy.deepcopy(dict(new_ledger))
    for _ent in snapshot.get("entries", []):
        _ent.pop("full_b64", None)
        _ent.pop("bill_full_b64", None)
    store = get_shared_expenses_store()
    store.clear()
    store.update(snapshot)
    unlock_statements.save_expenses_web_ledger(store)
    token = _get_github_token()
    if token:
        try:
            import urllib.request
            api_url = "https://api.github.com/repos/xrvnsp/smart-bill-segregator/contents/expenses_ledger.json"
            req_get = urllib.request.Request(api_url, headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "SmartBillSegregator"})
            sha = None
            try:
                with urllib.request.urlopen(req_get, timeout=4) as resp:
                    sha = json.loads(resp.read().decode("utf-8")).get("sha")
            except Exception:
                pass
            content_b64 = base64.b64encode(json.dumps(store, indent=2, ensure_ascii=False).encode("utf-8")).decode("utf-8")
            body = {"message": commit_msg, "content": content_b64, "branch": "main"}
            if sha:
                body["sha"] = sha
            req_put = urllib.request.Request(
                api_url,
                data=json.dumps(body).encode("utf-8"),
                method="PUT",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "Content-Type": "application/json", "User-Agent": "SmartBillSegregator"}
            )
            urllib.request.urlopen(req_put, timeout=5)
        except Exception:
            pass
    return store

@st.cache_resource
def get_shared_shafana_store():
    """Cross-session shared in-memory & disk store ONLY for Shafana's non-sensitive cashback ledger."""
    return unlock_statements.load_shafana_web_ledger()

def _get_github_token(explicit=""):
    if explicit and str(explicit).strip():
        return str(explicit).strip()
    try:
        if "GITHUB_TOKEN" in st.secrets and str(st.secrets["GITHUB_TOKEN"]).strip():
            return str(st.secrets["GITHUB_TOKEN"]).strip()
    except Exception:
        pass
    return os.environ.get("GITHUB_TOKEN", "").strip()

def sync_bill_names_to_github(meta_obj=None, commit_msg="Sync bill_names.json from Streamlit"):
    token = _get_github_token()
    if not token:
        return
    if meta_obj is None:
        meta_obj = unlock_statements.load_bill_names_web()
    try:
        import urllib.request
        api_url = "https://api.github.com/repos/xrvnsp/smart-bill-segregator/contents/bill_names.json"
        req_get = urllib.request.Request(api_url, headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "SmartBillSegregator"})
        sha = None
        try:
            with urllib.request.urlopen(req_get, timeout=4) as resp:
                sha = json.loads(resp.read().decode("utf-8")).get("sha")
        except Exception:
            pass
        content_b64 = base64.b64encode(json.dumps(meta_obj, indent=2, ensure_ascii=False).encode("utf-8")).decode("utf-8")
        body = {"message": commit_msg, "content": content_b64, "branch": "main"}
        if sha:
            body["sha"] = sha
        req_put = urllib.request.Request(
            api_url,
            data=json.dumps(body).encode("utf-8"),
            method="PUT",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "Content-Type": "application/json", "User-Agent": "SmartBillSegregator"}
        )
        urllib.request.urlopen(req_put, timeout=5)
    except Exception:
        pass

def update_shared_shafana_store(new_ledger, gh_token=""):
    """Updates the shared server store, writes shafana_cashback.json, and optionally pushes to GitHub."""
    import copy
    snapshot = copy.deepcopy(dict(new_ledger))
    store = get_shared_shafana_store()
    store.clear()
    store.update(snapshot)
    unlock_statements.save_shafana_web_ledger(store)
    token = _get_github_token(gh_token)
    if token:
        try:
            import urllib.request
            api_url = "https://api.github.com/repos/xrvnsp/smart-bill-segregator/contents/shafana_cashback.json"
            req_get = urllib.request.Request(api_url, headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "SmartBillSegregator"})
            sha = None
            try:
                with urllib.request.urlopen(req_get, timeout=4) as resp:
                    meta = json.loads(resp.read().decode("utf-8"))
                    sha = meta.get("sha")
            except Exception:
                pass
            content_b64 = base64.b64encode(json.dumps(store, indent=2, ensure_ascii=False).encode("utf-8")).decode("utf-8")
            body = {"message": "Sync Shafana cashback ledger across web", "content": content_b64, "branch": "main"}
            if sha:
                body["sha"] = sha
            req_put = urllib.request.Request(
                api_url,
                data=json.dumps(body).encode("utf-8"),
                method="PUT",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "Content-Type": "application/json", "User-Agent": "SmartBillSegregator"}
            )
            urllib.request.urlopen(req_put, timeout=5)
        except Exception:
            pass
    return store

def forget_browser_passwords():
    st.session_state.session_passwords = {"scapia": "", "icici": "", "hdfc": "", "sbi": "", "payslip": "", "sheets_webhook_url": ""}
    for k in ["input_scapia_pwd", "input_hdfc_pwd", "input_icici_pwd", "input_sbi_pwd", "input_payslip_pwd", "input_webhook_url",
              "q_inp_scapia", "q_inp_hdfc", "q_inp_icici", "q_inp_sbi", "q_inp_payslip"]:
        st.session_state[k] = ""
    st.session_state["pending_clear_vault"] = True
    st.session_state["vault_cleared_until"] = time.time() + 4.0
    st.session_state["sidebar_toast_until"] = time.time() + 5.0
    st.session_state["sidebar_toast_notice"] = {
        "type": "info",
        "title": "Passwords Cleared",
        "desc": "Wiped from this device browser vault."
    }

# --- Device-Local Browser Storage Bridge (Client-Side localStorage) ---
bridge_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "local_storage_bridge")
storage_bridge = components.declare_component("local_storage_bridge", path=bridge_dir)

# Handle pending save or clear commands for browser localStorage
pending_save = st.session_state.pop("pending_save_vault", None)
pending_clear = st.session_state.pop("pending_clear_vault", None)
pending_save_emi = st.session_state.pop("pending_save_emi_vault", None)
pending_clear_emi = st.session_state.pop("pending_clear_emi_vault", None)

# Run the invisible client-side bridge in the user's browser (height=0)
client_vault = storage_bridge(
    save_passwords=pending_save,
    clear_passwords=pending_clear,
    save_emi_vault=pending_save_emi,
    clear_emi_vault=pending_clear_emi,
    key="browser_vault_bridge"
)

now_ts = time.time()
is_clearing = pending_clear or (now_ts < st.session_state.get("vault_cleared_until", 0))
is_clearing_emi = pending_clear_emi or (now_ts < st.session_state.get("emi_vault_cleared_until", 0))

# If client_vault passwords are verified empty by browser component, release the clearing lock
if not client_vault or (isinstance(client_vault, dict) and not any(str(client_vault.get(k, "")).strip() for k in ["scapia", "hdfc", "icici", "sbi", "payslip", "sheets_webhook_url"])):
    st.session_state.pop("vault_cleared_until", None)

# Restore saved passwords & EMI nicknames from browser localStorage
if client_vault and isinstance(client_vault, dict):
    if not is_clearing:
        restored_keys = []
        for b_key, b_name in [("hdfc", "HDFC Bank"), ("icici", "ICICI Bank"), ("sbi", "SBI SimplyCLICK"), ("scapia", "Scapia Axis"), ("payslip", "Salary Payslip")]:
            if not st.session_state.session_passwords.get(b_key) and client_vault.get(b_key) and str(client_vault[b_key]).strip():
                st.session_state.session_passwords[b_key] = str(client_vault[b_key]).strip()
                restored_keys.append(b_name)
        if not st.session_state.session_passwords.get("sheets_webhook_url") and client_vault.get("sheets_webhook_url"):
            st.session_state.session_passwords["sheets_webhook_url"] = str(client_vault["sheets_webhook_url"]).strip()
        if not st.session_state.session_passwords.get("gemini_api_key") and client_vault.get("gemini_api_key"):
            st.session_state.session_passwords["gemini_api_key"] = str(client_vault["gemini_api_key"]).strip()

    if not is_clearing_emi:
        vault_emi_names = client_vault.get("emi_names")
        if isinstance(vault_emi_names, dict):
            for k, v in vault_emi_names.items():
                if k and v and str(v).strip():
                    st.session_state.emi_nicknames[str(k).strip()] = str(v).strip()
        vault_emi_phones = client_vault.get("emi_phones")
        if isinstance(vault_emi_phones, dict):
            for k, v in vault_emi_phones.items():
                if k and v and str(v).strip():
                    st.session_state.emi_phones[str(k).strip()] = str(v).strip()
        vault_bn = client_vault.get("bill_names")
        vault_pc = client_vault.get("paid_cards")
        if isinstance(vault_bn, dict) or isinstance(vault_pc, dict):
            meta_bn_sync = unlock_statements.load_bill_names_web()
            changed_bn = False
            if isinstance(vault_bn, dict):
                for k, v in vault_bn.items():
                    if k and v and meta_bn_sync.setdefault("bill_names", {}).get(k) != v:
                        meta_bn_sync["bill_names"][k] = v
                        changed_bn = True
            if isinstance(vault_pc, dict):
                for k, v in vault_pc.items():
                    if k and meta_bn_sync.setdefault("paid_cards", {}).get(k) != v:
                        meta_bn_sync["paid_cards"][k] = v
                        changed_bn = True
            if changed_bn:
                unlock_statements.save_bill_names_web(meta_bn_sync)


def _get_sheets_webhook_url():
    bn = unlock_statements.load_bill_names_web()
    if bn.get("sync_sheets_url_mobile") and bn.get("sheets_webhook_url"):
        return str(bn.get("sheets_webhook_url")).strip()
    url = st.session_state.session_passwords.get("sheets_webhook_url", "").strip()
    if url:
        return url
    try:
        if "SHEETS_WEBHOOK_URL" in st.secrets and str(st.secrets["SHEETS_WEBHOOK_URL"]).strip():
            return str(st.secrets["SHEETS_WEBHOOK_URL"]).strip()
    except Exception:
        pass
    return os.environ.get("SHEETS_WEBHOOK_URL", "").strip()

def _post_to_apps_script(webhook_url, payload_dict):
    url = (webhook_url or "").strip()
    if not url:
        return False, {}, "Google Sheets Web App URL is empty. Add it in the Vault tab."
    if "/dev" in url and not url.endswith("/exec"):
        return False, {}, "You pasted the '/dev' test URL. Please use the '/exec' URL from Deploy -> Manage deployments."
    raw_txt = ""
    payload_bytes = json.dumps(payload_dict).encode("utf-8")
    try:
        import requests
        r = requests.post(
            url,
            data=payload_bytes,
            headers={"Content-Type": "text/plain; charset=utf-8"},
            allow_redirects=True,
            timeout=25
        )
        raw_txt = (r.text or "").strip()
        if r.status_code >= 400:
            return False, {}, f"HTTP {r.status_code}: {raw_txt[:220]}"
    except ImportError:
        import urllib.request
        req = urllib.request.Request(
            url,
            data=payload_bytes,
            headers={"Content-Type": "text/plain; charset=utf-8", "User-Agent": "SmartBillSegregator/1.0"}
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            raw_txt = resp.read().decode("utf-8", errors="ignore").strip()
    try:
        rj = json.loads(raw_txt)
        if isinstance(rj, dict) and rj.get("status") == "ok":
            return True, rj, raw_txt
        return False, rj if isinstance(rj, dict) else {}, f"Response: {raw_txt[:240]}"
    except Exception:
        return False, {}, (
            "Apps Script returned an HTML page instead of JSON (check 'Who has access: Anyone'). "
            f"Preview: {raw_txt[:180]}"
        )

def _get_gemini_api_key():
    try:
        if "GEMINI_API_KEY" in st.secrets and str(st.secrets["GEMINI_API_KEY"]).strip():
            return str(st.secrets["GEMINI_API_KEY"]).strip()
    except Exception:
        pass
    env_k = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_k:
        return env_k
    return st.session_state.session_passwords.get("gemini_api_key", "").strip()

def _is_card_paid(paid_cards_dict, *keys):
    for k in keys:
        if not k:
            continue
        val = paid_cards_dict.get(k)
        if isinstance(val, dict) and val.get("isPaid"):
            return True, val.get("paidDate", "")
        if val is True or val == "true":
            return True, ""
    return False, ""

def _save_statement_summary_to_bill_names(slot_key, rdata):
    if not rdata or (rdata.get("shafana_meta") or {}).get("is_shafana") or (rdata.get("kayal_meta") or {}).get("is_kayal") or (rdata.get("payslip_meta") or {}).get("is_payslip"):
        return
    bn = unlock_statements.load_bill_names_web()
    b_short = rdata.get("bank_short", "")
    s_month = rdata.get("statement_month", "")
    if not b_short:
        return
    sum_key = re.sub(r"[^a-zA-Z0-9_]", "_", f"{b_short}_{s_month}")
    emis_out = []
    for e in rdata.get("ongoing_emis", []):
        lid = str(e.get("loan_id", ""))
        ename = st.session_state.emi_nicknames.get(lid) or bn.get("bill_names", {}).get(lid) or e.get("custom_name") or lid
        emis_out.append({
            "loan_id": lid,
            "name": ename,
            "total_amount": e.get("total_amount", ""),
            "monthly_emi": e.get("monthly_emi", ""),
            "balance_tenure": e.get("balance_tenure", "")
        })
    date_cards_out = []
    for dt_str, grp in (rdata.get("date_groups") or {}).items():
        tot = float(grp.get("total", 0.0) or 0.0)
        if tot <= 0:
            continue
        d_key = re.sub(r"[^a-zA-Z0-9_]", "_", f"date_{b_short}_{s_month}_{dt_str}")
        items_desc = [f"{it.get('description', '')} (₹{float(it.get('amount', 0)):,.2f})" for it in (grp.get("items") or []) if not it.get("is_credit")]
        date_cards_out.append({
            "date": dt_str,
            "bill_key": d_key,
            "total": tot,
            "items": items_desc[:6]
        })
    summary_obj = {
        "bank_short": b_short,
        "statement_month": s_month,
        "total_due": rdata.get("total_due", ""),
        "due_date": rdata.get("due_date", ""),
        "ongoing_emis": emis_out,
        "date_cards": date_cards_out
    }
    if bn.setdefault("statement_summaries", {}).get(sum_key) != summary_obj:
        bn["statement_summaries"][sum_key] = summary_obj
        unlock_statements.save_bill_names_web(bn)
        sync_bill_names_to_github(bn, commit_msg=f"Auto-sync {b_short} {s_month} summary")


def _parse_inr_amount(val):
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).replace(",", "")
    m = re.search(r"₹\s*(-?\d+(?:\.\d+)?)", s)
    if not m:
        m = re.search(r"(-?\d+(?:\.\d+)?)", s)
    return float(m.group(1)) if m else 0.0

def _is_own_emi_name(name_str):
    low = (name_str or "").lower()
    return any(tok in low for tok in ("saravana", "self", "my ", "own "))

def _is_prev_payment_desc(desc_str):
    u = (desc_str or "").upper()
    return any(k in u for k in ("BPPY PYMT", "BBPS", "AUTOPAY", "PAYMENT RECEIVED", "PAYMENT THANK", "IMPS PYMT", "NEFT PYMT", "UPI PYMT", "CRED CLUB"))

def _is_cashback_desc(desc_str):
    u = (desc_str or "").upper()
    return "CASHBACK" in u or "CASH BACK" in u

def _compute_statement_share_breakdown(rdata, custom_names_map, paid_cards_map, is_summary=False):
    b_short = rdata.get("bank_short", "") or rdata.get("bank_name", "Statement")
    s_month = rdata.get("statement_month", "")
    due_date = rdata.get("due_date", "")
    total_due = _parse_inr_amount(rdata.get("total_due", 0.0))

    raw_emis = rdata.get("ongoing_emis") or []
    loan_map = {}
    for e in raw_emis:
        lid = str(e.get("loan_id", "")).strip()
        if not lid:
            continue
        ename = (
            custom_names_map.get(lid)
            or e.get("custom_name")
            or e.get("name")
            or e.get("display_name")
            or lid
        )
        is_p, p_dt = _is_card_paid(paid_cards_map, lid, ename)
        loan_map[lid] = {
            "loan_id": lid,
            "name": str(ename),
            "billed_amount": 0.0,
            "fallback_monthly": _parse_inr_amount(e.get("monthly_emi", 0.0)),
            "total_loan_amount": e.get("total_amount", ""),
            "balance_tenure": e.get("balance_tenure", ""),
            "is_own": _is_own_emi_name(str(ename)),
            "is_paid": is_p,
            "paid_date": p_dt,
            "items": [],
        }

    non_emi_items = []
    cashback_credit = 0.0
    cashback_reversal = 0.0
    prev_payment_credit = 0.0

    def _match_loan_id(desc_str):
        d = str(desc_str or "")
        for lid in loan_map:
            if lid and lid in d:
                return lid
        # Truncated HDFC loan prefix match (e.g. 00000000001484 -> 148456196)
        m_tr = re.search(r"0{6,}(\d{4,})", d)
        if m_tr:
            frag = m_tr.group(1)
            for lid in loan_map:
                if lid.startswith(frag):
                    return lid
        return None

    if not is_summary:
        # First pass: collect Ref# -> loan_id mappings so CGST/SGST on processing fee attach to their loan
        ref_to_loan = {}
        all_date_groups = rdata.get("date_groups") or {}
        for _dt, grp in all_date_groups.items():
            for it in (grp.get("items") or []):
                desc = str(it.get("description", ""))
                lid = _match_loan_id(desc)
                if lid:
                    m_ref = re.search(r"Ref#\s*([A-Za-z0-9]+)", desc, re.I)
                    if m_ref:
                        ref_to_loan[m_ref.group(1)] = lid

        # Detect pre-EMI conversion offset pairs (same amount debit + credit on conversion)
        conv_credit_amts = {}
        for _dt, grp in all_date_groups.items():
            for it in (grp.get("items") or []):
                desc = str(it.get("description", "")).upper()
                amt = round(float(it.get("amount", 0.0) or 0.0), 2)
                if it.get("is_credit") and ("EMI" in desc or "SMARTEMI" in desc or "LOAN" in desc or "MERCHANT" in desc) and not _is_cashback_desc(desc) and not _is_prev_payment_desc(desc):
                    conv_credit_amts[amt] = conv_credit_amts.get(amt, 0) + 1

        matched_conv_debits = {}
        for dt_str, grp in all_date_groups.items():
            d_key = re.sub(r"[^a-zA-Z0-9_]", "_", f"date_{b_short}_{s_month}_{dt_str}")
            c_name = custom_names_map.get(d_key, "")
            is_p, p_dt = _is_card_paid(paid_cards_map, d_key, c_name)
            reg_items_for_date = []
            reg_total_for_date = 0.0
            for it in (grp.get("items") or []):
                desc = str(it.get("description", ""))
                amt = round(float(it.get("amount", 0.0) or 0.0), 2)
                is_cr = bool(it.get("is_credit"))

                if is_cr and _is_prev_payment_desc(desc):
                    prev_payment_credit += amt
                    continue
                if _is_cashback_desc(desc):
                    if is_cr:
                        cashback_credit += amt
                    else:
                        cashback_reversal += amt
                    continue

                lid = _match_loan_id(desc)
                if not lid:
                    m_ref = re.search(r"Ref#\s*([A-Za-z0-9]+)", desc, re.I)
                    if m_ref and m_ref.group(1) in ref_to_loan:
                        lid = ref_to_loan[m_ref.group(1)]
                if not lid and grp.get("has_emi") and len(loan_map) == 1 and (it.get("is_emi") or "GST" in desc.upper() or "FEE" in desc.upper()):
                    lid = next(iter(loan_map.keys()))

                if lid and lid in loan_map:
                    signed = -amt if is_cr else amt
                    loan_map[lid]["billed_amount"] = round(loan_map[lid]["billed_amount"] + signed, 2)
                    loan_map[lid]["items"].append(f"{desc} ({'-' if is_cr else ''}₹{amt:,.2f})")
                    continue

                # Skip pre-EMI conversion offset debit/credit pair (net ₹0)
                if is_cr and amt in conv_credit_amts:
                    continue
                if (not is_cr) and conv_credit_amts.get(amt, 0) > matched_conv_debits.get(amt, 0):
                    matched_conv_debits[amt] = matched_conv_debits.get(amt, 0) + 1
                    continue

                if not is_cr and amt > 0:
                    reg_items_for_date.append(f"{desc} (₹{amt:,.2f})")
                    reg_total_for_date = round(reg_total_for_date + amt, 2)

            if reg_total_for_date > 0:
                non_emi_items.append({
                    "date": dt_str,
                    "label": c_name or dt_str,
                    "amount": reg_total_for_date,
                    "items": reg_items_for_date,
                    "is_paid": is_p,
                    "paid_date": p_dt,
                })
    else:
        # Saved statement summary from bill_names.json
        for dc in (rdata.get("date_cards") or []):
            tot = round(float(dc.get("total", 0.0) or 0.0), 2)
            if tot <= 0:
                continue
            b_key = str(dc.get("bill_key", ""))
            fb_key = str(dc.get("fallback_key", ""))
            c_name = custom_names_map.get(b_key) or custom_names_map.get(fb_key) or dc.get("custom_name", "")
            matched_lid = b_key if b_key in loan_map else None
            if not matched_lid:
                for lid, lobj in loan_map.items():
                    if lid in b_key or (c_name and lobj["name"].lower() in c_name.lower()):
                        matched_lid = lid
                        break
            if matched_lid:
                loan_map[matched_lid]["billed_amount"] = round(loan_map[matched_lid]["billed_amount"] + tot, 2)
                loan_map[matched_lid]["items"].extend(dc.get("items") or [])
            else:
                is_p, p_dt = _is_card_paid(paid_cards_map, b_key, fb_key, c_name)
                non_emi_items.append({
                    "date": dc.get("date", ""),
                    "label": c_name or dc.get("date", ""),
                    "amount": tot,
                    "items": dc.get("items") or [],
                    "is_paid": is_p,
                    "paid_date": p_dt,
                })

    emis_list = []
    for lid, lobj in loan_map.items():
        if lobj["billed_amount"] <= 0 and lobj["fallback_monthly"] > 0:
            lobj["billed_amount"] = round(lobj["fallback_monthly"], 2)
        emis_list.append(lobj)

    friends_emis_total = round(sum(e["billed_amount"] for e in emis_list if not e["is_own"]), 2)
    own_emis_total = round(sum(e["billed_amount"] for e in emis_list if e["is_own"]), 2)
    all_emis_total = round(friends_emis_total + own_emis_total, 2)
    non_emi_total = round(sum(x["amount"] for x in non_emi_items), 2)
    net_cashback = round(cashback_credit - cashback_reversal, 2)

    payable_excl_friends = round(max(0.0, total_due - friends_emis_total), 2) if total_due > 0 else round(own_emis_total + non_emi_total - max(0.0, net_cashback), 2)
    payable_excl_all_emis = round(max(0.0, total_due - all_emis_total), 2) if total_due > 0 else round(max(0.0, non_emi_total - max(0.0, net_cashback)), 2)

    return {
        "bank_short": b_short,
        "statement_month": s_month,
        "due_date": due_date,
        "is_live": not is_summary,
        "total_due": round(total_due, 2),
        "emis": emis_list,
        "friends_emis_total": friends_emis_total,
        "own_emis_total": own_emis_total,
        "all_emis_total": all_emis_total,
        "non_emi_items": non_emi_items,
        "non_emi_total": non_emi_total,
        "cashback_credit": round(cashback_credit, 2),
        "cashback_reversal": round(cashback_reversal, 2),
        "net_cashback": net_cashback,
        "prev_payment_credit": round(prev_payment_credit, 2),
        "payable_excl_friends": payable_excl_friends,
        "payable_excl_all_emis": payable_excl_all_emis,
    }

def _get_all_bills_breakdowns(prefer_live_only=False):
    bn = unlock_statements.load_bill_names_web()
    custom_names_map = dict(bn.get("bill_names") or {})
    custom_names_map.update(st.session_state.emi_nicknames)
    paid_cards_map = dict(bn.get("paid_cards") or {})

    breakdowns = []
    seen = set()
    for _k, rdata in (st.session_state.statements_data or {}).items():
        if (rdata.get("shafana_meta") or {}).get("is_shafana") or (rdata.get("kayal_meta") or {}).get("is_kayal") or (rdata.get("payslip_meta") or {}).get("is_payslip"):
            continue
        bd = _compute_statement_share_breakdown(rdata, custom_names_map, paid_cards_map, is_summary=False)
        breakdowns.append(bd)
        seen.add(f"{bd['bank_short']}_{bd['statement_month']}")

    if prefer_live_only and breakdowns:
        return breakdowns

    for _sk, s_obj in (bn.get("statement_summaries") or {}).items():
        tag = f"{s_obj.get('bank_short', '')}_{s_obj.get('statement_month', '')}"
        if tag in seen:
            continue
        breakdowns.append(_compute_statement_share_breakdown(s_obj, custom_names_map, paid_cards_map, is_summary=True))
    return breakdowns

def _format_bills_breakdown_for_ai(breakdowns):
    if not breakdowns:
        return "No credit card statements loaded or saved yet."
    lines = []
    for bd in breakdowns:
        src_lbl = "LIVE UPLOADED PDF" if bd["is_live"] else "SAVED SUMMARY"
        lines.append(f"* {bd['bank_short']} ({bd['statement_month']}) [{src_lbl}] — Total Statement Due: ₹{bd['total_due']:,.2f} (Due {bd['due_date']})")
        lines.append(f"  - Whole Bill minus Friends' EMIs (Your Total Share to Pay): ₹{bd['payable_excl_friends']:,.2f}")
        lines.append(f"  - Apart from ALL EMIs (Bill minus All EMIs): ₹{bd['payable_excl_all_emis']:,.2f}")
        lines.append(f"  - Friends'/Other Borrowers' EMIs Total: ₹{bd['friends_emis_total']:,.2f} | Your Own EMIs Total: ₹{bd['own_emis_total']:,.2f} | All EMIs Total: ₹{bd['all_emis_total']:,.2f}")
        if bd["emis"]:
            for e in bd["emis"]:
                owner_tag = "YOUR OWN EMI" if e["is_own"] else "FRIEND/BORROWER EMI"
                p_tag = f"PAID {e['paid_date']}".strip() if e["is_paid"] else "UNPAID"
                lines.append(f"    • {e['name']} (Loan #{e['loan_id']}) [{owner_tag} | {p_tag}]: ₹{e['billed_amount']:,.2f} ({e['balance_tenure']})")
        if bd["non_emi_items"]:
            lines.append(f"  - Non-EMI Regular Spends Total: ₹{bd['non_emi_total']:,.2f}")
            for ni in bd["non_emi_items"]:
                lines.append(f"    • {ni['date']} ({ni['label']}): ₹{ni['amount']:,.2f} — {', '.join(ni['items'][:3])}")
        if bd["cashback_credit"] > 0 or bd["cashback_reversal"] > 0:
            lines.append(f"  - Net Cashback: +₹{bd['net_cashback']:,.2f} (Earned ₹{bd['cashback_credit']:,.2f} − Reversal ₹{bd['cashback_reversal']:,.2f})")
    return "\n".join(lines)

def _answer_bills_ai_locally(question, breakdowns):
    """100% Free deterministic local Bills AI — zero API key, zero cost, exact rupee math."""
    if not breakdowns:
        return "Upload an ICICI, HDFC, SBI, or Scapia statement PDF above and I'll calculate your exact share, friend EMI deductions, and non-EMI spend instantly (100% free, no API needed)."

    q = (question or "").strip().lower()
    # Filter to specific bank if mentioned
    filtered = breakdowns
    for b_tok, match_fn in [
        ("hdfc", lambda b: "hdfc" in b["bank_short"].lower()),
        ("swiggy", lambda b: "hdfc" in b["bank_short"].lower()),
        ("icici", lambda b: "icici" in b["bank_short"].lower()),
        ("amazon", lambda b: "icici" in b["bank_short"].lower()),
        ("sbi", lambda b: "sbi" in b["bank_short"].lower()),
        ("scapia", lambda b: "scapia" in b["bank_short"].lower()),
    ]:
        if b_tok in q:
            sub = [b for b in breakdowns if match_fn(b)]
            if sub:
                filtered = sub
                break

    # Detect any specific borrower names mentioned in the question
    all_emis_flat = []
    for bd in filtered:
        for e in bd["emis"]:
            all_emis_flat.append((bd, e))

    mentioned_emis = []
    for bd, e in all_emis_flat:
        tokens = [t for t in re.findall(r"[a-zA-Z]{3,}", e["name"].lower()) if t not in ("emi", "pro", "edge", "watch", "classic", "smart", "loan", "card", "bank")]
        if any(t in q for t in tokens):
            mentioned_emis.append((bd, e))

    wants_subtract = any(k in q for k in ("apart from", "except", "without", "minus", "subtract", "excluding", "exclude", "other", "my share", "i have to pay", "whole amount", "what i pay", "how much i pay", "own share", "after emi", "non emi", "non-emi"))
    wants_all_friends = any(k in q for k in ("other", "borrower", "friend", "all emi", "apart from emi", "without emi", "my share", "i have to pay", "whole amount"))

    # Case 1: Specific borrower(s) asked WITHOUT subtracting from whole bill (e.g. "How much does Naveen owe?")
    if mentioned_emis and not wants_subtract:
        lines = ["**EMI Borrower Lookup:**"]
        total_m = 0.0
        for bd, e in mentioned_emis:
            status = "✅ Paid" if e["is_paid"] else "⏳ Unpaid"
            lines.append(f"- **{e['name']}** ({bd['bank_short']} · {bd['statement_month']}): **₹{e['billed_amount']:,.2f}** ({status} · {e['balance_tenure'] or 'Active'})")
            total_m += e["billed_amount"]
        if len(mentioned_emis) > 1:
            lines.append(f"\n**Combined Total:** **₹{total_m:,.2f}**")
        # Also show statement total minus this borrower for convenience
        bd0 = mentioned_emis[0][0]
        if bd0["total_due"] > 0:
            rem = max(0.0, bd0["total_due"] - sum(e["billed_amount"] for b, e in mentioned_emis if b is bd0))
            lines.append(f"\n💡 *{bd0['bank_short']} Whole Bill (₹{bd0['total_due']:,.2f}) minus this borrower = **₹{rem:,.2f}***")
        return "\n".join(lines)

    # Case 2: Cashback question
    if "cashback" in q and not wants_subtract:
        lines = ["**Cashback Summary:**"]
        found_cb = False
        for bd in filtered:
            if bd["cashback_credit"] > 0 or bd["cashback_reversal"] > 0:
                found_cb = True
                lines.append(f"- **{bd['bank_short']} ({bd['statement_month']}):** Net **+₹{bd['net_cashback']:,.2f}** (Earned ₹{bd['cashback_credit']:,.2f} − Reversal ₹{bd['cashback_reversal']:,.2f})")
        if not found_cb:
            lines.append("No cashback credit/reversal lines found in the active statement(s).")
        return "\n".join(lines)

    # Case 3: Non-EMI spends / purchases list
    if any(k in q for k in ("non-emi", "non emi", "regular", "purchase", "spends")) and "minus" not in q and "whole" not in q and "borrower" not in q:
        lines = []
        for bd in filtered:
            lines.append(f"**{bd['bank_short']} ({bd['statement_month']}) — Non-EMI Spends:**")
            if bd["non_emi_items"]:
                for ni in bd["non_emi_items"]:
                    lines.append(f"- **{ni['date']}** ({ni['label']}): **₹{ni['amount']:,.2f}** — {', '.join(ni['items'][:2])}")
                lines.append(f"- **Total Non-EMI Spends:** **₹{bd['non_emi_total']:,.2f}**")
            else:
                lines.append("- No non-EMI debit spends found.")
            if bd["cashback_credit"] > 0 or bd["cashback_reversal"] > 0:
                lines.append(f"- **Net Cashback:** +₹{bd['net_cashback']:,.2f}")
            lines.append(f"- **Statement Total Due minus All EMIs:** **₹{bd['payable_excl_all_emis']:,.2f}**")
            lines.append("")
        return "\n".join(lines).strip()

    # Case 4: List each EMI borrower breakdown
    if any(k in q for k in ("list emi", "each emi", "all borrower", "borrower breakdown", "who owes")):
        lines = []
        for bd in filtered:
            lines.append(f"**{bd['bank_short']} ({bd['statement_month']}) — EMI Borrowers (Total Due: ₹{bd['total_due']:,.2f}):**")
            if bd["emis"]:
                for e in bd["emis"]:
                    tag = "Your Own EMI" if e["is_own"] else "Borrower"
                    st_lbl = "✅ Paid" if e["is_paid"] else "⏳ Unpaid"
                    lines.append(f"- **{e['name']}** ({tag}): **₹{e['billed_amount']:,.2f}** · {st_lbl}")
                lines.append(f"- **Friends' EMIs Subtotal:** **₹{bd['friends_emis_total']:,.2f}** | **Your Share (Whole Bill − Friends' EMIs):** **₹{bd['payable_excl_friends']:,.2f}**")
            else:
                lines.append("- No EMIs on this statement.")
            lines.append("")
        return "\n".join(lines).strip()

    # Case 5 (Default & Primary): "Apart from EMI / minus Naveen & other borrowers — how much do I have to pay?"
    lines = []
    grand_due = 0.0
    grand_friends = 0.0
    grand_your_share = 0.0
    grand_excl_all = 0.0
    for bd in filtered:
        src_badge = "Live PDF" if bd["is_live"] else "Saved Summary"
        # If user named specific borrower(s) WITHOUT saying "other/all", subtract only those named borrowers; otherwise subtract all friend borrowers
        if mentioned_emis and not wants_all_friends:
            deduct_emis = [e for b, e in mentioned_emis if b is bd]
        else:
            deduct_emis = [e for e in bd["emis"] if not e["is_own"]]

        deduct_sum = round(sum(e["billed_amount"] for e in deduct_emis), 2)
        your_share = round(max(0.0, bd["total_due"] - deduct_sum), 2) if bd["total_due"] > 0 else bd["payable_excl_friends"]

        grand_due += bd["total_due"]
        grand_friends += deduct_sum
        grand_your_share += your_share
        grand_excl_all += bd["payable_excl_all_emis"]

        lines.append(f"### {bd['bank_short']} ({bd['statement_month']}) · *{src_badge}*")
        lines.append(f"- **Whole Statement Total Due:** **₹{bd['total_due']:,.2f}** *(Due {bd['due_date'] or '—'})*")
        if deduct_emis:
            b_list = ", ".join(f"{e['name']} (₹{e['billed_amount']:,.2f})" for e in deduct_emis)
            lines.append(f"- **Minus Other Borrowers' EMIs:** **−₹{deduct_sum:,.2f}** — {b_list}")
        else:
            lines.append("- **Other Borrowers' EMIs:** ₹0.00")
        lines.append(f"- ✅ **Your Total Share to Pay (Whole Bill − Borrowers' EMIs):** **₹{your_share:,.2f}**")
        if bd["own_emis_total"] > 0:
            own_names = ", ".join(f"{e['name']} (₹{e['billed_amount']:,.2f})" for e in bd["emis"] if e["is_own"])
            lines.append(f"  - *Includes your own EMI:* {own_names}")
            lines.append(f"- 🧾 **Apart from ALL EMIs (including your own):** **₹{bd['payable_excl_all_emis']:,.2f}**")
        else:
            lines.append(f"- 🧾 **Apart from ALL EMIs:** **₹{bd['payable_excl_all_emis']:,.2f}**")
        if bd["non_emi_items"]:
            lines.append(f"- **Regular Non-EMI Spends:** ₹{bd['non_emi_total']:,.2f} across {len(bd['non_emi_items'])} date card(s)")
        if bd["cashback_credit"] > 0 or bd["cashback_reversal"] > 0:
            lines.append(f"- **Net Cashback Adjusted:** +₹{bd['net_cashback']:,.2f}")
        lines.append("")

    if len(filtered) > 1:
        lines.append(f"**Combined Across {len(filtered)} Statements:** Whole Bill ₹{grand_due:,.2f} − Borrowers' EMIs ₹{grand_friends:,.2f} = **₹{grand_your_share:,.2f} Your Share** *(₹{grand_excl_all:,.2f} apart from all EMIs)*")
    return "\n".join(lines).strip()

def _ask_bills_ai(question):
    """Runs 100% Free Local Bills Math Engine first; uses Free-Tier Gemini Flash only if key is configured and question is open-ended."""
    breakdowns = _get_all_bills_breakdowns(prefer_live_only=True)
    local_ans = _answer_bills_ai_locally(question, breakdowns)
    q_low = (question or "").lower()
    # Deterministic math queries are always answered instantly & accurately for ₹0 locally
    math_triggers = (
        "apart from", "minus", "subtract", "without emi", "my share", "i have to pay",
        "whole amount", "borrower", "how much", "cashback", "non-emi", "non emi", "list emi", "who owes"
    )
    if any(t in q_low for t in math_triggers):
        return local_ans, "Free Built-In Bills Math (₹0)"
    # For open-ended questions, try Free-Tier Gemini Flash if user has a free API key; otherwise return local answer
    g_key = _get_gemini_api_key()
    if g_key:
        ok_g, ans_g = _ask_gemini_api(question, g_key)
        if ok_g and ans_g:
            return ans_g, "Free-Tier Gemini Flash"
    return local_ans, "Free Built-In Bills Math (₹0)"

def _build_compact_ai_context():
    ist_tz = timezone(timedelta(hours=5, minutes=30))
    now_ist = datetime.now(tz=ist_tz).strftime("%d %b %Y, %I:%M %p IST (%A)")

    # 1. Dr. Kayalvizhi Duty Roster (Full Daily Lineup + Relief Combinations)
    ky = get_shared_kayal_store()
    ky_lines = []
    for e in ky.get("entries", []):
        opd_d = e.get("opd_doctors", "")
        eve_d = e.get("evening_doctors", "")
        ngt_d = e.get("night_doctors", "")
        rel_from = e.get("kayal_relieves", "-")
        rel_by = e.get("kayal_relieved_by", "-")
        extra_roster = ""
        if opd_d or eve_d or ngt_d:
            extra_roster = f" | Roster [OPD: {opd_d}; Eve: {eve_d}; Night: {ngt_d}] | Kayal Relieves: {rel_from} | Relieved By: {rel_by}"
        ky_lines.append(f"- {e.get('date')} ({e.get('day')}): Kayal={e.get('shift')} ({e.get('note', '')}){extra_roster}")

    wk_lines = []
    for wk in ky.get("weekly_doctor_summary", []):
        drs = ", ".join(f"{d['name']}: {d['total']} (OPD {d['opd']}, Rel {d['rel']}, Eve {d['eve']}, Night {d['night']})" for d in wk.get("doctors", []))
        wk_lines.append(f"  * {wk.get('week')}: {drs}")

    combo_lines = []
    rc = ky.get("relief_combinations") or {}
    if rc:
        if rc.get("who_relieves_kayal_most"):
            combo_lines.append("  * Who Relieves Dr. Kayalvizhi Most (Across Her 15 Shifts):")
            for item in rc["who_relieves_kayal_most"]:
                combo_lines.append(f"    - {item['doctor']}: {item['count']} times ({'; '.join(item.get('dates', []))})")
        if rc.get("whom_kayal_relieves_most"):
            combo_lines.append("  * Whom Dr. Kayalvizhi Relieves Most:")
            for item in rc["whom_kayal_relieves_most"]:
                combo_lines.append(f"    - {item['doctor']}: {item['count']} times ({'; '.join(item.get('dates', []))})")
        if rc.get("joint_opd_with_kayal"):
            combo_lines.append("  * Joint OPD Shifts Together:")
            for item in rc["joint_opd_with_kayal"]:
                combo_lines.append(f"    - {item['doctor']}: {item['count']} times ({'; '.join(item.get('dates', []))})")
        if rc.get("overall_combo_ranking"):
            combo_lines.append("  * Overall Highest Doctor Combo with Dr. Kayalvizhi:")
            for item in rc["overall_combo_ranking"]:
                combo_lines.append(f"    - {item['combo']}: {item['total_interactions']} total interactions ({item['breakdown']})")

    # 2. Shafana Cashback
    sf = get_shared_shafana_store()
    sf_orders = [e for e in sf.get("entries", []) if e.get("role") == "shafana_order"]
    sf_bill = sum(float(e.get("amount", 0)) for e in sf_orders)
    sf_earned = float(sf.get("openingCb", 0) or 0) + sum(float(e.get("cashback_earned", 0)) for e in sf_orders)
    sf_used = float(sf.get("manualCbUsed", 0) or 0)
    sf_left = sf_earned - sf_used

    # 3. Saved SmartEMI Plans, Fold Tags & Bill Names/Paid Status
    bn = unlock_statements.load_bill_names_web()
    custom_names_map = dict(bn.get("bill_names") or {})
    custom_names_map.update(st.session_state.emi_nicknames)
    paid_cards_map = dict(bn.get("paid_cards") or {})

    emi_plan_lines = [
        f"- Loan #{p.get('loan_id')} ({custom_names_map.get(str(p.get('loan_id')), p.get('plan_name'))}): ₹{p.get('amount', 0):,.2f}, {p.get('tenure_months')} mos, fee ₹{p.get('processing_fee', 0):,.0f}"
        for p in bn.get("emi_plans", [])
    ]
    fold_lines = [
        f"- {ft.get('date')}: Card **{ft.get('card_last4')} ({ft.get('bank_short', 'ICICI Amazon')}) ₹{ft.get('amount', 0):,.0f} ({ft.get('paid_to')}) -> Note: {ft.get('note')}"
        for ft in bn.get("fold_tags", [])[:15]
    ]

    # 4. Credit Card Statements & Date-Wise Paid/Unpaid Bills (Live Session + Persisted Summaries)
    stmt_lines = []
    seen_banks = set()
    for k_st, rdata in st.session_state.statements_data.items():
        if (rdata.get("shafana_meta") or {}).get("is_shafana") or (rdata.get("kayal_meta") or {}).get("is_kayal"):
            continue
        b_short = rdata.get("bank_short", "")
        s_month = rdata.get("statement_month", "")
        seen_banks.add(f"{b_short}_{s_month}")
        emis = rdata.get("ongoing_emis", [])
        emi_parts = []
        for e in emis:
            lid = str(e.get("loan_id", ""))
            ename = custom_names_map.get(lid) or e.get("custom_name") or lid
            is_p, p_dt = _is_card_paid(paid_cards_map, lid, ename)
            status_lbl = f"PAID {p_dt}".strip() if is_p else "UNPAID"
            emi_parts.append(f"{ename} (Loan {lid}): {e.get('total_amount')}, Monthly EMI {e.get('monthly_emi', '-')}, {e.get('balance_tenure')} [{status_lbl}]")
        card_parts = []
        for dt_str, g in (rdata.get("date_groups") or {}).items():
            tot = float(g.get("total", 0) or 0)
            if tot <= 0:
                continue
            d_key = re.sub(r"[^a-zA-Z0-9_]", "_", f"date_{b_short}_{s_month}_{dt_str}")
            c_name = custom_names_map.get(d_key, "")
            is_p, p_dt = _is_card_paid(paid_cards_map, d_key, c_name)
            status_lbl = f"PAID {p_dt}".strip() if is_p else "UNPAID"
            it_str = ", ".join(f"{it.get('description', '')} ₹{float(it.get('amount', 0)):,.2f}" for it in (g.get("items") or []) if not it.get("is_credit"))
            lbl_str = f" [{c_name}]" if c_name else ""
            card_parts.append(f"  - {dt_str}{lbl_str}: ₹{tot:,.2f} [{status_lbl}] — {it_str}")
        stmt_lines.append(
            f"* {b_short} ({s_month}): Total Due {rdata.get('total_due')}, Due Date {rdata.get('due_date')}\n"
            + (f"  Ongoing EMIs: {'; '.join(emi_parts)}\n" if emi_parts else "")
            + ("  Date-Wise Bill Cards:\n" + "\n".join(card_parts) if card_parts else "")
        )

    for s_key, s_obj in (bn.get("statement_summaries") or {}).items():
        b_short = s_obj.get("bank_short", "")
        s_month = s_obj.get("statement_month", "")
        if f"{b_short}_{s_month}" in seen_banks:
            continue
        emi_parts = []
        for e in s_obj.get("ongoing_emis", []):
            lid = str(e.get("loan_id", ""))
            ename = custom_names_map.get(lid) or e.get("name") or lid
            is_p, p_dt = _is_card_paid(paid_cards_map, lid, ename)
            status_lbl = f"PAID {p_dt}".strip() if is_p else "UNPAID"
            emi_parts.append(f"{ename} (Loan {lid}): {e.get('total_amount')}, Monthly EMI {e.get('monthly_emi', '-')}, {e.get('balance_tenure')} [{status_lbl}]")
        card_parts = []
        for dc in s_obj.get("date_cards", []):
            d_key = dc.get("bill_key", "")
            fb_key = dc.get("fallback_key", "")
            c_name = custom_names_map.get(d_key) or custom_names_map.get(fb_key) or dc.get("custom_name", "")
            is_p, p_dt = _is_card_paid(paid_cards_map, d_key, fb_key, c_name)
            status_lbl = f"PAID {p_dt}".strip() if is_p else "UNPAID"
            lbl_str = f" [{c_name}]" if c_name else ""
            it_str = ", ".join(dc.get("items") or [])
            card_parts.append(f"  - {dc.get('date')}{lbl_str}: ₹{float(dc.get('total', 0)):,.2f} [{status_lbl}] — {it_str}")
        stmt_lines.append(
            f"* {b_short} ({s_month}): Total Due {s_obj.get('total_due')}, Due Date {s_obj.get('due_date')}\n"
            + (f"  Ongoing EMIs: {'; '.join(emi_parts)}\n" if emi_parts else "")
            + ("  Date-Wise Bill Cards:\n" + "\n".join(card_parts) if card_parts else "")
        )

    return (
        f"Current IST Time: {now_ist}\n\n"
        f"[DR. KAYALVIZHI DUTY ROSTER ({ky.get('center_name', 'CHC Thirunallar')}, {ky.get('period', '')})]\n"
        + "\n".join(ky_lines) + "\n"
        + ("Weekly Doctor Totals:\n" + "\n".join(wk_lines) + "\n" if wk_lines else "")
        + ("Doctor Relief & Combination Analysis:\n" + "\n".join(combo_lines) + "\n" if combo_lines else "")
        + f"\n[SHAFANA CASHBACK]\nBill Due: ₹{sf_bill:,.2f}, Earned: ₹{sf_earned:,.2f}, Used: ₹{sf_used:,.2f}, Left: ₹{sf_left:,.2f}\n"
        + ("\n[SAVED SMARTEMI PLANS]\n" + "\n".join(emi_plan_lines) + "\n" if emi_plan_lines else "")
        + ("\n[SAVED FOLD TAGS]\n" + "\n".join(fold_lines) + "\n" if fold_lines else "")
        + ("\n[EXPENSE CALCULATOR & UPI RECEIPTS LEDGER]\n" + "\n".join(
            f"- {ex.get('date_time')}: ₹{float(ex.get('amount', 0)):,.2f} paid to {ex.get('paid_to')} [{ex.get('category', 'UPI')}] via {ex.get('app_name', 'UPI')} (Payee: {ex.get('payee_upi', '-')}, Txn ID: {ex.get('transaction_id', '-')})"
            for ex in (get_shared_expenses_store().get("entries") or [])
        ) + f"\nTotal Logged Expenses: ₹{sum(float(x.get('amount', 0)) for x in (get_shared_expenses_store().get('entries') or [])):,.2f}\n")
        + ("\n[CREDIT CARD STATEMENTS, EMIS & DATE-WISE PAID/UNPAID BILLS]\n" + "\n".join(stmt_lines) if stmt_lines else "\n[CREDIT CARD STATEMENTS]\nNone available.")
        + "\n\n[PRE-COMPUTED BILLS SHARE & BORROWER MATH (EXACT)]\n" + _format_bills_breakdown_for_ai(_get_all_bills_breakdowns(prefer_live_only=False))
    )

def _ask_gemini_api(user_prompt, api_key):
    import re
    import urllib.request
    import urllib.error
    sys_ctx = (
        "You are a concise, helpful personal assistant inside Saravana's Smart Bill Segregator app. "
        "Answer accurately using ONLY the provided context about Dr. Kayalvizhi's duty roster, Saravana's credit card bills/EMIs, "
        "Shafana's cashback, and saved SmartEMI plans. Keep answers short, clear, and in ₹ for currency.\n\n"
        + _build_compact_ai_context()
    )
    payload = {
        "system_instruction": {"parts": [{"text": sys_ctx}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1024}
    }

    def _try_model(m_name):
        clean_m = m_name.replace("models/", "").strip()
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{clean_m}:generateContent?key={api_key}"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            res_json = json.loads(resp.read().decode("utf-8"))
        cands = res_json.get("candidates") or []
        if cands:
            parts = (cands[0].get("content") or {}).get("parts") or []
            ans = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
            if not ans:
                ans = "".join(p.get("text", "") for p in parts).strip()
            if ans:
                st.session_state["working_gemini_model"] = clean_m
                return ans
        return None

    candidates = []
    cached_m = st.session_state.get("working_gemini_model")
    if cached_m:
        candidates.append(cached_m)
    # Strictly Google AI Studio FREE-TIER Flash / Flash-Lite models (never paid-only Pro/Ultra)
    for m in (
        "gemini-2.5-flash-lite",
        "gemini-2.5-flash",
        "gemini-flash-lite-latest",
        "gemini-flash-latest",
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
    ):
        if m not in candidates:
            candidates.append(m)

    tried = set()
    last_err = ""
    idx = 0
    while idx < len(candidates):
        model_name = candidates[idx]
        idx += 1
        if not model_name or model_name in tried:
            continue
        tried.add(model_name)
        try:
            ans = _try_model(model_name)
            if ans:
                return True, ans
        except urllib.error.HTTPError as he:
            err_body = he.read().decode("utf-8", errors="ignore")
            last_err = f"HTTP {he.code}: {err_body[:220]}"
            # If the API error suggests a specific replacement model (e.g. "use models/gemini-3.5-flash-lite"), try it next
            suggested = re.findall(r"use\s+models/([a-zA-Z0-9._-]+)", err_body)
            for s_mod in suggested:
                if s_mod not in tried and s_mod not in candidates:
                    candidates.insert(idx, s_mod)
        except Exception as ex:
            last_err = str(ex)

    # Dynamic fallback: query /v1beta/models for any available generateContent model on this API key
    try:
        list_url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
        with urllib.request.urlopen(list_url, timeout=10) as lresp:
            m_list = json.loads(lresp.read().decode("utf-8")).get("models") or []
        avail = []
        for m_obj in m_list:
            m_id = (m_obj.get("name") or "").replace("models/", "").strip()
            methods = m_obj.get("supportedGenerationMethods") or []
            if "generateContent" in methods and m_id and m_id not in tried:
                if ("flash" in m_id or "gemma" in m_id) and not any(x in m_id for x in ("pro", "ultra", "thinking", "tts", "image", "embedding", "imagen", "veo", "aqa", "audio", "robotics", "computer-use")):
                    avail.append(m_id)
        avail.sort(key=lambda x: (0 if "flash" in x else 1, 0 if "3.5" in x or "3" in x else 1, x))
        for m_id in avail[:4]:
            try:
                ans = _try_model(m_id)
                if ans:
                    return True, ans
            except Exception as ex2:
                last_err = str(ex2)
    except Exception:
        pass

    return False, last_err or "No response from Gemini API."

# --- Live Summary Metrics for Header & Segmented Navigation ---
shared_sf = get_shared_shafana_store()
sf_entries = [e for e in shared_sf.get("entries", []) if e.get("role") == "shafana_order"]
sf_open_cb = float(shared_sf.get("openingCb", 0.0) or 0.0)
sf_cb_used = float(shared_sf.get("manualCbUsed", 0.0) or 0.0)
sf_bill_due = sum(float(e.get("amount", 0.0)) for e in sf_entries)
sf_cb_earned = sum(float(e.get("cashback_earned", 0.0)) for e in sf_entries)
sf_net_kitty = sf_open_cb + sf_cb_earned - sf_cb_used

shared_ky = get_shared_kayal_store()
ky_entries = shared_ky.get("entries", [])
ky_active = sum(1 for e in ky_entries if e.get("shift", "OFF").upper() != "OFF")
ky_off = sum(1 for e in ky_entries if e.get("shift", "OFF").upper() == "OFF")

active_vault_list = [
    name for key, name in [("scapia", "Scapia"), ("hdfc", "HDFC"), ("icici", "ICICI"), ("sbi", "SBI"), ("payslip", "Payslip")]
    if st.session_state.session_passwords.get(key)
]
vault_status_text = f"Vault ({len(active_vault_list)})" if active_vault_list else "Vault Empty"
git_info = get_git_last_updated_info()

# --- Sleek Apple / Fintech Top Header Bar ---
hdr_col1, hdr_col2 = st.columns([5.5, 1.1])
with hdr_col1:
    st.markdown(f"""
    <div style="display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; padding: 4px 0 8px 0;">
        <div style="display: flex; align-items: center; gap: 12px;">
            <div style="width: 38px; height: 38px; border-radius: 11px; background: linear-gradient(135deg, #6366f1 0%, #4f46e5 100%); display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 14px rgba(99, 102, 241, 0.3);">
                <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="5" width="20" height="14" rx="2"/><line x1="2" y1="10" x2="22" y2="10"/></svg>
            </div>
            <div>
                <div style="font-size: 20px; font-weight: 800; letter-spacing: -0.025em; color: {text_primary}; line-height: 1.15;">Smart Bill Segregator</div>
                <div style="font-size: 11.5px; font-weight: 500; color: {text_secondary}; margin-top: 2px;">
                    {vault_status_text} &nbsp;·&nbsp; Kayalvizhi: {ky_active} Shifts / {ky_off} Off &nbsp;·&nbsp; Shafana: ₹{sf_bill_due:,.0f} Due (₹{sf_net_kitty:,.0f} CB) &nbsp;·&nbsp; <span style="font-family: monospace;">#{html_lib.escape(git_info['hash'])}</span>
                </div>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)
with hdr_col2:
    theme_btn_label = "Light Mode" if is_dark else "Dark Mode"
    if st.button(theme_btn_label, use_container_width=True, type="secondary", key="btn_toggle_ui_theme"):
        st.session_state.ui_theme = "light" if is_dark else "dark"
        st.rerun()

shared_exp = get_shared_expenses_store()
exp_entries = shared_exp.get("entries", [])
exp_total_amt = sum(float(e.get("amount", 0.0) or 0.0) for e in exp_entries)

# --- Single Segmented Top Navigation Bar (6 Clean Tabs) ---
nav_cols = st.columns(6)
nav_items = [
    ("statements", "Statements & EMIs"),
    ("expenses", f"Expenses (₹{exp_total_amt:,.0f})"),
    ("kayal", f"Dr. Kayalvizhi ({ky_active})"),
    ("shafana", f"Shafana (₹{sf_bill_due:,.0f})"),
    ("ai", "Ask Gemini AI"),
    ("settings", f"Vault ({len(active_vault_list)})")
]
for idx, (nav_key, nav_label) in enumerate(nav_items):
    is_curr = (st.session_state.active_nav == nav_key)
    if nav_cols[idx].button(
        nav_label,
        use_container_width=True,
        type="primary" if is_curr else "secondary",
        key=f"top_seg_nav_{nav_key}"
    ):
        st.session_state.active_nav = nav_key
        if nav_key == "kayal":
            st.session_state.show_kayal_roster = True
            st.session_state.show_shafana_tracker = False
            st.session_state.active_special_view = "kayal"
        elif nav_key == "shafana":
            st.session_state.show_shafana_tracker = True
            st.session_state.show_kayal_roster = False
            st.session_state.active_special_view = "shafana"
        elif nav_key == "statements":
            st.session_state.show_kayal_roster = False
            st.session_state.show_shafana_tracker = False
            st.session_state.active_special_view = None
        elif nav_key == "ai":
            st.session_state.show_ai_chat = True
        st.rerun()

st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)

# --- Compact File Uploader (Visible on Statements, Dr. Kayalvizhi, and Shafana views) ---
if st.session_state.active_nav in ("statements", "kayal", "shafana"):
    uploaded_files = st.file_uploader(
        "Drop Statement PDFs, Fold / Shafana Screenshots, or Dr. Kayalvizhi Duty Roster Photo (Processed strictly in RAM)",
        type=["pdf", "png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key="main_file_uploader"
    )
else:
    uploaded_files = None

# --- Process Uploaded Files Strictly in RAM (Zero Disk Writes!) ---
st.session_state.statements_data = {}
if uploaded_files:
    pdf_files = [f for f in uploaded_files if f.name.lower().endswith(".pdf")]
    img_files = [f for f in uploaded_files if not f.name.lower().endswith(".pdf")]

    if img_files:
        roster_imgs = []
        fold_imgs = []
        expense_imgs = []
        shafana_imgs = []
        for f in img_files:
            raw_b = f.getvalue()
            if st.session_state.active_nav == "expenses" or unlock_statements.is_upi_expense_screenshot(raw_b, f.name):
                expense_imgs.append({"name": f.name, "bytes": raw_b})
            elif st.session_state.show_kayal_roster or unlock_statements.is_duty_roster_image(raw_b, f.name):
                roster_imgs.append({"name": f.name, "bytes": raw_b})
            elif unlock_statements.is_fold_screenshot(raw_b, f.name):
                fold_imgs.append({"name": f.name, "bytes": raw_b})
            else:
                shafana_imgs.append({"name": f.name, "bytes": raw_b})

        if expense_imgs:
            exp_ledger = get_shared_expenses_store()
            seen_uploads = st.session_state.setdefault("processed_exp_hashes", set())
            added_exp = []
            newly_persisted = False
            for e_img in expense_imgs:
                f_sig = f"{e_img['name']}_{len(e_img['bytes'])}"
                parsed_e = unlock_statements.parse_expense_screenshot(e_img["bytes"], e_img["name"])
                added_exp.append(parsed_e)
                if f_sig not in seen_uploads:
                    seen_uploads.add(f_sig)
                    # Remove existing duplicate ID if present and insert fresh at top (#1) of table
                    exp_ledger["entries"] = [x for x in exp_ledger.get("entries", []) if x.get("id") != parsed_e["id"]]
                    exp_ledger["entries"].insert(0, parsed_e)
                    newly_persisted = True
            if newly_persisted:
                update_shared_expenses_store(exp_ledger, commit_msg="Auto-log UPI expense screenshot")
                st.session_state.active_nav = "expenses"
            for ae in added_exp:
                st.success(
                    f"✅ Parsed Screenshot ({ae['source_file']}): ₹{ae['amount']:,.2f} · Paid to: {ae['paid_to']} · "
                    f"Date & Time: {ae['date_time']} · Notes: {ae.get('notes', 'UPI')} · "
                    f"{ae['app_name']} (Txn ID: {ae['transaction_id'] or 'Logged'})"
                )

        if fold_imgs:
            fl_ok, fl_msg, fl_res = unlock_statements.process_fold_screenshots(fold_imgs)
            if fl_ok and fl_res:
                sync_bill_names_to_github(commit_msg="Auto-sync Fold transaction tag")
                ext_list = fl_res.get("extracted", [])
                for ex in ext_list:
                    st.success(
                        f"🏷️ Fold Tag Saved for Next Statement: Card **{ex.get('card_last4') or 'Card'} • "
                        f"₹{ex.get('amount', 0):,.0f} • {ex.get('date')} • Paid To: {ex.get('paid_to')} • "
                        f"Auto-Name: '{ex.get('note')}'"
                    )
                if fl_res.get("shafana_data"):
                    update_shared_shafana_store(unlock_statements.load_shafana_web_ledger())
                    st.session_state.statements_data["Shafana_Cashback"] = fl_res["shafana_data"]

        if roster_imgs:
            ky_ok, ky_msg, ky_data = unlock_statements.process_kayal_duty_roster(roster_imgs)
            if ky_ok and ky_data:
                update_shared_kayal_store(unlock_statements.load_kayal_web_roster())
                st.session_state.statements_data["Kayal_Duty_Roster"] = ky_data
                st.session_state.active_special_view = "kayal"
                km = ky_data.get("kayal_meta", {})
                ist_greet, ist_now_str = get_ist_kayal_greeting()
                st.toast(f"{ist_greet} ({ist_now_str}) — With Love, Saro 💖", icon="💖")
                st.success(
                    f"{ist_greet} • Loaded at {ist_now_str} — "
                    f"{km.get('active_count', 0)} Active Shifts & {km.get('off_count', 0)} Off Days Together! "
                    f"Tap '📲 Share Screenshot on WhatsApp' below — With Love, Saro 💖"
                )

        if shafana_imgs:
            sf_ok, sf_msg, sf_data = unlock_statements.process_shafana_screenshots(shafana_imgs)
            if sf_ok and sf_data:
                update_shared_shafana_store(unlock_statements.load_shafana_web_ledger())
                st.session_state.statements_data["Shafana_Cashback"] = sf_data
                sm = sf_data.get("shafana_meta", {})
                st.success(
                    f"🎁 Shafana Amazon Cashback Screenshot(s) Loaded ({len(shafana_imgs)} file(s)) — "
                    f"Full Bill to Collect: ₹{sm.get('bill_due_total', 0):,.2f} • "
                    f"Cashback Earned: +₹{sm.get('cb_earned_total', 0):,.2f}"
                )

    for up_file in pdf_files:
        pdf_bytes_io = io.BytesIO(up_file.getvalue())
        
        success, msg, rdata = unlock_statements.process_statement_file(
            up_file.name,
            base_downloads_dir=".",
            custom_passwords=st.session_state.session_passwords,
            file_obj=pdf_bytes_io,
            save_to_disk=False,
            custom_emi_names=st.session_state.emi_nicknames
        )
        if success and rdata:
            if (
                rdata.get("bank_short") not in ("Scapia Axis", "SBI SimplyCLICK", "ICICI Amazon", "HDFC", "Salary Payslip", "EMI Amortization")
                or rdata.get("bank_name") == "Bank Statement"
                or not rdata.get("date_groups")
                or not rdata.get("all_txns")
            ):
                success = False
                msg = f"Non-Bill / Non-Transactional PDF Detected ({up_file.name}): 0 bill transactions found. Please upload a valid Axis Bank (Scapia), HDFC, ICICI, SBI credit card statement, or Salary Payslip."
                rdata = None

        if success and rdata:
            slot_key = f"{rdata['bank_short']}_{rdata.get('statement_month', up_file.name)}"
            if rdata.get("bank_short") == "EMI Amortization":
                sync_bill_names_to_github(commit_msg="Auto-sync SmartEMI Amortization plan")
                am = rdata.get("emi_amort_meta", {})
                lid = am.get("loan_id", "")
                pname = am.get("plan_name", up_file.name)
                st.success(
                    f"💾 Saved SmartEMI Amortization Plan for Future Splits (Not Opened as a Current Bill): "
                    f"Loan #{lid} ({pname}) • ₹{am.get('amount', 0):,.2f} • "
                    f"{am.get('tenure_months', 0)} Months ({am.get('interest_rate', '')}) • "
                    f"Fee ₹{am.get('processing_fee', 0):,.0f}"
                )
                with st.form(key=f"rename_amort_{lid}_{up_file.name}"):
                    rn_col1, rn_col2 = st.columns([3, 1])
                    with rn_col1:
                        new_loan_name = st.text_input(
                            "🏷️ Name this EMI Loan for future monthly statements:",
                            value=st.session_state.emi_nicknames.get(lid, pname),
                            placeholder="e.g. Galaxy watch 8 classic Saravana",
                            key=f"inp_amort_name_{lid}_{up_file.name}"
                        )
                    with rn_col2:
                        st.markdown("<div style='height:26px;'></div>", unsafe_allow_html=True)
                        if st.form_submit_button("💾 Save Loan Name", use_container_width=True):
                            if new_loan_name.strip() and lid:
                                clean_n = new_loan_name.strip()
                                st.session_state.emi_nicknames[lid] = clean_n
                                meta_bn = unlock_statements.load_bill_names_web()
                                meta_bn.setdefault("bill_names", {})[lid] = clean_n
                                for ep in meta_bn.get("emi_plans", []):
                                    if ep.get("loan_id") == lid:
                                        ep["plan_name"] = clean_n
                                unlock_statements.save_bill_names_web(meta_bn)
                                sync_bill_names_to_github(meta_bn, commit_msg=f"Rename Loan #{lid}")
                                st.session_state["pending_save_emi_vault"] = {
                                    "names": dict(st.session_state.emi_nicknames),
                                    "phones": dict(st.session_state.emi_phones)
                                }
                                st.success(f"🏷️ Saved Loan #{lid} as '{clean_n}' for future splits!")
            else:
                st.session_state.statements_data[slot_key] = rdata
                _save_statement_summary_to_bill_names(slot_key, rdata)
                if rdata.get("payslip_meta", {}).get("is_payslip"):
                    pm = rdata["payslip_meta"]
                    st.success(f"Salary Payslip Loaded: {up_file.name} ({pm.get('pay_period')}) — Net Pay {pm.get('net_pay')} • Full 30-Day Rate: ₹{pm.get('full_month_gross', 0):,.2f}/mo (₹{pm.get('per_day_rate', 0):,.2f}/day)")
                else:
                    st.success(f"Unlocked in memory: {up_file.name} ({rdata.get('bank_name')}) — {len(rdata.get('date_groups', {}))} date groups found")
            if rdata.get("unlocked_pdf_b64"):
                try:
                    _pdf_raw = base64.b64decode(rdata["unlocked_pdf_b64"])
                    st.download_button(
                        label=f"Download Unlocked PDF ({up_file.name})",
                        data=_pdf_raw,
                        file_name=f"Unlocked_{up_file.name}",
                        mime="application/pdf",
                        key=f"dl_unlocked_{slot_key}_{up_file.name}",
                        use_container_width=True
                    )
                except Exception:
                    pass
        else:
            st.error(f"⚠️ {up_file.name}: {msg}")
            if "password" in msg.lower():
                with st.form(key=f"pwd_unlock_{up_file.name}"):
                    fname_low = up_file.name.lower()
                    if "scapia" in fname_low or "axis" in fname_low or "federal" in fname_low: def_idx = 0
                    elif "5268" in fname_low or "hdfc" in fname_low or "swiggy" in fname_low: def_idx = 1
                    elif "4315" in fname_low or "icici" in fname_low or "amazon" in fname_low: def_idx = 2
                    elif "payslip" in fname_low or "skillveri" in fname_low or "salary" in fname_low or "tds" in fname_low: def_idx = 4
                    else: def_idx = 3

                    st.markdown(f"**Unlock `{up_file.name}`:**")
                    selected_bank = st.radio(
                        "Statement / Payslip Format:",
                        ["Axis Bank (Scapia)", "HDFC Bank (Swiggy)", "ICICI Bank (Amazon Pay)", "SBI Card (SimplyCLICK)", "Salary Payslip (Skillveri)", "EMI Amortization (SmartEMI)"],
                        index=def_idx,
                        horizontal=True,
                        key=f"bank_choice_{up_file.name}"
                    )
                    if "Amortization" in selected_bank or "SmartEMI" in selected_bank:
                        hint_desc = "First 4 letters of Name in CAPITAL + Last 4 digits of Card (e.g. SARA8844)"
                        bank_key = "emi_amort"
                    elif "Payslip" in selected_bank or "Skillveri" in selected_bank:
                        hint_desc = "Employee No + PAN [last 4 digits] (e.g. 115000A or 1234000A)"
                        bank_key = "payslip"
                    elif "Scapia" in selected_bank or "Axis" in selected_bank:
                        hint_desc = "First 4 letters of name in UPPERCASE + DDMM (e.g. ROHI2512)"
                        bank_key = "scapia"
                    elif "SBI" in selected_bank:
                        hint_desc = "Date of Birth in DDMMYYYY + Last 4 digits of card (e.g. 150819954321)"
                        bank_key = "sbi"
                    elif "HDFC" in selected_bank:
                        hint_desc = "First 4 letters of name in UPPERCASE + DDMM (e.g. ROHI2512)"
                        bank_key = "hdfc"
                    else:
                        hint_desc = "First 4 letters of name in lowercase + DDMM (e.g. rohi2512)"
                        bank_key = "icici"

                    st.caption(f"🔑 Password pattern: **{hint_desc}**")
                    inline_pwd = st.text_input(f"Enter {selected_bank} password:", type="password", key=f"inp_{up_file.name}")
                    if st.form_submit_button("Unlock & Save to Device Vault", use_container_width=True):
                        if inline_pwd.strip():
                            st.session_state.session_passwords[bank_key] = inline_pwd.strip()
                            st.session_state["pending_save_vault"] = dict(st.session_state.session_passwords)
                            st.session_state["sidebar_toast_until"] = time.time() + 5.0
                            st.session_state["sidebar_toast_notice"] = {
                                "type": "success",
                                "title": f"Password Saved for {selected_bank}",
                                "desc": "Stored in browser vault for this device."
                            }
                            st.rerun()

# Keep special views synchronized with active_nav
has_icici_loaded = any("icici" in k.lower() for k in st.session_state.statements_data.keys())
if (st.session_state.active_nav == "kayal" or st.session_state.show_kayal_roster) and "Kayal_Duty_Roster" not in st.session_state.statements_data:
    st.session_state.statements_data["Kayal_Duty_Roster"] = unlock_statements.build_kayal_statement_from_roster(get_shared_kayal_store())
if (st.session_state.active_nav == "shafana" or st.session_state.show_shafana_tracker or has_icici_loaded) and "Shafana_Cashback" not in st.session_state.statements_data:
    st.session_state.statements_data["Shafana_Cashback"] = unlock_statements.build_shafana_statement_from_ledger(get_shared_shafana_store())

# ==============================================================================
# VIEW 1: ASK GEMINI AI ASSISTANT
# ==============================================================================
if st.session_state.active_nav == "ai":
    st.markdown(f"""
    <div style="background: {bg_surface}; border: 1px solid {border_subtle}; border-radius: 18px; padding: 18px 20px; margin-bottom: 14px; backdrop-filter: blur(20px) saturate(180%);">
        <div style="font-size: 16px; font-weight: 700; letter-spacing: -0.02em; color: {text_primary};">Gemini AI Assistant</div>
        <div style="font-size: 12.5px; color: {text_secondary}; margin-top: 2px;">Connected to Dr. Kayalvizhi's full CHC Thirunallar roster &amp; relief combinations, ICICI/HDFC paid &amp; unpaid bill cards, ongoing EMIs, and Shafana's cashback ledger.</div>
    </div>
    """, unsafe_allow_html=True)

    gemini_key = _get_gemini_api_key()
    if not gemini_key:
        st.info("Add your Gemini API Key in Streamlit Cloud Secrets (`GEMINI_API_KEY`) or open the **Vault & Settings** tab above.")
    else:
        q_cols = st.columns([1.2, 1.2, 1.1, 0.7])
        quick_prompt = None
        if q_cols[0].button("Kayalvizhi's relief combos & next off", use_container_width=True, key="ai_q1"):
            quick_prompt = "Which doctor relieves Dr. Kayalvizhi the most, what is her highest doctor combo, and when is her next off day?"
        if q_cols[1].button("Unpaid ICICI & HDFC bills", use_container_width=True, key="ai_q2"):
            quick_prompt = "Which bills and EMIs are unpaid in ICICI Amazon and HDFC, and what are their amounts?"
        if q_cols[2].button("Shafana cashback summary", use_container_width=True, key="ai_q3"):
            quick_prompt = "What is Shafana's total bill due and remaining cashback balance?"
        if q_cols[3].button("🗑️ Clear Chatbot", use_container_width=True, type="secondary", key="ai_clr"):
            st.session_state.ai_chat_history = []
            st.rerun()

        for msg in st.session_state.ai_chat_history:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

        typed_prompt = st.chat_input("Ask about Kayalvizhi's duty combos, unpaid ICICI/HDFC bills, EMIs, or Shafana's cashback...", key="gemini_chat_inp")
        final_prompt = quick_prompt or typed_prompt
        if final_prompt:
            st.session_state.ai_chat_history.append({"role": "user", "content": final_prompt})
            with st.spinner("Analyzing ledger & roster context..."):
                ok_ai, ans_ai = _ask_gemini_api(final_prompt, gemini_key)
            reply_txt = ans_ai if ok_ai else f"Gemini API Error: {ans_ai}"
            st.session_state.ai_chat_history.append({"role": "assistant", "content": reply_txt})
            st.rerun()

# ==============================================================================
# VIEW 2: VAULT & SETTINGS (IN-PAGE DRAWER REPLACING BULKY LEFT SIDEBAR)
# ==============================================================================
elif st.session_state.active_nav == "settings":
    set_col1, set_col2 = st.columns(2)
    with set_col1:
        st.markdown(f"""
        <div style="background: {bg_surface}; border: 1px solid {border_subtle}; border-radius: 16px; padding: 16px 18px; margin-bottom: 12px;">
            <div style="font-size: 15px; font-weight: 700; color: {text_primary}; letter-spacing: -0.015em;">Device Password Vault</div>
            <div style="font-size: 12px; color: {text_secondary}; margin-top: 2px;">Stored strictly in your browser's localStorage on this device. Never transmitted to or stored on any server disk.</div>
        </div>
        """, unsafe_allow_html=True)

        scapia_val = st.text_input("Axis Bank (Scapia) Password", value=st.session_state.session_passwords.get("scapia", ""), type="password", help="UPPERCASE name (4) + DDMM", key="input_scapia_pwd")
        hdfc_val = st.text_input("HDFC Bank Password", value=st.session_state.session_passwords.get("hdfc", ""), type="password", help="UPPERCASE name (4) + DDMM or Name(4)+CardLast4 for SmartEMI", key="input_hdfc_pwd")
        icici_val = st.text_input("ICICI Bank Password", value=st.session_state.session_passwords.get("icici", ""), type="password", help="Lowercase name (4) + DDMM", key="input_icici_pwd")
        sbi_val = st.text_input("SBI SimplyCLICK Password", value=st.session_state.session_passwords.get("sbi", ""), type="password", help="DDMMYYYY + Last 4 digits of card", key="input_sbi_pwd")
        payslip_val = st.text_input("Salary Payslip Password", value=st.session_state.session_passwords.get("payslip", ""), type="password", help="Employee No + PAN last 4 digits (e.g. 115000A)", key="input_payslip_pwd")

        v_b1, v_b2 = st.columns(2)
        if v_b1.button("Save Vault on This Device", use_container_width=True, type="primary", key="btn_save_vault_main"):
            st.session_state.session_passwords["scapia"] = scapia_val.strip()
            st.session_state.session_passwords["hdfc"] = hdfc_val.strip()
            st.session_state.session_passwords["icici"] = icici_val.strip()
            st.session_state.session_passwords["sbi"] = sbi_val.strip()
            st.session_state.session_passwords["payslip"] = payslip_val.strip()
            st.session_state["pending_save_vault"] = dict(st.session_state.session_passwords)
            st.success("Passwords saved to browser localStorage on this device.")
            st.rerun()
        if v_b2.button("Clear Saved Passwords", use_container_width=True, type="secondary", key="btn_forget_vault_main"):
            forget_browser_passwords()
            st.rerun()

    with set_col2:
        st.markdown(f"""
        <div style="background: {bg_surface}; border: 1px solid {border_subtle}; border-radius: 16px; padding: 16px 18px; margin-bottom: 12px;">
            <div style="font-size: 15px; font-weight: 700; color: {text_primary}; letter-spacing: -0.015em;">EMI Nicknames &amp; Cloud Sync</div>
            <div style="font-size: 12px; color: {text_secondary}; margin-top: 2px;">Assign friend names &amp; WhatsApp numbers to EMI loans, or configure Google Sheets &amp; Gemini API keys.</div>
        </div>
        """, unsafe_allow_html=True)

        if st.session_state.emi_nicknames:
            for lid, lname in list(st.session_state.emi_nicknames.items()):
                lphone = st.session_state.emi_phones.get(lid) or st.session_state.emi_phones.get(lname, "")
                phone_badge = f" · +{lphone}" if lphone else ""
                st.markdown(
                    f"<div style='background:{bg_elevated};border:1px solid {border_subtle};border-radius:10px;padding:8px 12px;margin-bottom:6px;font-size:12px;color:{text_primary};display:flex;justify-content:space-between;'>"
                    f"<b>{html_lib.escape(lname)}</b> <span style='font-family:monospace;color:{text_secondary};'>{html_lib.escape(lid)}{html_lib.escape(phone_badge)}</span>"
                    f"</div>",
                    unsafe_allow_html=True
                )

        emi_loan_key = st.text_input("Loan ID / EMI Key", placeholder="e.g. 146608745 or 28/09/2026_44370.00", key="side_emi_key")
        emi_friend_name = st.text_input("Friend / Item Nickname", placeholder="e.g. Naveen S25 Edge", key="side_emi_name")
        emi_friend_phone = st.text_input("Friend WhatsApp No. (Optional)", placeholder="10-digit mobile", key="side_emi_phone")
        e_b1, e_b2 = st.columns(2)
        if e_b1.button("Save EMI Nickname", use_container_width=True, type="primary", key="btn_save_emi_side"):
            if emi_loan_key.strip() and emi_friend_name.strip():
                k_clean = emi_loan_key.strip()
                n_clean = emi_friend_name.strip()
                p_digits = "".join(ch for ch in emi_friend_phone.strip() if ch.isdigit())
                if len(p_digits) == 10:
                    p_digits = "91" + p_digits
                st.session_state.emi_nicknames[k_clean] = n_clean
                if p_digits:
                    st.session_state.emi_phones[k_clean] = p_digits
                    st.session_state.emi_phones[n_clean] = p_digits
                st.session_state["pending_save_emi_vault"] = {
                    "names": dict(st.session_state.emi_nicknames),
                    "phones": dict(st.session_state.emi_phones)
                }
                meta_bn = unlock_statements.load_bill_names_web()
                meta_bn.setdefault("bill_names", {})[k_clean] = n_clean
                unlock_statements.save_bill_names_web(meta_bn)
                sync_bill_names_to_github(meta_bn, commit_msg=f"Save EMI nickname {n_clean}")
                st.rerun()
        if e_b2.button("Clear EMI Nicknames", use_container_width=True, type="secondary", key="btn_clear_emi_side"):
            st.session_state.emi_nicknames = {}
            st.session_state.emi_phones = {}
            st.session_state["pending_clear_emi_vault"] = True
            st.session_state["emi_vault_cleared_until"] = time.time() + 4.0
            st.rerun()

        bn_int = unlock_statements.load_bill_names_web()
        default_wh_url = bn_int.get("sheets_webhook_url") or st.session_state.session_passwords.get("sheets_webhook_url", "")
        webhook_val = st.text_input("Google Sheets Web App URL (/exec)", value=default_wh_url, key="input_webhook_url")
        sync_wh_mobile = st.toggle(
            "📱 Sync Apps Script URL across PC & Mobile (GitHub)",
            value=bool(bn_int.get("sync_sheets_url_mobile", True)),
            help="Automatically syncs this Google Sheets Web App URL to your S24 Ultra via bill_names.json so you never have to paste it twice.",
            key="tog_sync_sheets_mobile"
        )
        auto_push_exp = st.toggle(
            "☁️ Auto-Push New Expense Screenshots to Google Sheets",
            value=bool(bn_int.get("auto_push_expenses_sheets", False)),
            help="When enabled, every UPI screenshot you upload is automatically pushed to Google Sheets with its Drive thumbnail.",
            key="tog_auto_push_exp_vault"
        )
        gemini_key_val = st.text_input("Gemini API Key (Optional if set in Streamlit Secrets)", value=st.session_state.session_passwords.get("gemini_api_key", ""), type="password", key="input_gemini_api_key")
        c_b1, c_b2 = st.columns(2)
        if c_b1.button("Save & Sync Integration Keys", use_container_width=True, type="primary", key="btn_save_integrations"):
            clean_wh = webhook_val.strip()
            st.session_state.session_passwords["sheets_webhook_url"] = clean_wh
            st.session_state.session_passwords["gemini_api_key"] = gemini_key_val.strip()
            st.session_state["pending_save_vault"] = dict(st.session_state.session_passwords)
            bn_int["sync_sheets_url_mobile"] = bool(sync_wh_mobile)
            bn_int["auto_push_expenses_sheets"] = bool(auto_push_exp)
            bn_int["sheets_webhook_url"] = clean_wh if sync_wh_mobile else ""
            unlock_statements.save_bill_names_web(bn_int)
            sync_bill_names_to_github(bn_int, commit_msg="Sync Google Sheets Apps Script URL & mobile toggle")
            st.success("Integration settings saved" + (" & synced to Mobile!" if sync_wh_mobile else " locally."))
            st.rerun()
        with c_b2:
            st.link_button("Google Sheet Template", unlock_statements.GOOGLE_SHEET_TEMPLATE_URL, use_container_width=True)

# ==============================================================================
# VIEW 3: SHAFANA CASHBACK QUICK CONTROLS + DASHBOARD
# ==============================================================================
elif st.session_state.active_nav == "shafana":
    sf_col1, sf_col2, sf_col3, sf_col4 = st.columns([1.4, 1, 1.4, 1])
    with sf_col1:
        new_cb_used = st.number_input("Cashback Used by Shafana (₹)", min_value=0.0, value=float(sf_cb_used), step=10.0, key="side_sf_cb_used")
    with sf_col2:
        st.markdown("<div style='height: 27px;'></div>", unsafe_allow_html=True)
        if st.button("Update Cashback Used", use_container_width=True, type="primary", key="side_save_cb_used"):
            shared_sf["manualCbUsed"] = float(new_cb_used)
            update_shared_shafana_store(shared_sf)
            st.session_state.statements_data["Shafana_Cashback"] = unlock_statements.build_shafana_statement_from_ledger(get_shared_shafana_store())
            st.rerun()
    with sf_col3:
        q_sf_amt = st.number_input("Add New Order Bill Amount (₹)", min_value=0.0, step=50.0, key="side_sf_amt")
    with sf_col4:
        st.markdown("<div style='height: 27px;'></div>", unsafe_allow_html=True)
        if st.button("Add Order (+5% CB)", use_container_width=True, type="secondary", key="side_add_sf_entry"):
            if q_sf_amt > 0:
                import math as _math
                ist_now = datetime.now(tz=timezone(timedelta(hours=5, minutes=30))).strftime("%d %b %Y")
                cb_calc = float(_math.floor(q_sf_amt * 0.05))
                shared_sf.setdefault("entries", []).insert(0, {
                    "id": f"ord_{int(time.time())}_{q_sf_amt:.2f}",
                    "method": "Amazon Pay Credit Card",
                    "description": "Amazon Order — Delivering to Raja Mohamed",
                    "amount": float(q_sf_amt),
                    "cashback_earned": cb_calc,
                    "date_time": ist_now,
                    "role": "shafana_order",
                    "recipient": "Raja Mohamed",
                    "address": "8 Puduthurai Main Road, Karaikal 609602",
                    "arriving_by": "",
                    "source_file": "Manual Entry"
                })
                update_shared_shafana_store(shared_sf)
                st.session_state.statements_data["Shafana_Cashback"] = unlock_statements.build_shafana_statement_from_ledger(get_shared_shafana_store())
                st.rerun()

# ==============================================================================
# VIEW 4: EXPENSE CALCULATOR & UPI RECEIPT TRACKER (SAMSUNG PAY + PRINTED BILL)
# ==============================================================================
elif st.session_state.active_nav == "expenses":
    def _build_expense_sheet_row(e_obj):
        eid = e_obj.get("id", "")
        pay_img = (
            e_obj.get("full_b64")
            or st.session_state.get("full_receipt_images", {}).get(eid)
            or e_obj.get("thumb_b64", "")
        )
        bill_img = (
            e_obj.get("bill_full_b64")
            or st.session_state.get("full_printed_bills", {}).get(eid)
            or e_obj.get("bill_thumb_b64", "")
        )
        return {
            "month": e_obj.get("date_time", ""),
            "bank": f"{e_obj.get('app_name', 'UPI')} ({e_obj.get('category', 'Expense')})",
            "loan_id": e_obj.get("transaction_id") or eid,
            "friend_name": e_obj.get("paid_to", ""),
            "notes": e_obj.get("notes", "UPI"),
            "amount": f"₹{float(e_obj.get('amount', 0)):,.2f}",
            "amount_num": float(e_obj.get("amount", 0)),
            "remaining": e_obj.get("payee_upi") or "-",
            "status": "Paid Expense",
            "source_file": e_obj.get("source_file", "receipt.png"),
            "thumb_b64": pay_img,
            "bill_source_file": e_obj.get("bill_source_file", ""),
            "bill_b64": bill_img
        }

    # Dual Upload Panel: Upload Transaction Screenshot (Samsung Pay / UPI) + Optional Printed Bill Together
    up_c1, up_c2 = st.columns(2)
    with up_c1:
        exp_up_files = st.file_uploader(
            "📱 1. Transaction Screenshot (Samsung Pay / GPay / PhonePe) — Auto-Parses Amount, Date & Time, Paid To & Notes",
            type=["png", "jpg", "jpeg", "webp"],
            accept_multiple_files=True,
            key="dedicated_expense_uploader"
        )
    with up_c2:
        paired_bill_file = st.file_uploader(
            "🧾 2. Printed Bill / Paper Receipt Photo (Auto Drive-Scanned Lossless PNG)",
            type=["png", "jpg", "jpeg", "webp"],
            accept_multiple_files=False,
            key="paired_printed_bill_uploader"
        )
        scan_bill_mode = st.toggle(
            "✨ Auto-Scan Printed Bill (Google Drive Scan Look: White Paper, Shadow Removal & Auto-Crop)",
            value=True,
            key="tog_drive_scan_bill"
        )

    if exp_up_files:
        exp_ledger_now = get_shared_expenses_store()
        seen_ded = st.session_state.setdefault("processed_ded_exp_hashes", set())
        newly_added_objs = []
        scan_flag = st.session_state.get("tog_drive_scan_bill", True)

        # Smart auto-split: separate UPI app screenshots from printed paper bill camera photos even if dropped together!
        upi_files_list = []
        auto_bill_files = []
        for ef in exp_up_files:
            raw_ef = ef.getvalue()
            if unlock_statements.is_printed_bill_photo(raw_ef, ef.name):
                auto_bill_files.append((ef.name, raw_ef))
            else:
                upi_files_list.append((ef.name, raw_ef))

        if paired_bill_file is not None:
            auto_bill_files.insert(0, (paired_bill_file.name, paired_bill_file.getvalue()))
            st.session_state.setdefault("processed_paired_bill_hashes", set()).add(f"pb_{paired_bill_file.name}_{len(paired_bill_file.getvalue())}")

        # If ONLY printed bill photo(s) were dropped into Box #1, attach to latest existing transaction instead of creating a bogus entry
        if not upi_files_list and auto_bill_files and exp_ledger_now.get("entries"):
            b_name, b_raw = auto_bill_files[0]
            sig_b = f"ded_bill_{b_name}_{len(b_raw)}"
            if sig_b not in seen_ded:
                seen_ded.add(sig_b)
                bf_b64, bt_b64 = unlock_statements.encode_printed_bill_image(apply_scan=scan_flag, img_bytes=b_raw)
                top_e = exp_ledger_now["entries"][0]
                top_e["bill_thumb_b64"] = bt_b64
                top_e["bill_full_b64"] = bf_b64
                top_e["bill_source_file"] = b_name
                st.session_state.setdefault("full_printed_bills", {})[top_e["id"]] = bf_b64
                newly_added_objs.append(top_e)
                st.success(f"🧾 Auto-paired Printed Bill ({b_name}) with {top_e.get('paid_to')} (₹{float(top_e.get('amount', 0)):,.2f})!")

        for idx_ef, (ef_name, raw_ef) in enumerate(upi_files_list):
            sig_ef = f"ded_{ef_name}_{len(raw_ef)}"
            parsed_ef = unlock_statements.parse_expense_screenshot(raw_ef, ef_name)
            if parsed_ef.get("full_b64"):
                st.session_state.setdefault("full_receipt_images", {})[parsed_ef["id"]] = parsed_ef["full_b64"]

            paired_b_name = ""
            if idx_ef < len(auto_bill_files):
                paired_b_name, paired_b_raw = auto_bill_files[idx_ef]
                bf_p, bt_p = unlock_statements.encode_printed_bill_image(apply_scan=scan_flag, img_bytes=paired_b_raw)
                parsed_ef["bill_thumb_b64"] = bt_p
                parsed_ef["bill_full_b64"] = bf_p
                parsed_ef["bill_source_file"] = paired_b_name
                st.session_state.setdefault("full_printed_bills", {})[parsed_ef["id"]] = bf_p

            full_sig = f"{sig_ef}_{paired_b_name}"
            if full_sig not in seen_ded:
                seen_ded.add(full_sig)
                exp_ledger_now["entries"] = [x for x in exp_ledger_now.get("entries", []) if x.get("id") != parsed_ef["id"]]
                exp_ledger_now["entries"].insert(0, parsed_ef)
                newly_added_objs.append(parsed_ef)
            st.success(
                f"✅ Added to View Table ({ef_name}): ₹{parsed_ef['amount']:,.2f} · Paid to: {parsed_ef['paid_to']} · "
                f"Date & Time: {parsed_ef['date_time']} · Notes: {parsed_ef.get('notes', 'UPI')} · "
                f"Txn ID: {parsed_ef.get('transaction_id') or '-'}"
                + (f" · 🧾 Printed Bill Auto-Paired ({paired_b_name})" if paired_b_name else "")
            )
        if newly_added_objs:
            update_shared_expenses_store(exp_ledger_now, commit_msg="Auto-parse UPI screenshot into Expense Table")
            bn_auto = unlock_statements.load_bill_names_web()
            wh_auto = _get_sheets_webhook_url()
            if bn_auto.get("auto_push_expenses_sheets") and wh_auto:
                new_rows = [_build_expense_sheet_row(x) for x in newly_added_objs]
                ok_a, rj_a, msg_a = _post_to_apps_script(wh_auto, {"bills": [], "reimbursements": [], "expenses": new_rows})
                if ok_a and (rj_a.get("expenses_added", 0) > 0 or rj_a.get("expenses_updated", 0) > 0):
                    st.toast("☁️ Auto-pushed lossless receipt(s) to Google Sheets!", icon="☁️")
    elif paired_bill_file is not None:
        raw_pb = paired_bill_file.getvalue()
        sig_pb = f"pb_{paired_bill_file.name}_{len(raw_pb)}"
        seen_pb = st.session_state.setdefault("processed_paired_bill_hashes", set())
        exp_ledger_now = get_shared_expenses_store()
        if sig_pb not in seen_pb and exp_ledger_now.get("entries"):
            seen_pb.add(sig_pb)
            bf_b64, bt_b64 = unlock_statements.encode_printed_bill_image(apply_scan=st.session_state.get('tog_drive_scan_bill', True), img_bytes=raw_pb)
            top_e = exp_ledger_now["entries"][0]
            top_e["bill_thumb_b64"] = bt_b64
            top_e["bill_full_b64"] = bf_b64
            top_e["bill_source_file"] = paired_bill_file.name
            st.session_state.setdefault("full_printed_bills", {})[top_e["id"]] = bf_b64
            update_shared_expenses_store(exp_ledger_now, commit_msg=f"Attach printed bill to {top_e.get('paid_to', 'expense')}")
            st.success(f"🧾 Attached Printed Bill ({paired_bill_file.name}) to latest transaction: {top_e.get('paid_to')} (₹{float(top_e.get('amount', 0)):,.2f})!")
            bn_auto = unlock_statements.load_bill_names_web()
            wh_auto = _get_sheets_webhook_url()
            if bn_auto.get("auto_push_expenses_sheets") and wh_auto:
                ok_a, rj_a, _ = _post_to_apps_script(wh_auto, {"bills": [], "reimbursements": [], "expenses": [_build_expense_sheet_row(top_e)]})
                if ok_a:
                    st.toast("☁️ Synced Printed Bill (Lossless PNG) to Google Sheets!", icon="🧾")

    exp_ledger = get_shared_expenses_store()
    entries_list = exp_ledger.get("entries", [])
    total_spent = sum(float(e.get("amount", 0.0) or 0.0) for e in entries_list)
    cat_totals = {}
    for e in entries_list:
        c = e.get("category", "UPI / Transfer")
        cat_totals[c] = cat_totals.get(c, 0.0) + float(e.get("amount", 0.0) or 0.0)
    top_cat = max(cat_totals.items(), key=lambda kv: kv[1])[0] if cat_totals else "None"

    # Top KPI Strip
    k1, k2, k3 = st.columns(3)
    with k1:
        st.markdown(f"""
        <div style="background: {bg_surface}; border: 1.5px solid {border_subtle}; border-radius: 16px; padding: 16px 18px;">
            <div style="font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: {text_secondary};">Total Calculated Expenses</div>
            <div style="font-size: 26px; font-weight: 800; color: {text_primary}; margin-top: 4px; letter-spacing: -0.02em;">₹{total_spent:,.2f}</div>
            <div style="font-size: 11.5px; color: {text_secondary}; margin-top: 2px;">Across {len(entries_list)} logged transaction(s)</div>
        </div>
        """, unsafe_allow_html=True)
    with k2:
        latest_e = entries_list[0] if entries_list else {}
        st.markdown(f"""
        <div style="background: {bg_surface}; border: 1.5px solid {border_subtle}; border-radius: 16px; padding: 16px 18px;">
            <div style="font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: {text_secondary};">Latest Logged Payment</div>
            <div style="font-size: 18px; font-weight: 800; color: {text_primary}; margin-top: 6px;">{html_lib.escape(str(latest_e.get('paid_to', 'No entries yet')))} · ₹{float(latest_e.get('amount', 0)):,.2f}</div>
            <div style="font-size: 11.5px; color: {text_secondary}; margin-top: 4px;">{html_lib.escape(str(latest_e.get('date_time', '-')))} · Notes: {html_lib.escape(str(latest_e.get('notes', 'UPI')))}</div>
        </div>
        """, unsafe_allow_html=True)
    with k3:
        cat_badges = " · ".join(f"{k}: ₹{v:,.0f}" for k, v in sorted(cat_totals.items(), key=lambda kv: -kv[1])[:3]) or "Upload or add expenses below"
        st.markdown(f"""
        <div style="background: {bg_surface}; border: 1.5px solid {border_subtle}; border-radius: 16px; padding: 16px 18px;">
            <div style="font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: {text_secondary};">Category Breakdown</div>
            <div style="font-size: 17px; font-weight: 800; color: {text_primary}; margin-top: 6px;">Top: {html_lib.escape(top_cat)}</div>
            <div style="font-size: 11.5px; color: {text_secondary}; margin-top: 4px;">{html_lib.escape(cat_badges)}</div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    # Manual Add Money + Optional Printed Bill Form
    with st.expander("➕ Add Manual Cash / Expense Entry (with Optional Printed Bill Photo)", expanded=False):
        ist_now_default = datetime.now(tz=timezone(timedelta(hours=5, minutes=30))).strftime("%d %b %Y, %I:%M %p")
        with st.form("add_manual_expense_form", clear_on_submit=True):
            f_c1, f_c2, f_c3, f_c4, f_c5 = st.columns([1.0, 1.4, 1.2, 1.3, 1.2])
            with f_c1:
                m_amt = st.number_input("Amount (₹)", min_value=0.0, step=10.0, format="%.2f")
            with f_c2:
                m_paid_to = st.text_input("Paid To / Merchant", placeholder="e.g. J Ramesh / Tea / Fuel")
            with f_c3:
                m_notes = st.text_input("Notes", placeholder="e.g. UPI / Snacks / Auto")
            with f_c4:
                m_cat = st.selectbox("Category", ["UPI / Transfer", "Food & Dining", "Groceries", "Fuel & Travel", "Shopping", "Medical", "Utilities & Bills", "Friends / Split"])
            with f_c5:
                m_dt = st.text_input("Date & Time", value=ist_now_default)

            m_bill_pic = st.file_uploader("🧾 Optional Printed Bill Photo (Lossless PNG)", type=["png", "jpg", "jpeg", "webp"], key="manual_form_bill_pic")
            sub_exp = st.form_submit_button("➕ Add Manual Expense to View Table", use_container_width=True)
            if sub_exp:
                if m_amt > 0:
                    bf_m, bt_m, bn_m = "", "", ""
                    if m_bill_pic is not None:
                        bn_m = m_bill_pic.name
                        bf_m, bt_m = unlock_statements.encode_printed_bill_image(apply_scan=st.session_state.get('tog_drive_scan_bill', True), img_bytes=m_bill_pic.getvalue())
                    new_id = f"exp_manual_{int(time.time())}_{int(m_amt)}"
                    if bf_m:
                        st.session_state.setdefault("full_printed_bills", {})[new_id] = bf_m
                    new_item = {
                        "id": new_id,
                        "amount": float(m_amt),
                        "paid_to": m_paid_to.strip() or "Cash / Manual Expense",
                        "category": m_cat,
                        "date_time": m_dt.strip() or ist_now_default,
                        "app_name": "Manual Entry",
                        "payee_upi": "-",
                        "sender_upi": "-",
                        "transaction_id": f"MAN-{int(time.time())}",
                        "notes": m_notes.strip() or "Manual",
                        "source_file": "Manual Entry",
                        "thumb_b64": "",
                        "bill_source_file": bn_m,
                        "bill_thumb_b64": bt_m
                    }
                    exp_ledger.setdefault("entries", []).insert(0, new_item)
                    update_shared_expenses_store(exp_ledger, commit_msg=f"Add manual expense ₹{m_amt:.2f}")
                    st.success(f"Added ₹{m_amt:,.2f} ({new_item['paid_to']}) · Notes: {new_item['notes']} at {new_item['date_time']}")
                    st.rerun()
                else:
                    st.warning("Please enter an Amount (₹) greater than 0.")

    # Quick Toggle Bar for Apps Script Mobile Sync & Auto-Push
    bn_exp_tog = unlock_statements.load_bill_names_web()
    tg_c1, tg_c2 = st.columns(2)
    with tg_c1:
        cur_mob_sync = bool(bn_exp_tog.get("sync_sheets_url_mobile", True))
        new_mob_sync = st.toggle(
            "📱 Sync Apps Script URL with Mobile",
            value=cur_mob_sync,
            key="exp_tab_tog_mob_sync"
        )
        if new_mob_sync != cur_mob_sync:
            bn_exp_tog["sync_sheets_url_mobile"] = new_mob_sync
            if new_mob_sync and not bn_exp_tog.get("sheets_webhook_url"):
                bn_exp_tog["sheets_webhook_url"] = _get_sheets_webhook_url()
            elif not new_mob_sync:
                bn_exp_tog["sheets_webhook_url"] = ""
            unlock_statements.save_bill_names_web(bn_exp_tog)
            sync_bill_names_to_github(bn_exp_tog, commit_msg="Toggle Apps Script mobile sync")
            st.rerun()
    with tg_c2:
        cur_auto_sh = bool(bn_exp_tog.get("auto_push_expenses_sheets", False))
        new_auto_sh = st.toggle(
            "☁️ Auto-Push Screenshots to Google Sheets",
            value=cur_auto_sh,
            key="exp_tab_tog_auto_push"
        )
        if new_auto_sh != cur_auto_sh:
            bn_exp_tog["auto_push_expenses_sheets"] = new_auto_sh
            unlock_statements.save_bill_names_web(bn_exp_tog)
            sync_bill_names_to_github(bn_exp_tog, commit_msg="Toggle auto-push expenses to Google Sheets")
            st.rerun()

    # Export as Sheet (.CSV for Excel / Google Sheets) & Cloud Push Bar
    ex_col1, ex_col2, ex_col3 = st.columns([1.6, 1.6, 1])
    with ex_col1:
        import csv
        csv_buf = io.StringIO()
        csv_buf.write("\ufeff")  # UTF-8 BOM for Excel compatibility
        writer = csv.writer(csv_buf)
        writer.writerow(["Date & Time", "Paid To / Merchant", "Amount (INR)", "Notes", "Category", "Payment App", "Payee UPI / Bank", "Sender UPI", "Transaction ID", "Payment Screenshot", "Printed Bill"])
        for e in entries_list:
            writer.writerow([
                e.get("date_time", ""),
                e.get("paid_to", ""),
                f"{float(e.get('amount', 0)):.2f}",
                e.get("notes", ""),
                e.get("category", ""),
                e.get("app_name", ""),
                e.get("payee_upi", ""),
                e.get("sender_upi", ""),
                e.get("transaction_id", ""),
                e.get("source_file", ""),
                e.get("bill_source_file", "")
            ])
        writer.writerow([])
        writer.writerow(["TOTAL", "", f"{total_spent:.2f}", "", "", "", "", "", "", "", ""])
        st.download_button(
            label=f"📊 Export Expense Sheet (.CSV / Excel) — ₹{total_spent:,.2f}",
            data=csv_buf.getvalue().encode("utf-8"),
            file_name=f"SmartBills_Expenses_{datetime.now().strftime('%Y%m%d')}.csv",
            mime="text/csv",
            use_container_width=True,
            key="dl_expenses_csv_sheet"
        )
    with ex_col2:
        if st.button("☁️ Push Expenses to Google Sheets", use_container_width=True, type="primary", key="push_expenses_gsheet"):
            webhook_url = _get_sheets_webhook_url()
            if not webhook_url:
                st.warning("Add your Google Sheets Web App URL in the Vault tab first.")
            elif not entries_list:
                st.warning("No expense entries to push yet — upload a screenshot or add an expense first.")
            else:
                exp_rows = [_build_expense_sheet_row(e) for e in entries_list]
                ok_sh, rj_sh, msg_sh = _post_to_apps_script(webhook_url, {"bills": [], "reimbursements": [], "expenses": exp_rows})
                if ok_sh:
                    added_cnt = rj_sh.get("expenses_added", 0)
                    updated_cnt = rj_sh.get("expenses_updated", 0)
                    skipped_cnt = rj_sh.get("expenses_skipped", 0)
                    if added_cnt > 0 or updated_cnt > 0 or skipped_cnt > 0:
                        parts_msg = []
                        if added_cnt: parts_msg.append(f"{added_cnt} new added")
                        if updated_cnt: parts_msg.append(f"{updated_cnt} updated with Printed Bill")
                        if skipped_cnt: parts_msg.append(f"{skipped_cnt} duplicate(s) skipped")
                        st.success(f"✅ Verified! Synced Original Lossless PNG receipts to 'Expenses & Receipts' ({', '.join(parts_msg)}).")
                    else:
                        st.warning(
                            f"⚠️ Apps Script responded OK, but 'expenses_added' was 0. Raw response: `{msg_sh[:220]}` — "
                            "Check that you replaced Code.gs with v6, clicked Deploy → Manage deployments → Edit → New version, and pasted the exact /exec URL in Vault."
                        )
                else:
                    st.error(f"⚠️ Google Sheets push failed: {msg_sh}")
    with ex_col3:
        if entries_list and st.button("🗑️ Clear All Expenses", use_container_width=True, type="secondary", key="clr_all_expenses"):
            exp_ledger["entries"] = []
            update_shared_expenses_store(exp_ledger, commit_msg="Clear expenses ledger")
            st.rerun()

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    # Live Structured HTML View Table ("📋 Expense Calculator View Table") with BOTH Pay Pic & Printed Bill Pic
    if entries_list:
        th_bg = "#1e293b" if is_dark else "#f1f5f9"
        tr_alt = "rgba(30, 41, 59, 0.45)" if is_dark else "#f8fafc"
        rows_html = []
        for idx_r, e in enumerate(entries_list, 1):
            r_bg = tr_alt if idx_r % 2 == 0 else "transparent"
            p_img = (
                f"<img src='{e['thumb_b64']}' style='width:32px;height:52px;object-fit:cover;border-radius:6px;border:1px solid {border_subtle};vertical-align:middle;'/>"
                if e.get("thumb_b64") else "—"
            )
            b_img = (
                f"<img src='{e['bill_thumb_b64']}' style='width:32px;height:52px;object-fit:cover;border-radius:6px;border:1px solid #10b981;vertical-align:middle;'/>"
                if e.get("bill_thumb_b64") else "<span style='font-size:11px;color:#64748b;'>—</span>"
            )
            rows_html.append(
                f"<tr style='background:{r_bg};border-bottom:1px solid {border_subtle};'>"
                f"<td style='padding:10px 10px;font-weight:700;color:{text_secondary};'>{idx_r}</td>"
                f"<td style='padding:6px 8px;'>{p_img}</td>"
                f"<td style='padding:6px 8px;'>{b_img}</td>"
                f"<td style='padding:10px 10px;font-weight:700;color:{text_primary};white-space:nowrap;'>{html_lib.escape(str(e.get('date_time', '-')))}</td>"
                f"<td style='padding:10px 10px;font-weight:800;color:{text_primary};'>{html_lib.escape(str(e.get('paid_to', '-')))}</td>"
                f"<td style='padding:10px 10px;font-weight:700;color:#6366f1;'>{html_lib.escape(str(e.get('notes', 'UPI')))}</td>"
                f"<td style='padding:10px 10px;font-size:12px;color:{text_secondary};'>{html_lib.escape(str(e.get('category', 'UPI')))}</td>"
                f"<td style='padding:10px 10px;font-size:12px;color:{text_secondary};'>{html_lib.escape(str(e.get('app_name', '-')))}<br/><span style='font-family:monospace;font-size:11px;'>{html_lib.escape(str(e.get('payee_upi', '')))}</span></td>"
                f"<td style='padding:10px 10px;font-family:monospace;font-size:12px;color:{text_secondary};'>{html_lib.escape(str(e.get('transaction_id', '-')))}</td>"
                f"<td style='padding:10px 12px;font-weight:800;font-size:14.5px;color:{text_primary};text-align:right;white-space:nowrap;'>₹{float(e.get('amount', 0)):,.2f}</td>"
                f"</tr>"
            )
        table_html = f"""
        <div style="background:{bg_surface};border:1.5px solid {border_subtle};border-radius:16px;overflow:hidden;margin-bottom:14px;">
            <div style="padding:12px 16px;background:{th_bg};border-bottom:1px solid {border_subtle};display:flex;justify-content:space-between;align-items:center;">
                <span style="font-size:13px;font-weight:800;color:{text_primary};letter-spacing:-0.01em;">📋 Expense Calculator View Table ({len(entries_list)} Entries)</span>
                <span style="font-size:13px;font-weight:800;color:#6366f1;">Total: ₹{total_spent:,.2f}</span>
            </div>
            <div style="overflow-x:auto;">
                <table style="width:100%;border-collapse:collapse;font-size:12.5px;text-align:left;">
                    <thead>
                        <tr style="background:{th_bg};color:{text_secondary};font-size:11px;font-weight:800;text-transform:uppercase;letter-spacing:0.04em;border-bottom:1px solid {border_subtle};">
                            <th style="padding:10px 10px;">#</th>
                            <th style="padding:10px 8px;">Pay Pic</th>
                            <th style="padding:10px 8px;">Bill Pic</th>
                            <th style="padding:10px 10px;">Date &amp; Time</th>
                            <th style="padding:10px 10px;">Paid To</th>
                            <th style="padding:10px 10px;">Notes</th>
                            <th style="padding:10px 10px;">Category</th>
                            <th style="padding:10px 10px;">App &amp; Payee UPI</th>
                            <th style="padding:10px 10px;">Transaction ID</th>
                            <th style="padding:10px 12px;text-align:right;">Amount (₹)</th>
                        </tr>
                    </thead>
                    <tbody>
                        {''.join(rows_html)}
                    </tbody>
                    <tfoot>
                        <tr style="background:{th_bg};border-top:2px solid {border_subtle};font-weight:800;color:{text_primary};">
                            <td colspan="9" style="padding:12px 14px;text-align:right;font-size:13px;text-transform:uppercase;letter-spacing:0.04em;">Grand Total Expenses</td>
                            <td style="padding:12px 14px;text-align:right;font-size:16px;color:#6366f1;">₹{total_spent:,.2f}</td>
                        </tr>
                    </tfoot>
                </table>
            </div>
        </div>
        """
        st.markdown(table_html, unsafe_allow_html=True)

    # Render Expense Cards with BOTH Payment Screenshot + Printed Bill Proof, Full Viewer & Inline Attach Bill
    for idx_e, e in enumerate(entries_list):
        eid = e.get("id", f"idx_{idx_e}")
        c_row1, c_row2 = st.columns([5.2, 0.8])
        with c_row1:
            thumbs_html = ""
            if e.get("thumb_b64"):
                thumbs_html += (
                    f"<div style='text-align:center;flex-shrink:0;'>"
                    f"<img src='{e['thumb_b64']}' style='width:56px;height:92px;object-fit:cover;border-radius:10px;border:1.5px solid {border_subtle};' alt='payment'/>"
                    f"<div style='font-size:9px;font-weight:700;color:{text_secondary};margin-top:2px;'>PAY</div></div>"
                )
            if e.get("bill_thumb_b64"):
                thumbs_html += (
                    f"<div style='text-align:center;flex-shrink:0;'>"
                    f"<img src='{e['bill_thumb_b64']}' style='width:56px;height:92px;object-fit:cover;border-radius:10px;border:1.5px solid #10b981;' alt='bill'/>"
                    f"<div style='font-size:9px;font-weight:700;color:#10b981;margin-top:2px;'>BILL</div></div>"
                )
            upi_meta = " · ".join(x for x in [e.get("app_name"), e.get("payee_upi"), f"From: {e['sender_upi']}" if e.get("sender_upi") else "", f"Txn: {e['transaction_id']}" if e.get("transaction_id") else ""] if x)
            bill_badge = (
                f"<span style='font-size:10.5px;font-weight:700;padding:2px 9px;border-radius:999px;background:rgba(16,185,129,0.16);color:#10b981;border:1px solid rgba(16,185,129,0.35);'>🧾 Printed Bill Attached</span>"
                if e.get("bill_thumb_b64") else ""
            )
            card_html = (
                f"<div style='background:{bg_surface};border:1.5px solid {border_subtle};border-radius:16px;padding:14px 18px;margin-bottom:6px;display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap;'>"
                f"<div style='display:flex;align-items:center;gap:12px;min-width:240px;flex:1;'>"
                f"{thumbs_html}"
                f"<div>"
                f"<div style='display:flex;align-items:center;gap:8px;flex-wrap:wrap;'>"
                f"<span style='font-size:15.5px;font-weight:800;color:{text_primary};'>{html_lib.escape(str(e.get('paid_to', 'Expense')))}</span>"
                f"<span style='font-size:10.5px;font-weight:700;padding:2px 9px;border-radius:999px;background:rgba(99,102,241,0.14);color:#6366f1;border:1px solid rgba(99,102,241,0.3);'>{html_lib.escape(str(e.get('category', 'UPI')))}</span>"
                f"<span style='font-size:11px;font-weight:700;padding:2px 9px;border-radius:999px;background:rgba(16,185,129,0.14);color:#10b981;border:1px solid rgba(16,185,129,0.3);'>📝 Notes: {html_lib.escape(str(e.get('notes', 'UPI')))}</span>"
                f"{bill_badge}"
                f"</div>"
                f"<div style='font-size:12.5px;font-weight:700;color:{text_secondary};margin-top:4px;'>🕒 {html_lib.escape(str(e.get('date_time', '')))}</div>"
                f"<div style='font-size:11.5px;color:{text_secondary};margin-top:2px;font-family:monospace;'>{html_lib.escape(upi_meta)}</div>"
                f"</div></div>"
                f"<div style='text-align:right;'>"
                f"<div style='font-size:20px;font-weight:800;color:{text_primary};letter-spacing:-0.02em;'>₹{float(e.get('amount', 0)):,.2f}</div>"
                f"<div style='font-size:10.5px;color:{text_secondary};'>{html_lib.escape(str(e.get('source_file', '')))}</div>"
                f"</div></div>"
            )
            st.markdown(card_html, unsafe_allow_html=True)

            # Expandable Full-Resolution Viewer + Inline Attach Printed Bill for this entry
            with st.expander(f"🔍 View Full Images / 🧾 Attach Printed Bill — {e.get('paid_to', 'Expense')} (₹{float(e.get('amount', 0)):,.2f})", expanded=False):
                v_c1, v_c2 = st.columns(2)
                with v_c1:
                    st.caption("📱 Payment Screenshot (Samsung Pay / UPI)")
                    pay_view = st.session_state.get("full_receipt_images", {}).get(eid) or e.get("thumb_b64")
                    if pay_view:
                        st.image(pay_view, use_container_width=True)
                    else:
                        st.info("No payment screenshot attached.")
                with v_c2:
                    st.caption("🧾 Printed Bill / Paper Receipt")
                    bill_view = st.session_state.get("full_printed_bills", {}).get(eid) or e.get("bill_thumb_b64")
                    if bill_view:
                        st.image(bill_view, use_container_width=True)
                    else:
                        st.info("No printed bill attached yet — upload below.")
                    card_bill_up = st.file_uploader(
                        "Attach / Replace Printed Bill (Lossless PNG)",
                        type=["png", "jpg", "jpeg", "webp"],
                        key=f"attach_bill_{eid}_{idx_e}"
                    )
                    if card_bill_up is not None:
                        raw_cb = card_bill_up.getvalue()
                        sig_cb = f"cb_{eid}_{card_bill_up.name}_{len(raw_cb)}"
                        seen_cb = st.session_state.setdefault("processed_card_bill_hashes", set())
                        if sig_cb not in seen_cb:
                            seen_cb.add(sig_cb)
                            bf_c, bt_c = unlock_statements.encode_printed_bill_image(apply_scan=st.session_state.get('tog_drive_scan_bill', True), img_bytes=raw_cb)
                            entries_list[idx_e]["bill_thumb_b64"] = bt_c
                            entries_list[idx_e]["bill_full_b64"] = bf_c
                            entries_list[idx_e]["bill_source_file"] = card_bill_up.name
                            st.session_state.setdefault("full_printed_bills", {})[eid] = bf_c
                            update_shared_expenses_store(exp_ledger, commit_msg=f"Attach printed bill to {e.get('paid_to', '')}")
                            bn_auto = unlock_statements.load_bill_names_web()
                            wh_auto = _get_sheets_webhook_url()
                            if bn_auto.get("auto_push_expenses_sheets") and wh_auto:
                                _post_to_apps_script(wh_auto, {"bills": [], "reimbursements": [], "expenses": [_build_expense_sheet_row(entries_list[idx_e])]})
                            st.rerun()
        with c_row2:
            st.markdown("<div style='height: 22px;'></div>", unsafe_allow_html=True)
            if st.button("Delete", key=f"del_exp_{eid}_{idx_e}", use_container_width=True, type="secondary"):
                exp_ledger["entries"] = [x for i_x, x in enumerate(entries_list) if i_x != idx_e]
                update_shared_expenses_store(exp_ledger, commit_msg=f"Delete expense {e.get('paid_to', '')}")
                st.rerun()

# --- Active Statements Action Bar (When Statements Are Loaded) ---
if st.session_state.active_nav in ("statements", "kayal", "shafana") and st.session_state.statements_data:
    real_stmts = [k for k, s in st.session_state.statements_data.items() if not (s.get("shafana_meta") or {}).get("is_shafana") and not (s.get("kayal_meta") or {}).get("is_kayal")]
    if real_stmts or st.session_state.active_nav == "statements":
        status_cols = st.columns([3.4, 1.2, 0.9, 0.9])
        with status_cols[0]:
            badge_html = " ".join([
                f'<span style="background: {bg_surface}; color: {text_primary}; padding: 4px 11px; border-radius: 8px; font-size: 11.5px; font-weight: 600; border: 1px solid {border_subtle}; margin-right: 6px;">{s.get("bank_name", k)} ({len(s.get("date_groups", {}))})</span>'
                for k, s in st.session_state.statements_data.items()
            ])
            st.markdown(f"<div style='margin: 6px 0 10px 0; display: flex; align-items: center; flex-wrap: wrap; gap: 6px;'><span style='font-size: 11px; font-weight: 700; color: {text_secondary}; text-transform: uppercase; letter-spacing: 0.05em;'>Loaded:</span> {badge_html}</div>", unsafe_allow_html=True)
        with status_cols[1]:
            if st.button("Push to Sheets", use_container_width=True, type="primary", help="Sync loaded bills & friend EMIs to Google Sheets"):
                webhook_url = _get_sheets_webhook_url()
                if not webhook_url:
                    st.warning("Configure your Google Sheets Web App URL in the Vault & Settings tab first.")
                else:
                    import urllib.request
                    bills, reimbursements = [], []
                    seen_loan_ids = set()
                    for k_st, rdata in st.session_state.statements_data.items():
                        if (rdata.get("shafana_meta") or {}).get("is_shafana") or (rdata.get("kayal_meta") or {}).get("is_kayal"):
                            continue
                        emis = rdata.get("ongoing_emis", [])
                        bills.append({
                            "month": rdata.get("statement_month", ""),
                            "bank": rdata.get("bank_short", ""),
                            "total_due": rdata.get("total_due", ""),
                            "due_date": rdata.get("due_date", ""),
                            "cashback_summary": rdata.get("reward_points", ""),
                            "notes": f"{len(emis)} ongoing EMI(s) tracked"
                        })
                        for emi in emis:
                            lid = str(emi.get("loan_id", ""))
                            if lid:
                                seen_loan_ids.add(lid)
                            ename = st.session_state.emi_nicknames.get(lid) or emi.get("custom_name") or lid
                            reimbursements.append({
                                "month": rdata.get("statement_month", ""),
                                "bank": rdata.get("bank_short", ""),
                                "loan_id": lid,
                                "friend_name": ename,
                                "amount": emi.get("total_amount", ""),
                                "remaining": emi.get("balance_tenure", "-"),
                                "status": "Pending"
                            })
                    for ep in (unlock_statements.load_bill_names_web().get("emi_plans") or []):
                        lid = str(ep.get("loan_id", ""))
                        if lid and lid not in seen_loan_ids:
                            seen_loan_ids.add(lid)
                            pname = st.session_state.emi_nicknames.get(lid) or ep.get("plan_name") or lid
                            sched = ep.get("schedule") or []
                            start_dt = sched[0].get("date", "Upcoming") if sched else "Upcoming"
                            reimbursements.append({
                                "month": start_dt,
                                "bank": ep.get("bank", "HDFC"),
                                "loan_id": lid,
                                "friend_name": pname,
                                "amount": f"₹{float(ep.get('amount', 0)):,.2f}",
                                "remaining": f"{ep.get('tenure_months', len(sched))} Months",
                                "status": "Saved Plan"
                            })
                    try:
                        req = urllib.request.Request(
                            webhook_url,
                            data=json.dumps({"bills": bills, "reimbursements": reimbursements}).encode("utf-8"),
                            headers={"Content-Type": "application/json", "User-Agent": "SmartBillSegregator/1.0"}
                        )
                        with urllib.request.urlopen(req, timeout=12) as resp:
                            st.success(f"Synced {len(bills)} bill(s) & {len(reimbursements)} EMI(s) to Google Sheets.")
                    except Exception as ex_sh:
                        st.error(f"Google Sheets sync failed: {ex_sh}")
        with status_cols[2]:
            if st.button("Refresh", use_container_width=True):
                st.rerun()
        with status_cols[3]:
            if st.button("Clear", use_container_width=True):
                st.session_state.statements_data = {}
                st.session_state.show_shafana_tracker = False
                st.session_state.show_kayal_roster = False
                st.session_state.active_nav = "statements"
                st.rerun()

# --- Sleek Apple / Fintech Empty-State Showcase (Adaptive Dark & Light Mode) ---
def get_card_shuffle_html(dark_mode=True):
    scapia_orange_b64 = unlock_statements.get_card_b64("card-facia-scapia-orange.png")
    scapia_green_b64 = unlock_statements.get_card_b64("card-facia-scapia-green.png")
    swiggy_b64 = unlock_statements.get_card_b64("card-facia-swiggy.jpg")
    amazon_b64 = unlock_statements.get_card_b64("card-facia-amazon.png")
    sbi_b64 = unlock_statements.get_card_b64("simply-click-card-face.png")

    body_bg = "#090d16" if dark_mode else "#f8fafc"
    card_bg = "#111827" if dark_mode else "#ffffff"
    card_border = "#1e293b" if dark_mode else "#e2e8f0"
    sec_bg = "#0f172a" if dark_mode else "#f8fafc"
    t_prim = "#f8fafc" if dark_mode else "#0f172a"
    t_sec = "#94a3b8" if dark_mode else "#475569"
    pill_bg = "#1e293b" if dark_mode else "#f1f5f9"
    pill_border = "#334155" if dark_mode else "#cbd5e1"
    pill_txt = "#f8fafc" if dark_mode else "#0f172a"
    scheme = "dark" if dark_mode else "light"

    return f"""<!-- theme:{scheme} --><!DOCTYPE html>
<html lang="en" style="color-scheme: {scheme};">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif; }}
    body {{ background: {body_bg}; color: {t_prim}; display: flex; justify-content: center; align-items: flex-start; padding: 4px 2px 12px 2px; overflow-x: hidden; }}
    .showcase-card {{
      width: 100%;
      max-width: 1180px;
      background: {card_bg};
      backdrop-filter: blur(24px) saturate(180%);
      -webkit-backdrop-filter: blur(24px) saturate(180%);
      border: 1px solid {card_border};
      border-radius: 22px;
      padding: 24px 22px;
      text-align: center;
      display: flex;
      flex-direction: column;
      align-items: center;
      margin: 0 auto;
    }}
    .headline-pill {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 5px 13px;
      border-radius: 9999px;
      background: {pill_bg};
      border: 1px solid {pill_border};
      color: {pill_txt};
      font-size: 10.5px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      margin-bottom: 10px;
    }}
    .title {{
      font-size: 19px;
      font-weight: 700;
      color: {t_prim};
      letter-spacing: -0.025em;
      margin-bottom: 5px;
    }}
    .subtitle {{
      font-size: 12.5px;
      color: {t_sec};
      max-width: 640px;
      line-height: 1.5;
      margin-bottom: 18px;
      font-weight: 400;
    }}
    .dual-grid {{
      display: grid;
      grid-template-columns: 1fr 1.25fr;
      gap: 16px;
      width: 100%;
      align-items: stretch;
      margin-bottom: 14px;
    }}
    .deck-section {{
      background: {sec_bg};
      border: 1px solid {card_border};
      border-radius: 18px;
      padding: 16px 14px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: space-between;
    }}
    .section-header-pill {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 12px;
      border-radius: 9999px;
      font-size: 10.5px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      background: {pill_bg};
      border: 1px solid {pill_border};
      color: {pill_txt};
      margin-bottom: 8px;
    }}
    .travel-stage {{
      perspective: 1200px;
      width: 100%;
      max-width: 240px;
      height: 250px;
      position: relative;
      display: flex;
      justify-content: center;
      align-items: center;
      cursor: pointer;
    }}
    .card-p {{
      width: 156px;
      height: 244px;
      border-radius: 14px;
      position: absolute;
      box-shadow: 0 18px 36px -10px rgba(0, 0, 0, 0.35);
      background-size: cover !important;
      background-position: center !important;
    }}
    #card-p1 {{ background-image: url('{scapia_orange_b64}'); animation: shufflePortOrange 6s cubic-bezier(0.34, 1.25, 0.64, 1) infinite; }}
    #card-p2 {{ background-image: url('{scapia_green_b64}'); animation: shufflePortGreen 6s cubic-bezier(0.34, 1.25, 0.64, 1) infinite; }}
    @keyframes shufflePortOrange {{
      0%, 42% {{ transform: translate3d(-6px, 0, 32px) scale(1); z-index: 25; opacity: 1; }}
      50%, 92% {{ transform: translate3d(24px, -8px, -32px) scale(0.92) rotate(4deg); z-index: 10; opacity: 0.82; }}
      100% {{ transform: translate3d(-6px, 0, 32px) scale(1); z-index: 25; opacity: 1; }}
    }}
    @keyframes shufflePortGreen {{
      0%, 42% {{ transform: translate3d(24px, -8px, -32px) scale(0.92) rotate(4deg); z-index: 10; opacity: 0.82; }}
      50%, 92% {{ transform: translate3d(-6px, 0, 32px) scale(1); z-index: 25; opacity: 1; }}
      100% {{ transform: translate3d(24px, -8px, -32px) scale(0.92) rotate(4deg); z-index: 10; opacity: 0.82; }}
    }}
    .rewards-stage {{
      perspective: 1200px;
      width: 100%;
      max-width: 310px;
      height: 250px;
      position: relative;
      display: flex;
      justify-content: center;
      align-items: center;
      cursor: pointer;
    }}
    .card-l {{
      width: 245px;
      height: 154px;
      border-radius: 13px;
      position: absolute;
      box-shadow: 0 18px 36px -10px rgba(0, 0, 0, 0.32);
      background-size: cover !important;
      background-position: center !important;
    }}
    #card-l1 {{ background-image: url('{swiggy_b64}'); animation: shuffleLand1 9s cubic-bezier(0.34, 1.25, 0.64, 1) infinite; }}
    #card-l2 {{ background-image: url('{amazon_b64}'); animation: shuffleLand2 9s cubic-bezier(0.34, 1.25, 0.64, 1) infinite; }}
    #card-l3 {{ background-image: url('{sbi_b64}'); animation: shuffleLand3 9s cubic-bezier(0.34, 1.25, 0.64, 1) infinite; }}
    @keyframes shuffleLand1 {{
      0%, 28% {{ transform: translate3d(0, 4px, 35px) scale(1); z-index: 30; opacity: 1; }}
      33%, 61% {{ transform: translate3d(28px, -10px, 0px) scale(0.92) rotate(4deg); z-index: 20; opacity: 0.86; }}
      66%, 95% {{ transform: translate3d(-26px, -14px, -35px) scale(0.85) rotate(-5deg); z-index: 10; opacity: 0.7; }}
      100% {{ transform: translate3d(0, 4px, 35px) scale(1); z-index: 30; opacity: 1; }}
    }}
    @keyframes shuffleLand2 {{
      0%, 28% {{ transform: translate3d(28px, -10px, 0px) scale(0.92) rotate(4deg); z-index: 20; opacity: 0.86; }}
      33%, 61% {{ transform: translate3d(-26px, -14px, -35px) scale(0.85) rotate(-5deg); z-index: 10; opacity: 0.7; }}
      66%, 95% {{ transform: translate3d(0, 4px, 35px) scale(1); z-index: 30; opacity: 1; }}
      100% {{ transform: translate3d(28px, -10px, 0px) scale(0.92) rotate(4deg); z-index: 20; opacity: 0.86; }}
    }}
    @keyframes shuffleLand3 {{
      0%, 28% {{ transform: translate3d(-26px, -14px, -35px) scale(0.85) rotate(-5deg); z-index: 10; opacity: 0.7; }}
      33%, 61% {{ transform: translate3d(0, 4px, 35px) scale(1); z-index: 30; opacity: 1; }}
      66%, 95% {{ transform: translate3d(28px, -10px, 0px) scale(0.92) rotate(4deg); z-index: 20; opacity: 0.86; }}
      100% {{ transform: translate3d(-26px, -14px, -35px) scale(0.85) rotate(-5deg); z-index: 10; opacity: 0.7; }}
    }}
    .mini-badges {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 6px; margin-top: 8px; }}
    .mini-badge {{
      font-size: 10.5px;
      font-weight: 600;
      padding: 4px 10px;
      border-radius: 8px;
      background: {pill_bg};
      border: 1px solid {pill_border};
      color: {pill_txt};
    }}
    .security-note {{
      font-size: 11.5px;
      font-weight: 500;
      color: {t_sec};
      padding: 8px 16px;
      border-radius: 9999px;
      background: {sec_bg};
      border: 1px solid {card_border};
      margin-top: 4px;
    }}
    @media (max-width: 859px) {{
      .showcase-card {{ padding: 16px 12px 18px 12px; }}
      .dual-grid {{ display: flex; flex-direction: column; gap: 12px; margin-bottom: 10px; }}
      .deck-section {{ padding: 12px 10px; }}
      .travel-stage {{ height: 205px; }}
      .card-p {{ width: 130px; height: 200px; }}
      .rewards-stage {{ height: 155px; }}
      .card-l {{ width: 205px; height: 128px; }}
    }}
  </style>
</head>
<body>
  <div class="showcase-card" id="main-showcase-card">
    <div class="headline-pill">Supported Instruments</div>
    <h2 class="title">Ready for Statement Decryption &amp; EMI Audit</h2>
    <p class="subtitle">
      Drop your <b>Axis Bank Scapia</b>, <b>HDFC Swiggy</b>, <b>ICICI Amazon Pay</b>, <b>SBI SimplyCLICK</b>, <b>SmartEMI Schedule</b>, or <b>Duty Roster</b> above to segregate installments and track date-wise payments.
    </p>
    <div class="dual-grid">
      <div class="deck-section">
        <span class="section-header-pill">Axis Bank Scapia</span>
        <div class="travel-stage">
          <div id="card-p1" class="card-p"></div>
          <div id="card-p2" class="card-p"></div>
        </div>
        <div class="mini-badges">
          <span class="mini-badge">Scapia Mastercard</span>
          <span class="mini-badge">Scapia RuPay</span>
        </div>
      </div>
      <div class="deck-section">
        <span class="section-header-pill">Cashback &amp; Rewards</span>
        <div class="rewards-stage">
          <div id="card-l1" class="card-l"></div>
          <div id="card-l2" class="card-l"></div>
          <div id="card-l3" class="card-l"></div>
        </div>
        <div class="mini-badges">
          <span class="mini-badge">Swiggy HDFC</span>
          <span class="mini-badge">Amazon Pay ICICI</span>
          <span class="mini-badge">SBI SimplyCLICK</span>
        </div>
      </div>
    </div>
    <div class="security-note">
      🔒 Zero-Disk Architecture · Statements are decrypted strictly in volatile RAM and never stored on server storage.
    </div>

  </div>
  <script>
    function syncShowcaseHeight() {{
      const card = document.getElementById('main-showcase-card');
      if (!card) return;
      const h = Math.ceil(card.getBoundingClientRect().height) + 28;
      try {{
        if (window.frameElement) {{
          window.frameElement.style.height = h + 'px';
          window.frameElement.height = String(h);
        }}
      }} catch (e) {{}}
    }}
    window.addEventListener('load', syncShowcaseHeight);
    window.addEventListener('resize', syncShowcaseHeight);
    setTimeout(syncShowcaseHeight, 100);
    setTimeout(syncShowcaseHeight, 400);
  </script>
</body>
</html>"""


# --- In-Bills AI Assistant (100% Free Local Math + Free-Tier Gemini Flash) ---
if st.session_state.active_nav == "statements":
    _bills_bds = _get_all_bills_breakdowns(prefer_live_only=True)
    if _bills_bds:
        _is_live_loaded = any(b["is_live"] for b in _bills_bds)
        _tot_due_sum = sum(b["total_due"] for b in _bills_bds)
        _tot_friends_sum = sum(b["friends_emis_total"] for b in _bills_bds)
        _tot_your_share = sum(b["payable_excl_friends"] for b in _bills_bds)
        _tot_excl_all = sum(b["payable_excl_all_emis"] for b in _bills_bds)
        _first_friend = next((e["name"].split()[0] for b in _bills_bds for e in b["emis"] if not e["is_own"]), "Naveen")
        _exp_title = (
            f"✨ Ask Bills AI (100% Free) — Your Share: ₹{_tot_your_share:,.2f} (Bill ₹{_tot_due_sum:,.2f} − Borrowers ₹{_tot_friends_sum:,.2f})"
            if _tot_due_sum > 0 else "✨ Ask Bills AI (100% Free — No Paid API)"
        )
        with st.expander(_exp_title, expanded=_is_live_loaded):
            st.markdown(
                f"<div style='display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px;margin-bottom:12px;'>"
                f"<div style='background:{bg_surface};border:1px solid {border_subtle};border-radius:12px;padding:10px 12px;'>"
                f"<div style='font-size:10.5px;font-weight:700;color:{text_secondary};text-transform:uppercase;'>Whole Statement Due</div>"
                f"<div style='font-size:17px;font-weight:800;color:{text_primary};margin-top:2px;'>₹{_tot_due_sum:,.2f}</div></div>"
                f"<div style='background:{bg_surface};border:1px solid {border_subtle};border-radius:12px;padding:10px 12px;'>"
                f"<div style='font-size:10.5px;font-weight:700;color:{text_secondary};text-transform:uppercase;'>Borrowers&#39; EMIs</div>"
                f"<div style='font-size:17px;font-weight:800;color:#f59e0b;margin-top:2px;'>−₹{_tot_friends_sum:,.2f}</div></div>"
                f"<div style='background:rgba(16,185,129,0.12);border:1.5px solid rgba(16,185,129,0.45);border-radius:12px;padding:10px 12px;'>"
                f"<div style='font-size:10.5px;font-weight:700;color:#10b981;text-transform:uppercase;'>Your Share to Pay</div>"
                f"<div style='font-size:17px;font-weight:800;color:#10b981;margin-top:2px;'>₹{_tot_your_share:,.2f}</div></div>"
                f"<div style='background:{bg_surface};border:1px solid {border_subtle};border-radius:12px;padding:10px 12px;'>"
                f"<div style='font-size:10.5px;font-weight:700;color:{text_secondary};text-transform:uppercase;'>Apart from All EMIs</div>"
                f"<div style='font-size:17px;font-weight:800;color:#6366f1;margin-top:2px;'>₹{_tot_excl_all:,.2f}</div></div>"
                f"</div>",
                unsafe_allow_html=True,
            )

            bq_cols = st.columns(4)
            _bills_quick_q = None
            if bq_cols[0].button(f"Minus {_first_friend} & borrowers", use_container_width=True, key="bai_q1"):
                _bills_quick_q = f"Apart from {_first_friend} and other EMI borrowers, what is the whole amount I have to pay?"
            if bq_cols[1].button("Apart from ALL EMIs", use_container_width=True, key="bai_q2"):
                _bills_quick_q = "Apart from all EMIs, how much do I have to pay?"
            if bq_cols[2].button("Each EMI borrower", use_container_width=True, key="bai_q3"):
                _bills_quick_q = "List each EMI borrower breakdown"
            if bq_cols[3].button("Non-EMI & cashback", use_container_width=True, key="bai_q4"):
                _bills_quick_q = "Show my non-EMI spends and cashback"

            with st.form(key="in_bills_ai_form", clear_on_submit=True):
                bf_c1, bf_c2, bf_c3 = st.columns([4.4, 1.0, 0.9])
                with bf_c1:
                    _bills_typed_q = st.text_input(
                        "Ask about this bill",
                        placeholder=f"e.g. Apart from {_first_friend} & other EMI borrowers, how much do I have to pay?",
                        label_visibility="collapsed",
                        key="in_bills_ai_input",
                    )
                with bf_c2:
                    _bills_ask_btn = st.form_submit_button("Ask AI", use_container_width=True, type="primary")
                with bf_c3:
                    _bills_clr_btn = st.form_submit_button("Clear", use_container_width=True)

            if _bills_clr_btn:
                st.session_state.bills_ai_history = []
                st.rerun()

            _final_bq = _bills_quick_q or (_bills_typed_q.strip() if _bills_ask_btn and _bills_typed_q.strip() else None)
            if _final_bq:
                _ans_txt, _eng_lbl = _ask_bills_ai(_final_bq)
                st.session_state.bills_ai_history.append({"q": _final_bq, "a": _ans_txt, "engine": _eng_lbl})

            for _bmsg in reversed(st.session_state.bills_ai_history[-4:]):
                st.markdown(
                    f"<div style='background:{bg_surface};border:1px solid {border_subtle};border-radius:12px;padding:10px 14px;margin-top:8px;'>"
                    f"<div style='font-size:12px;font-weight:700;color:#6366f1;margin-bottom:4px;'>🙋 {html_lib.escape(_bmsg['q'])} "
                    f"<span style='font-size:10px;font-weight:600;color:#10b981;margin-left:6px;'>· {html_lib.escape(_bmsg['engine'])}</span></div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
                st.markdown(_bmsg["a"])

# --- Render Main View Content ---
if st.session_state.active_nav in ("statements", "kayal", "shafana"):
    if st.session_state.statements_data:
        ordered_items = list(st.session_state.statements_data.items())
        if st.session_state.active_nav == "kayal" or st.session_state.get("active_special_view") == "kayal":
            ordered_items.sort(key=lambda kv: 0 if kv[0] == "Kayal_Duty_Roster" else 1)
        elif st.session_state.active_nav == "shafana" or st.session_state.get("active_special_view") == "shafana":
            ordered_items.sort(key=lambda kv: 0 if kv[0] == "Shafana_Cashback" else 1)
        dashboard_html = unlock_statements.generate_modern_dashboard_html(
            [v for _, v in ordered_items],
            output_dir=".",
            write_to_disk=False,
            github_token=_get_github_token()
        )
        components.html(dashboard_html, height=1450, scrolling=True)
    else:
        components.html(get_card_shuffle_html(dark_mode=is_dark), height=990 if is_dark else 991, scrolling=True)

# --- Friendly Footer ---
st.markdown(f"""
<div style="text-align: center; max-width: 720px; margin: 22px auto 0 auto; padding: 14px 18px 48px 18px; border-top: 1px solid {border_subtle}; color: {text_secondary}; font-size: 13px; font-weight: 600; line-height: 1.55;">
    Made with ❤️ for friends — because splitting EMIs shouldn't ruin friendships (or give you a migraine) 🍕💳
</div>
""", unsafe_allow_html=True)
