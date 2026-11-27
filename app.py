"""
ReviewIQ: Customer review & complaint intelligence (Bangla · English · Banglish)
Made by Sanzida Siddike

কাজ:
1. CSV/Excel upload বা review paste করো
2. AI প্রতিটা review পড়ে: ভাষা, sentiment, কোন সমস্যা (delivery, quality...), কাস্টমার চলে যাবে কিনা
3. Dashboard, Alert, Action plan, Reply draft আর Report (বাংলা / English)
"""
import io
import json
import re
import time
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# ======================= অ্যাপের নাম =======================
APP_NAME = "ReviewIQ"
VERSION = "v4"
MODEL_DEFAULT = "openai/gpt-oss-120b"
BATCH = 20          # একবারে কয়টা review AI কে পাঠাবে
MAX_REVIEWS = 300   # free Groq এর জন্য সর্বোচ্চ

st.set_page_config(page_title=APP_NAME, page_icon="📊", layout="wide")

# ======================= Groq (key থাকে secrets এ, কোডে না) =======================
def get_client():
    try:
        key = st.secrets["GROQ_API_KEY"]
    except Exception:
        return None
    if not key:
        return None
    from groq import Groq
    return Groq(api_key=key)

client = get_client()

@st.cache_data(show_spinner=False)
def pick_model():
    if client is None:
        return MODEL_DEFAULT
    try:
        ids = [m.id for m in client.models.list().data]
    except Exception:
        return MODEL_DEFAULT
    if MODEL_DEFAULT in ids:
        return MODEL_DEFAULT
    best = [m for m in ids if any(x in m for x in ["llama-3.3", "gpt-oss", "qwen", "llama"])
            and not any(x in m for x in ["guard", "whisper", "tts"])]
    return (best or [MODEL_DEFAULT])[0]

MODEL = pick_model()

# ======================= অবস্থা (session state) =======================
for k, v in {"ui": "English", "raw": None, "src": "", "res": None, "plan": None, "replies": {},
             "report": {}, "page": "dash", "biz_name": "", "stage": "landing", "chat": [], "up_id": 0}.items():
    if k not in st.session_state:
        st.session_state[k] = v

# ======================= দুই ভাষার লেখা =======================
T = {
    "tagline": ("বাংলা, English আর Banglish এ লেখা হাজার হাজার review এক মিনিটে বুঝে নিন। সমস্যা, রাগী কাস্টমার আর reply, সব এক জায়গায়।",
                "Understand thousands of Bangla, English and Banglish reviews in a minute. Problems, upset customers and replies in one place."),
    "badge": ("Customer review AI · বাংলা · English · Banglish", "Customer review AI · Bangla · English · Banglish"),
    "start": ("শুরু করুন", "Get started"), "try_sample": ("নমুনা দিয়ে দেখুন", "Try sample data"),
    "h1": ("Review দিন", "Add reviews"), "h1d": ("CSV / Excel ফাইল upload করুন, বা সরাসরি লিখে দিন।", "Upload a CSV / Excel file or paste them."),
    "h2": ("AI বিশ্লেষণ করে", "AI analyzes"), "h2d": ("বাংলা, English, Banglish সব বোঝে। কোনটা ভালো, কোনটা সমস্যা, বের করে।", "Reads Bangla, English and Banglish, finds praise and problems."),
    "h3": ("কী করতে হবে জানুন", "Know what to fix"), "h3d": ("সবচেয়ে বড় সমস্যা, রাগী কাস্টমার আর তৈরি reply।", "Biggest problem, upset customers and ready replies."),
    "example": ("উদাহরণ: AI যেভাবে review পড়ে", "Example: how the AI reads reviews"),
    "risk_pill": ("চলে যেতে পারে", "May leave"),
    "s1": ("Review দিন", "Upload"), "s2": ("বিশ্লেষণ", "Analyze"), "s3": ("ফলাফল", "Results"),
    "up_h": ("আপনার review দিন", "Add your reviews"),
    "up_d": ("ফাইল দিন বা লিখে দিন। কোন ভাষা, AI নিজেই বুঝবে।", "Upload a file or paste text. The AI detects the language itself."),
    "ready": ("{n}টা review তৈরি", "{n} reviews ready"), "adv": ("কলাম আর ব্যবসার নাম (ঐচ্ছিক)", "Columns and business name (optional)"),
    "res_h": ("ফলাফল", "Results"), "main_label": ("সবচেয়ে বড় সমস্যা", "Biggest problem"),
    "main_p": ("অভিযোগের {p}% এ {t} এর কথা আছে।", "{t} is mentioned in {p}% of complaints."),
    "next": ("এখন যা করবেন", "Do this next"), "k_risk_d": ("এখনই উত্তর দিন", "Reply today"),
    "t_over": ("সারাংশ", "Overview"), "t_cust": ("রাগী কাস্টমার", "Upset customers"), "t_chat": ("AI কে জিজ্ঞেস", "Ask AI"),
    "t_rep": ("Report", "Report"), "other_reply": ("অন্য যেকোনো review এর reply", "Reply to any other review"),
    "chat_h": ("আপনার review নিয়ে AI কে প্রশ্ন করুন", "Ask AI about your reviews"),
    "chat_d": ("বাংলা, English বা Banglish এ লিখুন", "Write in Bangla, English or Banglish"),
    "chat_q": (["এই মাসে কী ঠিক করবো?", "Delivery নিয়ে কাস্টমার কী বলছে?", "কাস্টমার কী পছন্দ করছে?"],
               ["What should I fix this month?", "What do customers say about delivery?", "What do customers love?"]),
    "chat_empty": ("উপরের প্রশ্নে ক্লিক করুন, বা নিচে নিজের প্রশ্ন লিখুন।", "Click a question above or type your own below."),
    "chat_ph": ("যেকোনো প্রশ্ন লিখুন...", "Ask anything..."),
    "chat_demo": ("AI chat এর জন্য Groq key লাগবে। এখনকার সারাংশ:", "AI chat needs a Groq key. Current summary:"),
    "all_rev": ("সব review দেখুন", "Browse all reviews"),
    "hero_a": ("কাস্টমারের review পড়ে AI বলে দেয়", "Turn customer reviews into"),
    "hero_b": ("কী ঠিক করতে হবে", "clear next steps"),
    "trust": (["৩ ভাষা বোঝে", "৭ ধরনের সমস্যা ধরে", "১ ক্লিকে reply", "ফ্রি"],
              ["3 languages", "7 problem types", "1-click replies", "Free"]),
    "demo_title": ("ReviewIQ AI বিশ্লেষণ", "ReviewIQ AI analysis"), "live": ("লাইভ", "Live"),
    "how_small": ("কী করে", "Features"), "how_h": ("পড়া থেকে কাজ পর্যন্ত, সব এক জায়গায়", "From reading to action, in one place"),
    "start_small": ("শুরু করুন", "Get started"), "start_h": ("৩ ধাপে আপনার review বিশ্লেষণ", "Analyze your reviews in 3 steps"),
    "split_h": ("কাস্টমারের মনোভাব", "Customer mood"), "split_d": ("সব review এর মধ্যে খুশি, মিশ্র আর অখুশি", "Share of positive, neutral and negative reviews"),
    "f1": ("সব ভাষা বোঝে", "Understands every language"),
    "f1d": ("বাংলা, English আর \"delivery late hoise\" এর মতো Banglish", "Bangla, English and Banglish like \"delivery late hoise\""),
    "f2": ("সমস্যা ভাগ করে", "Finds the real problems"),
    "f2d": ("Delivery, quality, দাম, service: কোনটা কত %", "Delivery, quality, price, service: share of each"),
    "f3": ("কী করতে হবে বলে", "Tells you what to do"),
    "f3d": ("রাগী কাস্টমার alert, action plan আর reply draft", "Angry-customer alerts, action plan and reply drafts"),
    "step1": ("Review দিন", "Add reviews"),
    "step1d": ("CSV / Excel ফাইল, অথবা সরাসরি লিখে দিন (প্রতি লাইনে একটা)", "CSV / Excel file, or paste them (one per line)"),
    "upload": ("ফাইল", "File"), "paste": ("লিখে দিন", "Paste"), "sample": ("নমুনা ডেটা", "Sample data"),
    "paste_ph": ("প্রতি লাইনে একটা review লিখুন...\nDelivery onek late hoise\nকাপড়ের মান খুব ভালো\nGreat service!",
                 "One review per line...\nDelivery onek late hoise\nকাপড়ের মান খুব ভালো\nGreat service!"),
    "use_paste": ("এগুলো ব্যবহার করুন", "Use these"),
    "sample_d": ("একটা Facebook কাপড়ের দোকানের ৫৯টা আসল ধরনের review (বাংলা, English, Banglish)",
                 "59 realistic reviews from a Facebook clothing shop (Bangla, English, Banglish)"),
    "load_sample": ("নমুনা ডেটা চালান", "Load sample data"),
    "step2": ("কলাম মিলিয়ে নিন", "Match the columns"),
    "step2d": ("কোন কলামে review আছে, AI নিজেই খুঁজে নিয়েছে। ভুল হলে বদলে দিন।",
               "ReviewIQ guessed the columns. Change them if needed."),
    "col_text": ("Review কলাম", "Review column"), "col_cust": ("কাস্টমার (ঐচ্ছিক)", "Customer (optional)"),
    "col_date": ("তারিখ (ঐচ্ছিক)", "Date (optional)"), "col_label": ("আসল লেবেল, accuracy মাপার জন্য (ঐচ্ছিক)",
                                                                  "True label, to measure accuracy (optional)"),
    "none": ("নেই", "None"), "biz": ("ব্যবসার নাম (reply তে বসবে)", "Business name (used in replies)"),
    "rows": ("টা review পাওয়া গেছে", "reviews found"),
    "step3": ("বিশ্লেষণ করুন", "Analyze"),
    "analyze": ("বিশ্লেষণ শুরু করুন", "Start analysis"),
    "reading": ("AI review পড়ছে", "AI is reading reviews"),
    "wait": ("Groq এর free limit, একটু অপেক্ষা করা হচ্ছে...", "Groq free limit reached, waiting a moment..."),
    "demo": ("Demo mode: Groq key নেই, তাই সহজ keyword পদ্ধতিতে বিশ্লেষণ হচ্ছে। আসল AI এর জন্য secrets এ GROQ_API_KEY দিন।",
             "Demo mode: no Groq key found, so a simple keyword method is used. Add GROQ_API_KEY in secrets for real AI."),
    "new": ("নতুন বিশ্লেষণ", "New analysis"),
    "p_dash": ("ড্যাশবোর্ড", "Dashboard"), "p_alert": ("Alert", "Alerts"), "p_plan": ("কী করবেন", "Action plan"),
    "p_reply": ("Reply", "Replies"), "p_all": ("সব review", "All reviews"), "p_report": ("Report", "Report"),
    "k_total": ("মোট review", "Total reviews"), "k_pos": ("খুশি", "Positive"), "k_neg": ("অখুশি", "Negative"),
    "k_risk": ("চলে যেতে পারে", "At risk"),
    "top_prob": ("সবচেয়ে বড় সমস্যা", "Top problems"),
    "top_prob_d": ("অখুশি / মিশ্র review এ কোন সমস্যা কতবার এসেছে", "How often each problem appears in complaints"),
    "trend": ("সপ্তাহ অনুযায়ী মতামত", "Sentiment by week"),
    "trend_d": ("প্রতি সপ্তাহে কতগুলো খুশি আর অখুশি review এসেছে", "Positive vs negative reviews each week"),
    "itrend": ("সমস্যা বাড়ছে না কমছে?", "Are problems rising or falling?"),
    "itrend_d": ("প্রধান ৩টা সমস্যা, প্রতি সপ্তাহে কতবার", "Top 3 problems, mentions per week"),
    "langmix": ("ভাষা", "Languages"), "praise": ("কাস্টমার যা পছন্দ করছে", "What customers love"),
    "insight": ("মূল কথা", "Key insight"),
    "rising": ("{t} নিয়ে অভিযোগ শেষের দিকে {x} গুণ বেড়েছে।", "{t} complaints grew {x}x in the recent period."),
    "biggest": ("সবচেয়ে বড় সমস্যা {t}: অভিযোগের {p}% এ এটা আছে।", "Biggest problem is {t}: it appears in {p}% of complaints."),
    "no_neg": ("দারুণ! উল্লেখযোগ্য কোনো অভিযোগ নেই।", "Great! No significant complaints."),
    "alert_h": ("এই কাস্টমাররা রেগে আছে, এখনই উত্তর দিন", "These customers are upset. Reply now"),
    "alert_d": ("চলে যাওয়ার ঝুঁকি বেশি: refund চাইছে, \"আর কিনব না\" বলছে, বা বারবার সমস্যা",
                "High churn risk: asking for refund, saying \"never again\", or repeated problems"),
    "no_alert": ("এখন কোনো রাগী কাস্টমার নেই", "No at-risk customers right now"),
    "write_reply": ("Reply লিখুন", "Write reply"), "copy_hint": ("কপি করতে ডান কোণের বোতাম চাপুন", "Use the copy button at the top right"),
    "plan_h": ("এখন কী ঠিক করতে হবে", "What to fix now"),
    "plan_d": ("সমস্যার সংখ্যা আর কাস্টমারের কথা দেখে AI কাজের তালিকা বানায়", "AI builds a to-do list from the numbers and customer words"),
    "make_plan": ("Action plan তৈরি করুন", "Make action plan"), "remake": ("আবার তৈরি করুন", "Make again"),
    "why": ("কেন", "Why"), "steps": ("কী করবেন", "Steps"), "impact": ("লাভ", "Impact"),
    "prio": ({"high": "জরুরি", "medium": "মাঝারি", "low": "পরে"}, {"high": "High", "medium": "Medium", "low": "Low"}),
    "reply_h": ("Reply draft", "Reply drafts"),
    "reply_d": ("কাস্টমার যে ভাষায় লিখেছে, reply সেই ভাষায় হবে (Banglish হলে Banglish)",
                "Each reply is written in the customer's own language (Banglish gets Banglish)"),
    "pick": ("Review বেছে নিন", "Pick a review"), "only_neg": ("শুধু অখুশি / মিশ্র", "Only negative / neutral"),
    "tone": ("ধরন", "Tone"), "tones": (["বন্ধুসুলভ", "ফরমাল"], ["Friendly", "Formal"]),
    "bulk": ("সব alert কাস্টমারের reply একসাথে", "Replies for all at-risk customers"),
    "bulk_btn": ("সবগুলোর reply লিখুন", "Write all replies"), "dl_replies": ("Reply গুলো ডাউনলোড (CSV)", "Download replies (CSV)"),
    "filter_s": ("Sentiment", "Sentiment"), "filter_i": ("সমস্যা", "Problem"), "filter_l": ("ভাষা", "Language"),
    "search": ("খুঁজুন", "Search"),
    "rep_h": ("ব্যবসার Report", "Business report"),
    "rep_d": ("মালিক / ম্যানেজারের জন্য এক পাতার সারাংশ। বাংলা বা English এ।", "A one-page summary for the owner or manager, in Bangla or English."),
    "rep_lang": ("Report এর ভাষা", "Report language"), "make_rep": ("Report তৈরি করুন", "Make report"),
    "dl_md": ("লেখা (.md)", "Text (.md)"), "dl_xlsx": ("সব ফলাফল Excel এ", "All results as Excel"),
    "acc_h": ("AI কতটা সঠিক?", "How accurate is the AI?"),
    "acc_d": ("আপনার দেওয়া আসল লেবেলের সাথে AI এর উত্তর মিলিয়ে দেখা", "AI answers compared with your true labels"),
    "acc": ("Accuracy", "Accuracy"),
    "err": ("AI তে সমস্যা হয়েছে, keyword পদ্ধতি দিয়ে শেষ করা হলো।", "AI had a problem, finished with the keyword method."),
    "no_col": ("ফাইলে কোনো লেখার কলাম পাওয়া যায়নি।", "No text column found in the file."),
    "limit": ("প্রথম {n}টা review নেওয়া হলো (free limit)।", "Using the first {n} reviews (free limit)."),
    "foot": ("<b>ReviewIQ</b> · Made by Sanzida Siddike", "<b>ReviewIQ</b> · Made by Sanzida Siddike"),
}

def t(k):
    v = T[k]
    return v[1] if st.session_state.ui == "English" else v[0]

def bn_ui():
    return st.session_state.ui != "English"

TOPICS = {   # key: (emoji, বাংলা, English)
    "delivery": ("🚚", "ডেলিভারি", "Delivery"),
    "quality": ("👕", "মান / Quality", "Quality"),
    "price": ("💰", "দাম", "Price"),
    "service": ("💬", "সার্ভিস / ব্যবহার", "Service"),
    "packaging": ("📦", "প্যাকেজিং", "Packaging"),
    "size": ("📏", "সাইজ", "Size / fit"),
    "refund": ("↩️", "রিফান্ড / বদল", "Refund / return"),
    "other": ("•", "অন্যান্য", "Other"),
}
SENT = {"positive": ("😊", "খুশি", "Positive"), "neutral": ("😐", "মিশ্র", "Neutral"),
        "negative": ("😡", "অখুশি", "Negative")}
LANGS = {"bn": ("বাংলা", "Bangla"), "en": ("English", "English"), "banglish": ("Banglish", "Banglish"),
         "mixed": ("মিশ্র", "Mixed")}

def topic_name(k, emoji=True):
    e, b, en = TOPICS.get(k, TOPICS["other"])
    name = b if bn_ui() else en
    return f"{e} {name}" if emoji else name

def sent_name(k):
    e, b, en = SENT.get(k, SENT["neutral"])
    return b if bn_ui() else en

def lang_name(k):
    b, en = LANGS.get(k, LANGS["mixed"])
    return b if bn_ui() else en

# ======================= ডিজাইন (CSS) =======================
# Notion / Linear এর মতো: একটাই মূল রং, বড় পরিষ্কার লেখা, অনেক ফাঁকা জায়গা, gradient নেই।
# সব রং contrast check করা (লেখা সবসময় সহজে পড়া যায়)।
PALETTE = {
    "light": {"page": "#f3f4fb", "card": "#ffffff", "bg2": "#f1f2f8", "txt": "#0f172a", "muted": "#475569",
              "line": "#e1e4ef",
              "bgimg": "radial-gradient(1100px 520px at 15% -8%, rgba(129,140,248,.22), transparent 60%), "
                       "radial-gradient(900px 500px at 95% 0%, rgba(236,72,153,.10), transparent 55%), "
                       "linear-gradient(180deg, #eef0ff 0%, #f6f5ff 40%, #f8fafc 100%)", "grid": "#efeff1", "ac": "#4f46e5", "ac_txt": "#4338ca", "ac_soft": "#eef2ff",
              "red_bg": "#fef2f2", "red_txt": "#b91c1c", "grn_bg": "#f0fdf4", "grn_txt": "#15803d",
              "amb_bg": "#fffbeb", "amb_txt": "#b45309", "shadow": "0 1px 2px rgba(15,23,42,.05), 0 8px 24px -12px rgba(30,27,75,.12)",
              "pos": "#16a34a", "neu": "#a1a1aa", "neg": "#dc2626", "s": ["#257de0", "#f47230", "#00b894"], "bar": "#4f46e5"},
    "dark": {"page": "#090b13", "card": "#121626", "bg2": "#1b2035", "txt": "#f8fafc", "muted": "#b4bccd",
             "line": "rgba(255,255,255,.09)",
             "bgimg": "radial-gradient(1100px 560px at 15% -10%, rgba(79,70,229,.38), transparent 60%), "
                      "radial-gradient(900px 500px at 95% 0%, rgba(147,51,234,.20), transparent 55%), "
                      "linear-gradient(180deg, #0d1226 0%, #0a0d1a 45%, #07080d 100%)", "grid": "#26262b", "ac": "#4f46e5", "ac_txt": "#a5b4fc", "ac_soft": "rgba(99,102,241,.16)",
             "red_bg": "rgba(239,68,68,.14)", "red_txt": "#fca5a5", "grn_bg": "rgba(34,197,94,.14)", "grn_txt": "#86efac",
             "amb_bg": "rgba(245,158,11,.14)", "amb_txt": "#fcd34d", "shadow": "0 8px 24px -12px rgba(0,0,0,.5)",
             "pos": "#22c55e", "neu": "#71717a", "neg": "#f87171", "s": ["#338ced", "#e76624", "#00a888"], "bar": "#818cf8"},
}

def system_dark():
    try:
        return st.context.theme.type == "dark"
    except Exception:
        return False

def is_dark():
    d = st.session_state.get("dark")
    return system_dark() if d is None else d

def toggle_theme():
    st.session_state.dark = not is_dark()

C = PALETTE["dark" if is_dark() else "light"]

css = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Noto+Sans+Bengali:wght@400;500;600;700&display=swap');
html {font-size: 16px;}
.stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea, .stApp button, .stApp h1, .stApp h2, .stApp h3,
[data-testid="stMarkdownContainer"], [data-baseweb="select"] div {font-family: 'Inter', 'Noto Sans Bengali', sans-serif !important;}
.block-container {max-width: 980px; padding-top: 2.2rem; padding-bottom: 4rem;}
.stAppDeployButton, [data-testid="stDecoration"] {display: none;}
@keyframes up {from {opacity: 0; transform: translateY(6px);} to {opacity: 1; transform: none;}}
.hero, .main-card, .how, .preview {animation: up .4s ease-out both;}

/* কার্ড */
[class*="st-key-card"] {background: var(--card) !important; border: 1px solid var(--line) !important; border-radius: 14px !important;
  box-shadow: var(--shadow); padding: 20px 22px !important;}

/* Header */
.brand {display: flex; align-items: center; gap: 9px; font-size: 18px; font-weight: 700; letter-spacing: -.3px;}
.brand .logo {width: 28px; height: 28px; border-radius: 8px; background: var(--ac); display: inline-flex; align-items: center; justify-content: center;}
[data-testid="stButtonGroup"] button {border-radius: 8px !important; min-height: 34px;}
.st-key-theme_btn button {border-radius: 8px !important; min-height: 36px;}

/* Landing */
.hero {text-align: center; padding: 4vh 0 4px;}
.hero .tag {display: inline-block; font-size: 13px; font-weight: 500; padding: 5px 12px; border-radius: 999px; border: 1px solid var(--line);
  background: var(--card); margin-bottom: 22px;}
.hero h1 {font-size: 46px; font-weight: 700; letter-spacing: -1.2px; line-height: 1.15; margin: 0 auto; padding: 0; max-width: 760px;}
.hero h1 .hl {color: var(--ac-txt) !important;}
.hero p {font-size: 18px; line-height: 1.6; margin: 18px auto 30px; max-width: 580px;}
.how {display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin: 56px 0 10px;}
.how div {padding: 20px; border: 1px solid var(--line); border-radius: 14px; background: var(--card);}
.how b {display: block; font-size: 16px; font-weight: 600; margin: 10px 0 4px;}
.how p {font-size: 14.5px; line-height: 1.55; margin: 0;}
.how span {display: inline-flex; width: 28px; height: 28px; border-radius: 8px; align-items: center; justify-content: center;
  font-size: 13.5px; font-weight: 700; background: var(--ac-soft); color: var(--ac-txt) !important;}
.preview {margin: 14px 0 0; border: 1px solid var(--line); border-radius: 14px; background: var(--card); overflow: hidden;}
.preview .row {display: flex; justify-content: space-between; align-items: center; gap: 14px; padding: 14px 18px; border-top: 1px solid var(--line);}
.preview .row:first-child {border-top: none;}
.preview .row q {quotes: none; font-size: 15px;}
.preview .row div {display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; flex: none;}
.label {font-size: 14px; font-weight: 600; margin: 0 0 10px;}

/* ধাপ (stepper) */
.stepper {display: flex; align-items: center; gap: 10px; margin: 18px 0 26px; flex-wrap: wrap;}
.stp {display: flex; align-items: center; gap: 8px; font-size: 14.5px; font-weight: 500;}
.stp span {width: 26px; height: 26px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center;
  font-size: 13px; font-weight: 600; border: 1.5px solid var(--line);}
.stp.on span {background: var(--ac); border-color: var(--ac); color: #fff !important;}
.stp.done span {background: var(--ac-soft); border-color: transparent; color: var(--ac-txt) !important;}
.sep {width: 36px; height: 1.5px; background: var(--line);}
.page-h {font-size: 30px !important; font-weight: 700 !important; letter-spacing: -.6px; margin: 0 0 4px !important; padding: 0 !important;}
.page-d {font-size: 16px; margin: 0 0 18px;}
.sec {font-size: 18px !important; font-weight: 600 !important; margin: 0 0 4px !important; padding: 0 !important;}
.sec-d {font-size: 14.5px; margin: 0 0 12px;}
.ok {font-size: 15px; font-weight: 500; margin: 4px 0 8px;}
.ok b {color: var(--grn-txt) !important;}

/* মূল উত্তর */
.main-card {border: 1px solid var(--line); border-radius: 16px; background: var(--card); padding: 24px 26px; box-shadow: var(--shadow);
  border-left: 4px solid var(--neg);}
.main-card .big {font-size: 34px; font-weight: 700; letter-spacing: -.8px; line-height: 1.2; margin: 10px 0 6px;}
.main-card .big em {font-style: normal; color: var(--neg-txt) !important;}
.main-card p {font-size: 16px; line-height: 1.6; margin: 0;}
.main-card .next {margin-top: 16px; padding-top: 14px; border-top: 1px solid var(--line); font-size: 15.5px;}
.main-card .next b {color: var(--ac-txt) !important;}
.kpi small {font-size: 13.5px; font-weight: 500;}
.kpi b {display: block; font-size: 28px; font-weight: 700; letter-spacing: -.6px; margin-top: 4px;}
.kpi em {font-style: normal; font-size: 13px;}

/* ছোট লেবেল */
.pill {display: inline-flex; align-items: center; gap: 5px; font-size: 12.5px; font-weight: 500; padding: 3px 9px; border-radius: 6px;
  background: var(--bg2); white-space: nowrap;}
.pill.red {background: var(--red-bg); color: var(--red-txt) !important;}
.pill.grn {background: var(--grn-bg); color: var(--grn-txt) !important;}
.pill.amb {background: var(--amb-bg); color: var(--amb-txt) !important;}
.pill.ind {background: var(--ac-soft); color: var(--ac-txt) !important;}
.dot {display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: var(--c);}
.chips {display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px;}

/* মনোভাব bar */
.sbar {display: flex; height: 12px; border-radius: 99px; overflow: hidden; gap: 3px; margin: 6px 0 12px;}
.sbar i {display: block; height: 100%;}
.leg {display: flex; flex-wrap: wrap; gap: 6px 20px; font-size: 14px;}
.leg span {display: inline-flex; align-items: center; gap: 7px;}

/* কাস্টমার কার্ড */
.acard {display: flex; gap: 14px; align-items: flex-start;}
.av {flex: none; width: 40px; height: 40px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center;
  font-weight: 600; font-size: 14.5px; background: var(--ac-soft); color: var(--ac-txt) !important;}
.acard .body {flex: 1; min-width: 0;}
.acard .who {font-size: 15.5px; font-weight: 600;}
.acard .meta {font-size: 13px;}
.acard q {display: block; quotes: none; font-size: 16px; line-height: 1.6; margin: 8px 0 6px;}

/* Action plan */
.plan .head {display: flex; gap: 8px; align-items: center; flex-wrap: wrap;}
.plan b {display: block; font-size: 17px; font-weight: 600; margin: 10px 0 4px;}
.plan p, .plan li {font-size: 15px; line-height: 1.6; margin: 2px 0;}
.plan ul {padding-left: 1.2rem; margin: 6px 0 0;}

/* বোতাম */
.stButton button, .stDownloadButton button {border-radius: 10px !important; font-weight: 500 !important; min-height: 42px;}
.stButton button[kind="primary"] {background: var(--ac) !important; border: 1px solid var(--ac) !important;}
.stButton button[kind="primary"]:hover {filter: brightness(1.08);}
.stButton button[kind="secondary"], .stDownloadButton button {background: var(--card) !important; border: 1px solid var(--line) !important;}
.stButton button[kind="secondary"]:hover, .stDownloadButton button:hover {border-color: var(--ac) !important;}
[data-testid="stTabs"] [role="tablist"] {gap: 22px;}
[data-testid="stTabs"] button[role="tab"] p {font-size: 15.5px !important; font-weight: 500 !important;}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] p {font-weight: 600 !important; color: var(--ac-txt) !important;}
[data-testid="stFileUploaderDropzone"] {border: 1.5px dashed var(--line) !important; border-radius: 12px !important; padding: 26px !important;}
[data-testid="stChatMessage"] {background: transparent !important; padding: 8px 0 !important;}
.st-key-card_report_box h1 {font-size: 24px !important;}
.st-key-card_report_box h2 {font-size: 18px !important; margin-top: 8px;}
.foot {text-align: center; font-size: 13px; margin-top: 56px;}

@media (max-width: 640px) {
  .block-container {padding-left: 1rem; padding-right: 1rem; padding-top: 3.4rem;}
  .hero {padding-top: 3vh;}
  .hero h1 {font-size: 32px; letter-spacing: -.8px;}
  .hero p {font-size: 16px;}
  .how {grid-template-columns: 1fr; margin-top: 36px;}
  .preview .row {flex-direction: column; align-items: flex-start; gap: 8px;}
  .preview .row div {justify-content: flex-start;}
  .page-h {font-size: 25px !important;}
  .main-card {padding: 20px;}
  .main-card .big {font-size: 27px;}
  .sep {width: 14px;}
  .stp {font-size: 13.5px;}
  [class*="st-key-card"] {padding: 16px !important;}
  .st-key-topbar [data-testid="stHorizontalBlock"] {flex-wrap: nowrap !important; gap: 8px;}
  .st-key-topbar [data-testid="stColumn"] {min-width: 0 !important; width: auto !important; flex: 0 1 auto !important;}
  .st-key-topbar [data-testid="stColumn"]:first-child {flex: 1 1 auto !important;}
  .st-key-kpis [data-testid="stHorizontalBlock"] {flex-wrap: wrap !important; gap: 10px;}
  .st-key-kpis [data-testid="stColumn"] {min-width: calc(50% - 5px) !important; width: calc(50% - 5px) !important; flex: 0 0 calc(50% - 5px) !important;}
  [data-testid="stTabs"] [role="tablist"] {gap: 14px;}
  [data-testid="stTabs"] button[role="tab"] p {font-size: 14.5px !important;}
}
"""

def theme_css(c):
    """বাছাই করা রং (আলো / অন্ধকার) পুরো অ্যাপে বসায়, ফোনের dark mode এও ঠিক থাকে"""
    return f"""
:root {{--page: {c['page']}; --card: {c['card']}; --bg2: {c['bg2']}; --line: {c['line']}; --shadow: {c['shadow']};
  --ac: {c['ac']}; --ac-txt: {c['ac_txt']}; --ac-soft: {c['ac_soft']}; --red-bg: {c['red_bg']}; --red-txt: {c['red_txt']};
  --grn-bg: {c['grn_bg']}; --grn-txt: {c['grn_txt']}; --amb-bg: {c['amb_bg']}; --amb-txt: {c['amb_txt']};
  --neg: {c['neg']}; --neg-txt: {c['red_txt']}; --txt: {c['txt']}; --muted: {c['muted']};}}
.stApp {{background: {c['bgimg']} !important; background-attachment: fixed !important; color: {c['txt']} !important;}}
[data-testid="stAppViewContainer"], [data-testid="stHeader"], [data-testid="stMain"] {{background: transparent !important;}}
[data-testid="stBottom"] > div {{background: {c['page']} !important;}}
.stApp p, .stApp li, .stApp label, .stApp h1, .stApp h2, .stApp h3, .stApp strong, .stApp q, .stApp b, .stApp span,
[data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"], .stApp button p, .stApp summary, .stApp summary span,
.stApp [data-testid="stIconMaterial"], [data-testid="stHeader"] button {{color: {c['txt']} !important;}}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p, .stApp small, .stApp .hero p, .stApp .how p, .stApp .page-d,
.stApp .sec-d, .stApp .kpi small, .stApp .kpi em, .stApp .acard .meta, .stApp .main-card p, .stApp .label, .stApp .stp,
.stApp .foot, [data-testid="stFileUploaderDropzone"] small, [data-testid="stFileUploaderDropzone"] span {{color: {c['muted']} !important;}}
.stApp .stp.on {{color: {c['txt']} !important;}}
.stApp input, .stApp textarea, [data-baseweb="input"], [data-baseweb="input"] > div, [data-baseweb="textarea"],
[data-baseweb="select"] > div, [data-testid="stFileUploaderDropzone"], [data-testid="stChatInput"] > div,
[data-testid="stChatInput"] textarea {{background: {c['card']} !important; color: {c['txt']} !important; border-color: {c['line']} !important;}}
[data-baseweb="select"] div, [data-baseweb="select"] span, [data-baseweb="tag"] span {{color: {c['txt']} !important;}}
[data-baseweb="tag"] {{background: {c['ac_soft']} !important;}}
[data-testid="stSelectbox"] svg, [data-testid="stMultiSelect"] svg {{color: {c['txt']} !important;}}
[role="listbox"], [role="option"], [data-baseweb="popover"] ul, [data-baseweb="popover"] li, [data-baseweb="menu"] {{
  background-color: {c['card']} !important; color: {c['txt']} !important;}}
[data-testid="stExpander"] details {{background: {c['card']} !important; border-color: {c['line']} !important; border-radius: 12px !important;}}
[data-testid="stButtonGroup"] button {{background: {c['card']} !important; border-color: {c['line']} !important;}}
[data-testid="stButtonGroup"] button[aria-checked="true"] {{background: {c['ac_soft']} !important; border-color: {c['ac']} !important;}}
[data-testid="stButtonGroup"] button[aria-checked="true"] p {{color: {c['ac_txt']} !important; font-weight: 600;}}
.stButton button[kind="primary"] p, .stButton button[kind="primary"] span {{color: #fff !important;}}
.stApp .hero h1 .hl, .stApp .how span, .stApp .av {{color: {c['ac_txt']} !important;}}
.stApp .stp.on span {{color: #fff !important;}}
.stApp .stp.done span {{color: {c['ac_txt']} !important;}}
.stApp .pill.red {{color: {c['red_txt']} !important;}} .stApp .pill.grn {{color: {c['grn_txt']} !important;}}
.stApp .pill.amb {{color: {c['amb_txt']} !important;}} .stApp .pill.ind {{color: {c['ac_txt']} !important;}}
.stApp .main-card .big em, .stApp .ok b {{color: {c['red_txt']} !important;}}
.stApp .ok b {{color: {c['grn_txt']} !important;}}
.stApp .main-card .next b {{color: {c['ac_txt']} !important;}}
[data-testid="stCode"] pre, [data-testid="stCode"] code {{background: {c['bg2']} !important; color: {c['txt']} !important;}}
[data-testid="stCode"] pre {{padding-right: 52px !important; border-radius: 12px !important;}}
[data-testid="stCode"] code {{font-family: 'Inter', 'Noto Sans Bengali', sans-serif !important; font-size: 15px !important;
  line-height: 1.65 !important; white-space: pre-wrap !important;}}
[data-testid="stProgress"] > div > div {{background: {c['line']} !important;}}
[data-testid="stTabs"] [role="tablist"] {{border-bottom: 1px solid {c['line']} !important;}}
"""

extra = ""
if st.session_state.get("dark") is not None and st.session_state.dark != system_dark():
    extra = '[data-testid="stDataFrame"] {filter: invert(1) hue-rotate(180deg);}'   # টেবিল ছবির মতো আঁকা হয়, তাই উল্টে মেলাই
tag = "style"
st.markdown(f"<{tag}>{css}{theme_css(C)}{extra}</{tag}>", unsafe_allow_html=True)


# ======================= AI (Groq) =======================
def llm(prompt=None, json_mode=False, temperature=0.3, messages=None):
    """Groq কে prompt পাঠায়। free limit এ আটকালে একটু থেমে আবার চেষ্টা করে।"""
    extra_args = {"response_format": {"type": "json_object"}} if json_mode else {}
    if "gpt-oss" in MODEL:
        extra_args["reasoning_effort"] = "low"
    for attempt in range(5):
        try:
            r = client.chat.completions.create(model=MODEL, temperature=temperature,
                                               messages=messages or [{"role": "user", "content": prompt}], **extra_args)
            return r.choices[0].message.content or ""
        except Exception as e:
            msg = str(e).lower()
            if "rate" in msg or "429" in msg or "limit" in msg:
                st.toast(t("wait"), icon="⏳")
                time.sleep(8 * (attempt + 1))
                continue
            if "reasoning_effort" in msg and "reasoning_effort" in extra_args:
                extra_args.pop("reasoning_effort")
                continue
            raise
    raise RuntimeError("rate limit")

def parse_json(raw):
    m = re.search(r"\{.*\}", raw, re.S)
    return json.loads(m.group(0) if m else raw)

CLASSIFY_PROMPT = """You are an expert customer-feedback analyst for businesses in Bangladesh and worldwide.
Reviews can be in Bangla script, English, or Banglish (Bangla written with English letters, e.g.
"delivery onek late hoise", "kapor valo na", "dam beshi", "ar kinbo na" = will not buy again, "batpar" = cheater).
Many mix languages.

For EACH review return one object with these short keys:
 "i": the review id (number)
 "l": language: "bn" (Bangla script), "en" (English), "banglish" (Bangla in English letters), "mixed"
 "s": overall sentiment: "positive", "neutral" or "negative".
      Praise + complaint together (e.g. "product valo but delivery late") = "neutral",
      unless the complaint clearly dominates or the customer is angry = "negative".
 "x": list of problems the customer COMPLAINS about, only from: delivery, quality, price, service, packaging, size, refund, other
 "p": list of things the customer PRAISES, same list
 "c": churn risk (will this customer leave?): "high" (angry, wants refund, says never again / fraud / will report,
      order never arrived), "medium" (clearly unhappy), "low" (happy or minor issue)
 "w": the reason in at most 8 English words (e.g. "order not arrived after 10 days")

Return ONLY JSON: {"r": [ {...}, {...} ]}

Reviews:
"""

def ai_classify(batch):
    lines = "\n".join(f"{i}. {txt[:600]}" for i, txt in batch)
    data = parse_json(llm(CLASSIFY_PROMPT + lines, json_mode=True, temperature=0))
    out = {}
    for o in data.get("r", []):
        try:
            out[int(o.get("i"))] = o
        except Exception:
            pass
    return out

# ---------- AI ছাড়া (demo) keyword পদ্ধতি ----------
KW = {
    "delivery": ["deliver", "courier", "late", "deri", "দেরি", "ডেলিভারি", "কুরিয়ার", "parcel", "pai nai", "paini", "paisi",
                 "shipping", "arrive", "rider", "আসেনি", "aseni", "ashe nai", "ashte", "din laglo", "দিনেও", "খবর নেই",
                 "slow", "forever", "lost", "ডেলিভারি ম্যান"],
    "quality": ["quality", "kapor", "fabric", "stitch", "selai", "rong", "color", "colour", "কাপড়", "মান", "রং", "torn", "fake",
                "chobir", "ছবির", "wash", "patla", "পাতলা", "described", "dress", "jama", "জামা", "product"],
    "price": ["price", "dam ", "dam,", "dam o", "daam", "pricey", "expensive", "cheap", "taka", "দাম", "টাকা", "costly",
              "charge", "reasonable", "sosta"],
    "service": ["service", "reply", "respon", "inbox", "message", "phone", "behavio", "rude", "support", "seller", "helpful",
                "ব্যবহার", "উত্তর", "সার্ভিস", "ধরে না", "pick up", "cancel"],
    "packaging": ["packag", "packet", "box", "প্যাকেট", "প্যাকেজিং", "dirty", "crushed"],
    "size": ["size", "fit", "সাইজ", "ছোট", "loose", "tight", "choto"],
    "refund": ["refund", "return", "money back", "ferot", "ফেরত", "exchange", "বদল"],
}
POS = ["good", "great", "excellent", "love", "awesome", "nice", "perfect", "happy", "valo", "bhalo", "osadharon", "darun",
       "joss", "sundor", "ভালো", "দারুণ", "অসাধারণ", "সুন্দর", "thank", "ধন্যবাদ", "fast", "recommend", "best", "5 star",
       "pochondo", "helpful", "lovely", "reasonable", "ঠিক আছে", "thik ache", "fine", "okay", "abar nibo", "আবার কিনব",
       "time moto", "ঠিক সময়ে", "দ্রুত", "kom 👍", "exactly", "👍", "😍"]
NEG = ["late", "deri", "দেরি", "kharap", "খারাপ", "bad", "worst", "poor", "fake", "rude", "baje", "বাজে", "disappoint",
       "fraud", "batpar", "never", "kinbo na", "কিনব না", "আসেনি", "aseni", "pai nai", "ashe nai", "nai", "নেই", "না।",
       "mile nai", "chire", "torn", "loose", "slow", "lost", "crushed", "dirty", "keno", "😡", "!!", "beshi", "বেশি",
       "নষ্ট", "পাতলা", "choto", "refund", "ফেরত", "complain", "report", "cancel", "forever", "halka", "kono", "faster",
       "dey na", "den na", "ধরে না", "noile", "laglo", "দিনেও", "eto", "average", "pricey", "change koren"]
CHURN = ["kinbo na", "কিনব না", "never", "fraud", "batpar", "refund", "ferot", "ফেরত", "report", "complain korbo",
         "consumer", "last order", "worst", "lost", "keu kinbe na", "কখনো"]
SPLIT = re.compile(r"\bbut\b|\bkintu\b|কিন্তু|\btobe\b|তবে|\bthough\b|\bhowever\b|[,.।!?]", re.I)

def detect_lang(txt):
    bn = len(re.findall(r"[ঀ-৿]", txt))
    en = len(re.findall(r"[A-Za-z]", txt))
    if bn and en > bn * 0.5:
        return "mixed"
    if bn:
        return "bn"
    words = re.findall(r"[a-z]+", txt.lower())
    bl = {"hoise", "hoyeche", "valo", "bhalo", "kharap", "onek", "ami", "apu", "vai", "bhai", "dam", "kapor", "na", "nai",
          "ache", "chilo", "dise", "dey", "keno", "ekhono", "korbo", "kinbo", "lagse", "laglo", "hole", "theke", "apnara",
          "paisi", "gese", "ektu", "din", "joss", "darun", "osadharon", "sundor", "abar", "nibo", "koren", "plz", "eto"}
    return "banglish" if sum(w in bl for w in words) >= 1 else "en"

def kw_classify(txt):
    low = " " + txt.lower() + " "
    def has(lst, s):
        return sum(1 for w in lst if w in s)
    issues, praise = [], []
    neg_total = pos_total = 0
    for part in [p for p in SPLIT.split(low) if p.strip()]:
        n, p = has(NEG, part + " "), has(POS, part)
        if re.search(r"(valo|bhalo|ভালো|good)\s*(na|না|noy|নয়)|not (good|happy)", part):
            n, p = n + 2, 0
        neg_total += n
        pos_total += p
        topics = [k for k, ws in KW.items() if has(ws, part)]
        for k in topics:
            if n > p and k not in issues:
                issues.append(k)
            elif p > n and k not in praise:
                praise.append(k)
    churn_hits = has(CHURN, low)
    if neg_total and pos_total:
        s = "negative" if (churn_hits or neg_total >= pos_total + 2) else "neutral"
    elif neg_total:
        s = "negative"
    elif pos_total:
        s = "positive"
    else:
        s = "neutral"
    if s == "negative" and not issues:
        issues = ["other"]
    if s == "positive":
        issues = []
    c = "high" if (churn_hits and s == "negative") else ("medium" if s == "negative" else "low")
    return {"l": detect_lang(txt), "s": s, "x": issues, "p": praise, "c": c, "w": ""}

def clean(o, txt):
    """AI এর উত্তর ঠিকঠাক আছে কিনা দেখে, না থাকলে keyword এর উত্তর বসায়"""
    base = kw_classify(txt)
    if not o:
        return base
    ok = set(TOPICS)
    s = o.get("s") if o.get("s") in SENT else base["s"]
    lang = o.get("l") if o.get("l") in LANGS else base["l"]
    x = [k for k in (o.get("x") or []) if k in ok]
    p = [k for k in (o.get("p") or []) if k in ok]
    c = o.get("c") if o.get("c") in ("low", "medium", "high") else base["c"]
    return {"l": lang, "s": s, "x": x, "p": p, "c": c, "w": str(o.get("w") or "")[:80]}

def analyze(df, text_col):
    texts = df[text_col].fillna("").astype(str).str.strip().tolist()
    results = [None] * len(texts)
    used_ai, failed = client is not None, False
    bar = st.progress(0.0, text=t("reading"))
    for start in range(0, len(texts), BATCH):
        batch = [(i + 1, texts[i]) for i in range(start, min(start + BATCH, len(texts)))]
        got = {}
        if used_ai and not failed:
            try:
                got = ai_classify(batch)
            except Exception:
                failed = True
        for i, txt in batch:
            results[i - 1] = clean(got.get(i), txt)
        done = min(start + BATCH, len(texts))
        bar.progress(done / len(texts), text=f"{t('reading')}  {done}/{len(texts)}")
    bar.empty()
    out = df.copy()
    out["_text"] = texts
    out["language"] = [r["l"] for r in results]
    out["sentiment"] = [r["s"] for r in results]
    out["problems"] = [r["x"] for r in results]
    out["praise"] = [r["p"] for r in results]
    out["churn_risk"] = [r["c"] for r in results]
    out["reason"] = [r["w"] for r in results]
    return out, failed

# ======================= ফাইল পড়া, কলাম খোঁজা =======================
def read_file(f):
    name = f.name.lower()
    if name.endswith((".xlsx", ".xls")):
        return pd.read_excel(f)
    raw = f.getvalue()
    for enc in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            return pd.read_csv(io.BytesIO(raw), encoding=enc)
        except Exception:
            continue
    return pd.read_csv(io.BytesIO(raw), encoding="utf-8", errors="ignore")

def guess(cols, df, words, text=False):
    for c in cols:
        if any(w in str(c).lower() for w in words):
            return c
    if text:
        obj = [c for c in cols if df[c].dtype == object]
        if obj:
            return max(obj, key=lambda c: df[c].astype(str).str.len().mean())
    return None

# ======================= হিসাব =======================
def stats(res):
    n = len(res)
    s = res["sentiment"].value_counts()
    bad = res[res["sentiment"] != "positive"]
    prob = pd.Series([k for lst in bad["problems"] for k in lst]).value_counts()
    praise = pd.Series([k for lst in res["praise"] for k in lst]).value_counts()
    comp_n = int((bad["problems"].str.len() > 0).sum())
    return {"n": n, "pos": int(s.get("positive", 0)), "neu": int(s.get("neutral", 0)), "neg": int(s.get("negative", 0)),
            "risk": int((res["churn_risk"] == "high").sum()), "prob": prob, "praise": praise, "comp_n": max(comp_n, 1),
            "lang": res["language"].value_counts()}

def pct(a, b):
    return round(100 * a / b) if b else 0

def with_dates(res):
    if "_date" in res and res["_date"].notna().sum() >= 3:
        return res[res["_date"].notna()]
    return None

def rising_issue(res):
    """শেষের অর্ধেকে কোন সমস্যা সবচেয়ে বেশি বেড়েছে"""
    d = with_dates(res)
    d = d.sort_values("_date") if d is not None else res
    half = len(d) // 2
    if half < 4:
        return None
    a, b = d.iloc[:half], d.iloc[half:]
    best = None
    for k in TOPICS:
        x = sum(k in l for l in a["problems"])
        y = sum(k in l for l in b["problems"])
        if y >= 3 and y >= 2 * max(x, 1):
            ratio = round(y / max(x, 1), 1)
            if not best or ratio > best[1]:
                best = (k, ratio)
    return best

def facts_text(res, S, lang_en=True):
    """AI কে দেওয়ার জন্য সংখ্যাগুলো এক জায়গায়"""
    top = ", ".join(f"{k} {v} ({pct(v, S['comp_n'])}%)" for k, v in S["prob"].head(6).items())
    good = ", ".join(f"{k} {v}" for k, v in S["praise"].head(4).items())
    r = rising_issue(res)
    lines = [f"Total reviews: {S['n']}", f"Positive: {S['pos']} ({pct(S['pos'], S['n'])}%)",
             f"Neutral/mixed: {S['neu']} ({pct(S['neu'], S['n'])}%)", f"Negative: {S['neg']} ({pct(S['neg'], S['n'])}%)",
             f"High churn-risk customers: {S['risk']}", f"Problem counts in complaints: {top or 'none'}",
             f"Praised: {good or 'none'}"]
    if r:
        lines.append(f"Rising problem: {r[0]} grew {r[1]}x in the recent half of the period")
    return "\n".join(lines)

def examples(res, k=None, n=6):
    d = res[res["sentiment"] != "positive"]
    if k:
        d = d[d["problems"].apply(lambda l: k in l)]
    return "\n".join(f"- {x[:220]}" for x in d["_text"].head(n))

# ======================= চার্ট =======================
def base_layout(fig, h=300, legend=False):
    fig.update_layout(height=h, margin=dict(l=4, r=12, t=8, b=4), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(family="Inter, Noto Sans Bengali, sans-serif",
                                                               color=C["muted"], size=12.5),
                      showlegend=legend, hoverlabel=dict(bgcolor=C["bg2"], font_color=C["txt"], bordercolor=C["line"]),
                      legend=dict(orientation="h", y=1.1, x=0, font=dict(color=C["txt"], size=12.5)),
                      bargap=0.35, barcornerradius=4)
    fig.update_xaxes(gridcolor=C["grid"], zeroline=False, linecolor=C["grid"], fixedrange=True)
    fig.update_yaxes(gridcolor=C["grid"], zeroline=False, linecolor=C["grid"], fixedrange=True)
    return fig

CFG = {"displayModeBar": False, "responsive": True}

def hex_rgba(h, a):
    h = h.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{a})"

def chart_donut(S):
    """মনোভাব: donut, মাঝখানে মোট review"""
    keys = ["positive", "neutral", "negative"]
    vals = [S["pos"], S["neu"], S["neg"]]
    cols = [C["pos"], C["neu"], C["neg"]]
    fig = go.Figure(go.Pie(labels=[sent_name(k) for k in keys], values=vals, hole=.74, sort=False, direction="clockwise",
                           marker=dict(colors=cols, line=dict(color=C["card"], width=3)), textinfo="none",
                           hovertemplate="%{label}: %{value} (%{percent})<extra></extra>"))
    fig.add_annotation(text=f"<b style='font-size:30px'>{S['n']}</b><br><span style='font-size:12.5px'>reviews</span>",
                       showarrow=False, font=dict(color=C["txt"], family="Inter, Noto Sans Bengali"))
    base_layout(fig, h=250)
    fig.update_layout(margin=dict(l=0, r=0, t=6, b=6))
    return fig

def donut_legend(S):
    parts = [("positive", S["pos"], C["pos"]), ("neutral", S["neu"], C["neu"]), ("negative", S["neg"], C["neg"])]
    return "".join(f'<div class="lg"><i class="dot" style="--c:{c}"></i><span>{sent_name(k)}</span><b>{pct(v, S["n"])}%</b>'
                   f'<em>{v}</em></div>' for k, v, c in parts)

def chart_problems(S):
    """সমস্যা: সাজানো horizontal bar, বারের পাশে % লেখা, সবচেয়ে বড়টা গাঢ় রঙে"""
    p = S["prob"].head(6)
    p = p[::-1]
    names = [topic_name(k, False) for k in p.index]
    shares = [pct(v, S["comp_n"]) for v in p.values]
    colors = [C["bar"] if i == len(p) - 1 else hex_rgba(C["bar"], .38) for i in range(len(p))]
    fig = go.Figure(go.Bar(x=shares, y=names, orientation="h", marker=dict(color=colors, cornerradius=6),
                           text=[f"<b>{s}%</b>  ·  {v}" for s, v in zip(shares, p.values)], textposition="outside",
                           textfont=dict(color=C["txt"], size=13), cliponaxis=False, width=.62,
                           customdata=p.values, hovertemplate="%{y}: %{x}% (%{customdata})<extra></extra>"))
    base_layout(fig, h=max(170, 44 * len(p) + 20))
    fig.update_xaxes(visible=False, range=[0, max(shares) * 1.5])
    fig.update_yaxes(showgrid=False, showline=False, tickfont=dict(color=C["txt"], size=14), ticksuffix="  ")
    return fig

def weekly(res):
    d = with_dates(res)
    if d is None:
        return None
    d = d.copy()
    d["week"] = d["_date"].dt.to_period("W").apply(lambda p: p.start_time)
    return d

def chart_trend(d):
    """সপ্তাহ অনুযায়ী: খুশি আর অখুশি review এর সহজ line, শেষে নাম লেখা"""
    g = d.groupby(["week", "sentiment"]).size().unstack(fill_value=0)
    fig = go.Figure()
    for k, col in [("positive", C["pos"]), ("negative", C["neg"])]:
        if k not in g:
            continue
        y = g[k]
        fig.add_scatter(x=g.index, y=y, mode="lines+markers", name=sent_name(k), line=dict(color=col, width=3),
                        marker=dict(size=8, color=col, line=dict(color=C["card"], width=2)),
                        fill="tozeroy", fillcolor=hex_rgba(col, .08),
                        hovertemplate="%{x|%d %b}: %{y}<extra>" + sent_name(k) + "</extra>")
    base_layout(fig, h=290, legend=True)
    fig.update_layout(margin=dict(l=4, r=10, t=30, b=4), legend=dict(orientation="h", y=1.14, x=0, font=dict(color=C["txt"], size=13)))
    fig.update_xaxes(showgrid=False, tickformat="%d %b", showline=False)
    fig.update_yaxes(rangemode="tozero", gridcolor=C["grid"], showline=False, nticks=5)
    return fig

# ======================= Action plan / Reply / Report =======================
FALLBACK_PLAN = {
    "delivery": (("ডেলিভারি দ্রুত করুন", "Speed up delivery"),
                 ("সবচেয়ে বেশি অভিযোগ দেরিতে ডেলিভারি নিয়ে।", "Late delivery is the biggest complaint."),
                 (["২টা courier company এর সময় আর অভিযোগ তুলনা করুন, ভালোটা রাখুন", "অর্ডারের পর SMS এ tracking দিন",
                   "৫ দিনের বেশি দেরি হলে নিজে থেকে ফোন করে জানাও"],
                  ["Compare 2 courier companies on time and complaints, keep the better one", "Send tracking by SMS after each order",
                   "Call customers yourself when an order is more than 5 days late"])),
    "quality": (("পণ্যের মান ঠিক রাখুন", "Fix product quality"),
                ("রং, কাপড় বা ছবির সাথে না মেলা নিয়ে অভিযোগ।", "Complaints about colour, fabric or not matching photos."),
                (["আসল আলোতে তোলা ছবি দিন", "পাঠানোর আগে প্রতিটা পণ্য চেক করুন", "কাপড়ের ধরন আর wash নিয়ম লিখে দিন"],
                 ["Use real-light photos", "Check every item before shipping", "Write fabric type and wash care in the post"])),
    "service": (("দ্রুত উত্তর দিন", "Reply faster"),
                ("Inbox / ফোনে উত্তর না পাওয়ায় কাস্টমার রেগে যাচ্ছে।", "Customers get angry when inbox or phone goes unanswered."),
                (["Facebook এ auto-reply চালু করুন", "দিনে ২ বার inbox পরিষ্কার করার সময় ঠিক করুন", "Rider দের ভদ্র ব্যবহারের নিয়ম দিন"],
                 ["Turn on Facebook auto-reply", "Set two fixed times a day to clear the inbox", "Give delivery riders a politeness rule"])),
    "price": (("দামের কারণ বুঝিয়ে বলুন", "Explain the price"),
              ("কিছু কাস্টমার দাম বা delivery charge বেশি মনে করছে।", "Some customers find the price or delivery charge high."),
              (["Delivery charge আগে থেকেই পরিষ্কার লিখে দিন", "২টা কিনলে ছাড় দিন", "কাপড়ের মান কেন ভালো তা দেখান"],
               ["Show the delivery charge clearly before ordering", "Offer a discount for buying 2", "Show why the quality is worth it"])),
    "refund": (("Refund সহজ করুন", "Make refunds easy"),
               ("Refund / বদলে দেরি হলে কাস্টমার স্থায়ীভাবে চলে যায়।", "Slow refunds or exchanges lose customers for good."),
               (["৭ দিনের refund নিয়ম লিখে দিন", "Refund চাইলে ২৪ ঘণ্টায় উত্তর দিন"],
                ["Publish a simple 7-day refund rule", "Answer every refund request within 24 hours"])),
    "size": (("সাইজ চার্ট দিন", "Add a size chart"),
             ("সাইজ না মেলায় বদলের অনুরোধ আসছে।", "Wrong sizes are causing exchange requests."),
             (["প্রতিটা পোস্টে মাপসহ সাইজ চার্ট দিন", "সাইজ বদল ফ্রি রাখুন"],
              ["Add a size chart with measurements to every post", "Make size exchanges free"])),
    "packaging": (("প্যাকেজিং মজবুত করুন", "Improve packaging"),
                  ("ছেঁড়া বা নষ্ট প্যাকেট নিয়ে অভিযোগ।", "Complaints about torn or crushed packets."),
                  (["মোটা poly bag বা box ব্যবহার করুন"], ["Use thicker poly bags or boxes"])),
}

def make_plan(res, S):
    lang_line = ("Write all text in simple, formal Bangla (Bangla script, respectful আপনি tone). Keep words like delivery, courier, refund in English."
                 if bn_ui() else "Write all text in simple, clear English.")
    if client is not None:
        ex = "\n".join(f"[{k}]\n{examples(res, k, 4)}" for k in S["prob"].head(4).index)
        prompt = (f"You are a customer-experience consultant for a small business{(' called ' + st.session_state.biz_name) if st.session_state.biz_name else ''}. "
                  f"From these review statistics and real customer quotes, write the 3 to 5 most important actions the owner should take now. "
                  f"Be concrete and practical for a small business in Bangladesh (cheap, doable this week). Order by priority.\n"
                  f"{lang_line}\n\nSTATISTICS:\n{facts_text(res, S)}\n\nCUSTOMER QUOTES BY PROBLEM:\n{ex}\n\n"
                  'Return ONLY JSON: {"actions": [{"priority": "high|medium|low", "problem": "delivery|quality|price|service|packaging|size|refund|other", '
                  '"title": "short action", "why": "one sentence with a number from the statistics", '
                  '"steps": ["2-3 short steps"], "impact": "expected result in one short sentence"}]}')
        try:
            acts = parse_json(llm(prompt, json_mode=True)).get("actions", [])
            if acts:
                return acts
        except Exception:
            pass
    i = 0 if bn_ui() else 1
    acts = []
    for n, (k, v) in enumerate(S["prob"].items()):
        if k not in FALLBACK_PLAN or len(acts) >= 4:
            continue
        title, why, steps = FALLBACK_PLAN[k]
        acts.append({"priority": "high" if n == 0 else ("medium" if n < 3 else "low"), "problem": k, "title": title[i],
                     "why": f"{why[i]} ({v} / {pct(v, S['comp_n'])}%)", "steps": steps[i],
                     "impact": ("কম অভিযোগ, বেশি repeat কাস্টমার।" if i == 0 else "Fewer complaints, more repeat customers.")})
    return acts

def fallback_reply(row, formal):
    lang = row["language"]
    name = str(row.get("_cust") or "").split(" ")[0]
    biz = st.session_state.biz_name or ("আমাদের" if lang == "bn" else "")
    probs = row["problems"] or ["other"]
    if lang == "bn":
        return (f"প্রিয় {name or 'গ্রাহক'}, আপনার অসুবিধার জন্য আমরা সত্যিই দুঃখিত। "
                f"{'ডেলিভারির দেরি' if 'delivery' in probs else 'বিষয়টা'} আমরা এখনই খতিয়ে দেখছি। "
                f"দয়া করে inbox এ আপনার অর্ডার নম্বরটা দিন, আজকের মধ্যেই সমাধান জানাব। ধন্যবাদ, {biz} টিম।")
    if lang in ("banglish", "mixed"):
        return (f"{'Dear' if formal else 'Hi'} {name or 'there'}, apnar oshubidhar jonno amra khub dukkhito 🙏 "
                f"{'Delivery late howar' if 'delivery' in probs else 'Bishoy ta'} amra ekhoni check korchi. "
                f"Inbox e order number ta din, aajkei solution janabo. Thank you{(', ' + biz) if biz else ''}!")
    return (f"Hi {name or 'there'}, we are truly sorry for this experience. "
            f"We are checking your {'delivery' if 'delivery' in probs else 'issue'} right now. "
            f"Please send your order number in our inbox and we will fix it today. Thank you{(', ' + biz + ' team') if biz else ''}.")

def make_reply(row, formal=False):
    if client is None:
        return fallback_reply(row, formal)
    style = "polite and formal" if formal else "warm, friendly and human"
    prompt = (f"Write a short reply (2-4 sentences) from the business{(' ' + st.session_state.biz_name) if st.session_state.biz_name else ''} "
              f"to this customer review. Tone: {style}. "
              "IMPORTANT: reply in the SAME language and script as the customer: Bangla script -> Bangla script, English -> English, "
              "Banglish (Bangla in English letters) -> Banglish. "
              "If unhappy: apologise sincerely, show you understood the exact problem, give one concrete next step "
              "(e.g. ask for order number in inbox, offer refund/exchange), no excuses. If happy: thank them warmly. "
              "Do not invent facts like dates or discounts. Return only the reply text.\n\n"
              f"Customer name: {row.get('_cust') or 'unknown'}\nReview: {row['_text']}")
    try:
        return llm(prompt, temperature=0.6).strip().strip('"')
    except Exception:
        return fallback_reply(row, formal)

def make_report(res, S, lang):
    en = lang == "English"
    L = (lambda b, e: e if en else b)
    lines = [f"# {APP_NAME} — {L('কাস্টমার মতামত Report', 'Customer Feedback Report')}",
             f"{L('ব্যবসা', 'Business')}: {st.session_state.biz_name or '-'}  ·  {L('উৎস', 'Source')}: {st.session_state.src}", ""]
    summary = ""
    if client is not None:
        prompt = (f"Write an executive summary (5-7 short bullet points) of these customer review results for a business owner. "
                  f"Include the main numbers, the biggest problem, any rising trend, what customers love, and the top 2 actions. "
                  f"{'Write in clear English.' if en else 'Write in simple, formal Bangla script with a respectful আপনি tone (keep delivery, refund etc. in English).'} "
                  f"Markdown bullets only, no heading.\n\n{facts_text(res, S)}\n\nSample complaints:\n{examples(res, None, 8)}")
        try:
            summary = llm(prompt).strip()
        except Exception:
            summary = ""
    st.session_state['sum_' + lang] = summary
    if not summary:
        top = S["prob"].index[0] if len(S["prob"]) else None
        nm = (lambda k: TOPICS[k][2] if en else TOPICS[k][1])
        summary = "\n".join([
            f"- {L('মোট', 'Total')} {S['n']} {L('টা review', 'reviews')}: {pct(S['pos'], S['n'])}% {L('খুশি', 'positive')}, "
            f"{pct(S['neu'], S['n'])}% {L('মিশ্র', 'neutral')}, {pct(S['neg'], S['n'])}% {L('অখুশি', 'negative')}.",
            f"- {L('সবচেয়ে বড় সমস্যা', 'Biggest problem')}: **{nm(top)}** ({pct(S['prob'][top], S['comp_n'])}%)." if top else "",
            f"- {S['risk']} {L('জন কাস্টমার চলে যাওয়ার ঝুঁকিতে, আজই উত্তর দিন।', 'customers are at high risk of leaving. Reply today.')}",
        ])
    st.session_state['sum_' + lang] = summary
    lines += [f"## {L('সারাংশ', 'Summary')}", summary, "", f"## {L('সংখ্যা', 'Numbers')}",
              f"| {L('বিষয়', 'Metric')} | {L('সংখ্যা', 'Value')} |", "|---|---|",
              f"| {L('মোট review', 'Total reviews')} | {S['n']} |",
              f"| {L('খুশি', 'Positive')} | {S['pos']} ({pct(S['pos'], S['n'])}%) |",
              f"| {L('মিশ্র', 'Neutral')} | {S['neu']} ({pct(S['neu'], S['n'])}%) |",
              f"| {L('অখুশি', 'Negative')} | {S['neg']} ({pct(S['neg'], S['n'])}%) |",
              f"| {L('চলে যাওয়ার ঝুঁকি', 'High churn risk')} | {S['risk']} |", "",
              f"## {L('সমস্যা অনুযায়ী', 'Problems')}", f"| {L('সমস্যা', 'Problem')} | {L('সংখ্যা', 'Count')} | % |", "|---|---|---|"]
    for k, v in S["prob"].items():
        lines.append(f"| {TOPICS[k][2] if en else TOPICS[k][1]} | {v} | {pct(v, S['comp_n'])}% |")
    plan = st.session_state.plan
    if plan:
        lines += ["", f"## {L('কী করতে হবে', 'Action plan')}"]
        for a in plan:
            lines.append(f"- **{a.get('title', '')}**: {a.get('why', '')}")
    risky = res[res["churn_risk"] == "high"]
    if len(risky):
        lines += ["", f"## {L('জরুরি কাস্টমার', 'Customers to contact now')}"]
        for _, r in risky.head(15).iterrows():
            lines.append(f"- {r.get('_cust') or '-'}: \"{r['_text'][:140]}\"")
    lines += ["", f"_{L('তৈরি করেছে', 'Generated by')} {APP_NAME} · Bangla · English · Banglish_"]
    return "\n".join(l for l in lines if l is not None)

def to_excel(res, S):
    out = res.drop(columns=[c for c in res.columns if c.startswith("_")]).copy()
    out.insert(0, "review_text", res["_text"])
    out["problems"] = out["problems"].apply(", ".join)
    out["praise"] = out["praise"].apply(", ".join)
    if st.session_state.replies:
        out["reply_draft"] = [st.session_state.replies.get(i, "") for i in res.index]
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        out.to_excel(w, sheet_name="Reviews", index=False)
        pd.DataFrame({"problem": S["prob"].index, "count": S["prob"].values}).to_excel(w, sheet_name="Problems", index=False)
    return buf.getvalue()

# ======================= PDF Report (chart + লেখা সহ) =======================
FONT_DIR = Path(__file__).parent / "fonts"
EMOJI = re.compile("[\U00010000-\U0010FFFF☀-➿️‍]")

def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

def build_pdf(res, S, lang):
    """পুরো বিশ্লেষণ একটা সুন্দর PDF এ: মূল উত্তর, সংখ্যা, donut, bar, line chart, summary, action plan, কাস্টমার"""
    from fpdf import FPDF
    en = lang == "English"
    L = (lambda b, e: e if en else b)
    tn = (lambda k: TOPICS.get(k, TOPICS["other"])[2] if en else TOPICS.get(k, TOPICS["other"])[1])
    sn = (lambda k: SENT[k][2] if en else SENT[k][1])
    clean_txt = (lambda s: EMOJI.sub("", str(s)).strip())
    AC, TXT, MUT, LINE = _rgb("#4f46e5"), _rgb("#0f172a"), _rgb("#475569"), _rgb("#e2e8f0")
    POS, NEU, NEG = _rgb("#16a34a"), _rgb("#a1a1aa"), _rgb("#dc2626")

    class PDF(FPDF):
        def footer(self):
            self.set_y(-12)
            self.set_font("NS", "", 8)
            self.set_text_color(*MUT)
            self.cell(0, 5, f"ReviewIQ · Built by Sanzida Siddike · {self.page_no()}", align="C")

    pdf = PDF(format="A4")
    pdf.set_auto_page_break(True, margin=16)
    pdf.add_font("NS", "", str(FONT_DIR / "NotoSans-Regular.ttf"))
    pdf.add_font("NS", "B", str(FONT_DIR / "NotoSans-Bold.ttf"))
    pdf.add_font("BN", "", str(FONT_DIR / "NotoSansBengali-Regular.ttf"))
    pdf.add_font("BN", "B", str(FONT_DIR / "NotoSansBengali-Bold.ttf"))
    pdf.set_fallback_fonts(["BN"])
    try:
        pdf.set_text_shaping(True)
    except Exception:
        pass
    pdf.set_margins(16, 16, 16)
    pdf.add_page()
    W = pdf.w - 32

    def font(size, bold=False, color=TXT):
        pdf.set_font("NS", "B" if bold else "", size)
        pdf.set_text_color(*color)

    def heading(txt):
        if pdf.get_y() > 250:
            pdf.add_page()
        pdf.ln(4)
        font(13, True)
        pdf.cell(0, 8, txt, new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(*LINE)
        pdf.line(16, pdf.get_y(), 16 + W, pdf.get_y())
        pdf.ln(3)

    # ---- Header band ----
    pdf.set_fill_color(*AC)
    pdf.rect(0, 0, pdf.w, 30, "F")
    pdf.set_xy(16, 8)
    font(18, True, (255, 255, 255))
    pdf.cell(0, 8, "ReviewIQ", new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(16)
    font(10, False, (224, 231, 255))
    pdf.cell(0, 6, L("কাস্টমার মতামত Report", "Customer Feedback Report") + f"  ·  {pd.Timestamp.today():%d %b %Y}")
    pdf.set_y(36)
    font(9.5, False, MUT)
    pdf.cell(0, 5, f"{L('ব্যবসা', 'Business')}: {st.session_state.biz_name or '-'}   ·   {L('উৎস', 'Source')}: "
                   f"{st.session_state.src}   ·   {S['n']} reviews", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # ---- মূল উত্তর ----
    if len(S["prob"]):
        tp = S["prob"].index[0]
        share = pct(S["prob"].iloc[0], S["comp_n"])
        y0 = pdf.get_y()
        pdf.set_fill_color(254, 242, 242)
        pdf.rect(16, y0, W, 30, "F")
        pdf.set_fill_color(*NEG)
        pdf.rect(16, y0, 1.6, 30, "F")
        pdf.set_xy(22, y0 + 4)
        font(9, True, NEG)
        pdf.cell(0, 5, L("সবচেয়ে বড় সমস্যা", "BIGGEST PROBLEM"), new_x="LMARGIN", new_y="NEXT")
        pdf.set_x(22)
        font(18, True)
        pdf.cell(0, 9, f"{tn(tp)} · {share}% " + L("অভিযোগে", "of complaints"), new_x="LMARGIN", new_y="NEXT")
        nxt = FALLBACK_PLAN.get(tp, (("কাস্টমারের সাথে কথা বলুন", "Talk to these customers"),))[0][1 if en else 0]
        if st.session_state.plan and st.session_state.get("plan_bn", not en) == (not en):
            nxt = st.session_state.plan[0].get("title", nxt)
        pdf.set_x(22)
        font(10, False, MUT)
        pdf.cell(0, 6, f"{L('এখন যা করবেন', 'Do this next')}: {clean_txt(nxt)}")
        pdf.set_y(y0 + 36)

    # ---- KPI ----
    kpis = [(L("মোট review", "Total reviews"), str(S["n"])), (L("খুশি", "Positive"), f"{pct(S['pos'], S['n'])}%"),
            (L("অখুশি", "Negative"), f"{pct(S['neg'], S['n'])}%"), (L("চলে যেতে পারে", "At risk"), str(S["risk"]))]
    bw, y0 = (W - 9) / 4, pdf.get_y()
    for i, (a, b) in enumerate(kpis):
        x = 16 + i * (bw + 3)
        pdf.set_draw_color(*LINE)
        pdf.rect(x, y0, bw, 20, "D")
        pdf.set_xy(x + 4, y0 + 3)
        font(8.5, False, MUT)
        pdf.cell(bw - 8, 5, a)
        pdf.set_xy(x + 4, y0 + 9)
        font(16, True)
        pdf.cell(bw - 8, 8, b)
    pdf.set_y(y0 + 26)

    # ---- Donut + সমস্যার bar ----
    heading(L("কাস্টমারের মনোভাব ও প্রধান সমস্যা", "Customer mood and top problems"))
    y0 = pdf.get_y()
    cx, cy, r = 16 + 25, y0 + 25, 22
    start = 90.0
    for v, col in [(S["pos"], POS), (S["neu"], NEU), (S["neg"], NEG)]:
        if not v:
            continue
        sweep = 360 * v / max(S["n"], 1)
        pdf.set_fill_color(*col)
        pdf.solid_arc(cx - r, cy - r, 2 * r, start - sweep, start, style="F")
        start -= sweep
    pdf.set_fill_color(255, 255, 255)
    pdf.ellipse(cx - 14, cy - 14, 28, 28, "F")
    pdf.set_xy(cx - 14, cy - 5)
    font(15, True)
    pdf.cell(28, 6, str(S["n"]), align="C")
    pdf.set_xy(cx - 14, cy + 1.5)
    font(7.5, False, MUT)
    pdf.cell(28, 4, "reviews", align="C")
    ly = y0 + 52
    for k, v, col in [("positive", S["pos"], POS), ("neutral", S["neu"], NEU), ("negative", S["neg"], NEG)]:
        pdf.set_fill_color(*col)
        pdf.rect(16, ly + 1.3, 2.6, 2.6, "F")
        pdf.set_xy(20.5, ly)
        font(9)
        pdf.cell(22, 5, sn(k))
        font(9, True)
        pdf.cell(16, 5, f"{pct(v, S['n'])}%")
        ly += 6
    # bars
    bx, bwid = 16 + 72, W - 72
    probs = S["prob"].head(6)
    by = y0 + 2
    mx = max([pct(v, S["comp_n"]) for v in probs.values] or [1])
    for n, (k, v) in enumerate(probs.items()):
        sh = pct(v, S["comp_n"])
        font(9.5)
        pdf.set_xy(bx, by)
        pdf.cell(32, 6, tn(k))
        track = bwid - 32 - 22
        pdf.set_fill_color(241, 245, 249)
        pdf.rect(bx + 32, by + 1.4, track, 3.4, "F")
        pdf.set_fill_color(*(AC if n == 0 else (165, 160, 245)))
        pdf.rect(bx + 32, by + 1.4, max(1.5, track * sh / mx), 3.4, "F")
        pdf.set_xy(bx + 32 + track + 2, by)
        font(9.5, True)
        pdf.cell(20, 6, f"{sh}%  ({v})")
        by += 10
    pdf.set_y(max(ly, by) + 4)

    # ---- সাপ্তাহিক trend ----
    d = weekly(res)
    if d is not None and d["week"].nunique() >= 2:
        heading(L("সপ্তাহ অনুযায়ী খুশি ও অখুশি review", "Positive and negative reviews by week"))
        g = d.groupby(["week", "sentiment"]).size().unstack(fill_value=0)
        y0, ch, cw = pdf.get_y() + 2, 42, W - 24
        top = max(int(g.max().max()), 1)
        pdf.set_draw_color(*LINE)
        for i in range(3):
            yy = y0 + ch - ch * i / 2
            pdf.line(28, yy, 28 + cw, yy)
            pdf.set_xy(16, yy - 2.5)
            font(7.5, False, MUT)
            pdf.cell(10, 5, str(round(top * i / 2)), align="R")
        xs = [28 + cw * i / max(len(g) - 1, 1) for i in range(len(g))]
        for k, col in [("positive", POS), ("negative", NEG)]:
            if k not in g:
                continue
            pts = [(x, y0 + ch - ch * v / top) for x, v in zip(xs, g[k].values)]
            pdf.set_draw_color(*col)
            pdf.set_line_width(.8)
            for a, b in zip(pts, pts[1:]):
                pdf.line(a[0], a[1], b[0], b[1])
            pdf.set_fill_color(*col)
            for x, y in pts:
                pdf.ellipse(x - 1.1, y - 1.1, 2.2, 2.2, "F")
            pdf.set_xy(pts[-1][0] - 30, pts[-1][1] + (-7 if k == "negative" else 2))
            font(8, True, col)
            pdf.cell(30, 4, sn(k), align="R")
        pdf.set_line_width(.2)
        for x, w in zip(xs, g.index):
            pdf.set_xy(x - 8, y0 + ch + 1.5)
            font(7.5, False, MUT)
            pdf.cell(16, 4, f"{w:%d %b}", align="C")
        pdf.set_y(y0 + ch + 9)

    # ---- Summary ----
    summary = st.session_state.get("sum_" + lang, "")
    if summary:
        heading(L("সারাংশ", "Summary"))
        font(10)
        for line in summary.splitlines():
            line = clean_txt(line.lstrip("-*• ").replace("**", ""))
            if line:
                pdf.set_x(16)
                pdf.multi_cell(W, 5.6, "•  " + line, new_x="LMARGIN", new_y="NEXT")
                pdf.ln(.8)

    # ---- Action plan ----
    plan = st.session_state.plan if st.session_state.get("plan_bn", not en) == (not en) else None
    plan = plan or make_plan_fallback(S, en)
    if plan:
        heading(L("কী করতে হবে", "Action plan"))
        for n, a in enumerate(plan, 1):
            if pdf.get_y() > 255:
                pdf.add_page()
            font(10.5, True)
            pdf.multi_cell(W, 6, f"{n}. {clean_txt(a.get('title', ''))}", new_x="LMARGIN", new_y="NEXT")
            font(9.5, False, MUT)
            pdf.multi_cell(W, 5.2, clean_txt(a.get("why", "")), new_x="LMARGIN", new_y="NEXT")
            font(9.5)
            for s_ in a.get("steps", []):
                pdf.set_x(20)
                pdf.multi_cell(W - 4, 5.2, "–  " + clean_txt(s_), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2)

    # ---- জরুরি কাস্টমার ----
    risky = res[res["churn_risk"] == "high"].head(10)
    if len(risky):
        heading(L("যাদের সাথে এখনই যোগাযোগ করবেন", "Customers to contact now"))
        for i, r in risky.iterrows():
            if pdf.get_y() > 258:
                pdf.add_page()
            font(9.5, True)
            probs_txt = ", ".join(tn(k) for k in r["problems"])
            pdf.multi_cell(W, 5.4, f"{clean_txt(r.get('_cust') or '-')}  ·  {probs_txt}", new_x="LMARGIN", new_y="NEXT")
            font(9.5, False, MUT)
            pdf.multi_cell(W, 5.2, f"“{clean_txt(r['_text'])[:220]}”", new_x="LMARGIN", new_y="NEXT")
            rep = st.session_state.replies.get(i)
            if rep:
                font(9, False, AC)
                pdf.set_x(20)
                pdf.multi_cell(W - 4, 5, L("Reply: ", "Reply: ") + clean_txt(rep), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2.5)
    return bytes(pdf.output())

def make_plan_fallback(S, en):
    i = 1 if en else 0
    out = []
    for n, (k, v) in enumerate(S["prob"].items()):
        if k in FALLBACK_PLAN and len(out) < 3:
            title, why, steps = FALLBACK_PLAN[k]
            out.append({"title": title[i], "why": f"{why[i]} ({v} / {pct(v, S['comp_n'])}%)", "steps": steps[i]})
    return out

# ======================= v3 লেখা (professional, আপনি tone) =======================
T.update({
    "home": ("হোম", "Home"), "back_res": ("ফলাফলে ফিরুন", "Back to results"),
    "dl_pdf": ("PDF report (chart সহ)", "PDF report (with charts)"),
    "mood_h": ("কাস্টমারের মনোভাব", "Customer mood"),
    "nav_features": ("ফিচার", "Features"), "nav_how": ("যেভাবে কাজ করে", "How it works"),
    "signin": ("লগ ইন", "Sign in"), "get_started": ("শুরু করুন", "Get started"), "view_demo": ("Live demo দেখুন", "View live demo"),
    "soon": ("Sign in শীঘ্রই আসছে। এখন account ছাড়াই ব্যবহার করুন।", "Sign in is coming soon. You can use ReviewIQ without an account for now."),
    "eyebrow": ("নতুন · Banglish বোঝে এমন AI", "New · Banglish-aware AI"),
    "hero_a": ("প্রতিটি কাস্টমার review থেকে জানুন", "Know exactly what to fix"),
    "hero_b": ("ঠিক কী উন্নত করতে হবে", "from every customer review"),
    "tagline": ("ReviewIQ বাংলা, English ও Banglish feedback পড়ে, কোন সমস্যার কারণে কাস্টমার হারাচ্ছেন তা খুঁজে বের করে এবং কয়েক মিনিটে reply তৈরি করে দেয়।",
                "ReviewIQ reads Bangla, English and Banglish feedback, finds the problems that cost you customers, and drafts the replies in minutes."),
    "note": ("কোনো account লাগবে না · CSV ও Excel সাপোর্ট", "No account needed · Works with CSV and Excel"),
    "trust": (["বাংলা, English ও Banglish", "Groq এর open LLM", "Accuracy যাচাই সুবিধা", "Excel ও report export"],
              ["Bangla, English and Banglish", "Open LLMs via Groq", "Built-in accuracy check", "Excel and report export"]),
    "feat_eyebrow": ("ফিচার", "Features"), "feat_h": ("Review পড়া থেকে সিদ্ধান্ত পর্যন্ত", "From raw reviews to clear decisions"),
    "feat_d": ("ছোট ও মাঝারি ব্যবসার জন্য তৈরি, যাদের কাস্টমার মিশ্র ভাষায় লেখেন।",
               "Built for growing businesses whose customers write in more than one language."),
    "feats": ([("languages", "Banglish বোঝে", "“delivery late hoise” এর মতো মিশ্র লেখাও সঠিকভাবে বোঝে, যা বেশিরভাগ tool পারে না।"),
               ("chart", "সমস্যার ভাগ", "অভিযোগকে delivery, quality, দাম, service ইত্যাদিতে ভাগ করে, প্রতিটির % সহ।"),
               ("alert", "Churn alert", "Refund চাওয়া, “আর কিনব না” বলা কাস্টমারদের আগেই চিহ্নিত করে।"),
               ("list", "Action plan", "আপনার নিজের ডেটার ভিত্তিতে অগ্রাধিকার অনুযায়ী বাস্তব করণীয়।"),
               ("message", "Reply draft", "কাস্টমার যে ভাষায় লিখেছেন, সেই ভাষাতেই তৈরি reply, শুধু copy করুন।"),
               ("sparkles", "AI কে জিজ্ঞেস করুন", "“এই মাসে কী ঠিক করব?” জিজ্ঞেস করলে আপনার ডেটা থেকেই উত্তর পাবেন।")],
              [("languages", "Banglish-aware AI", "Understands mixed text like “delivery late hoise” that most tools miss."),
               ("chart", "Issue breakdown", "Groups complaints into delivery, quality, price, service and more, with the share of each."),
               ("alert", "Churn alerts", "Flags customers who ask for refunds or say they will never buy again."),
               ("list", "Action plan", "Prioritised, practical fixes backed by your own numbers."),
               ("message", "Reply drafts", "Replies in each customer’s own language and script, ready to copy."),
               ("sparkles", "Ask AI", "Ask “What should we fix this month?” and get an answer from your data.")]),
    "how_eyebrow": ("যেভাবে কাজ করে", "How it works"), "how_h": ("তিন ধাপে ফলাফল", "Results in three steps"),
    "h1": ("Review দিন", "Upload reviews"), "h1d": ("CSV বা Excel ফাইল upload করুন, অথবা সরাসরি paste করুন।", "Upload a CSV or Excel export, or paste reviews directly."),
    "h2": ("AI বিশ্লেষণ", "AI analysis"), "h2d": ("ভাষা, মনোভাব, সমস্যা ও churn risk স্বয়ংক্রিয়ভাবে শনাক্ত হয়।",
                                              "Language, sentiment, issues and churn risk are detected automatically."),
    "h3": ("পদক্ষেপ নিন", "Take action"), "h3d": ("সবচেয়ে বড় সমস্যা, ঝুঁকিতে থাকা কাস্টমার ও প্রস্তুত reply দেখুন।",
                                             "See your biggest problem, at-risk customers and ready-to-send replies."),
    "cta_h": ("আপনার কাস্টমার কী বলছেন, আজই জানুন", "See what your customers are really saying"),
    "cta_d": ("নমুনা ডেটা দিয়ে এক মিনিটে চেষ্টা করুন।", "Try it in one minute with sample data."),
    "foot": ("© 2026 ReviewIQ · Built by Sanzida Siddike", "© 2026 ReviewIQ · Built by Sanzida Siddike"),
    "pv_reviews": ("Review", "Reviews"), "pv_pos": ("খুশি", "Positive"), "pv_risk": ("ঝুঁকিতে", "At risk"),
    "pv_issues": ("প্রধান সমস্যা", "Top issues"), "pv_live": ("লাইভ বিশ্লেষণ", "Live classification"),
    "pv_of": ("অভিযোগের মধ্যে", "of complaints"),
    "up_d": ("ফাইল দিন অথবা লিখে দিন। ভাষা AI নিজেই শনাক্ত করবে।", "Upload a file or paste text. The language is detected automatically."),
})

ICONS = {
    "languages": '<path d="m5 8 6 6"/><path d="m4 14 6-6 2-3"/><path d="M2 5h12"/><path d="M7 2h1"/><path d="m22 22-5-10-5 10"/><path d="M14 18h6"/>',
    "chart": '<path d="M3 3v18h18"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>',
    "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    "list": '<path d="m3 17 2 2 4-4"/><path d="m3 7 2 2 4-4"/><path d="M13 6h8"/><path d="M13 12h8"/><path d="M13 18h8"/>',
    "message": '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
    "sparkles": '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="M19 3v4"/><path d="M21 5h-4"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "github": '<path d="M15 22v-4a4.8 4.8 0 0 0-1-3.5c3 0 6-2 6-5.5.08-1.25-.27-2.48-1-3.5.28-1.15.28-2.35 0-3.5 0 0-1 0-3 1.5-2.64-.5-5.36-.5-8 0C6 2 5 2 5 2c-.3 1.15-.3 2.35 0 3.5A5.403 5.403 0 0 0 4 9c0 3.5 3 5.5 6 5.5-.39.49-.68 1.05-.85 1.65-.17.6-.22 1.23-.15 1.85v4"/><path d="M9 18c-4.51 2-5-2-7-2"/>',
}

def icon(name, size=18):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')

css3 = """
/* ---------- v3: professional SaaS ---------- */
.block-container {max-width: 1120px !important; padding-top: 1.6rem !important;}
.st-key-nav {padding: 4px 0 14px; border-bottom: 1px solid var(--line); margin-bottom: 8px;}
.navl {display: flex; align-items: center; gap: 30px;}
.navl .links {display: flex; gap: 22px;}
.navl .links a {font-size: 14.5px; font-weight: 500; text-decoration: none !important; color: var(--muted) !important;}
.navl .links a:hover {color: var(--txt) !important;}
.brand {font-size: 17px !important; letter-spacing: -.4px !important;}
.brand .logo {width: 26px !important; height: 26px !important; border-radius: 7px !important;}
.st-key-nav .stButton button {min-height: 36px !important; padding: 4px 14px !important; font-size: 14px;}
.st-key-nav [data-testid="stButtonGroup"] button {min-height: 32px !important; padding: 2px 10px !important;}
.st-key-nav [data-testid="stButtonGroup"] button p {font-size: 13px !important;}

.hero3 {padding: 6vh 0 0;}
.hero3 .h1 {color: var(--txt);}
.eyebrow {display: inline-flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 500; padding: 5px 12px 5px 6px;
  border-radius: 999px; border: 1px solid var(--line); background: var(--card);}
.eyebrow b {font-size: 11.5px; font-weight: 600; padding: 2px 8px; border-radius: 999px; background: var(--ac); color: #fff !important;}
.hero3 .h1 {font-size: 54px !important; font-weight: 700 !important; letter-spacing: -2.2px !important; line-height: 1.06 !important;
  margin: 22px 0 0 !important; padding: 0 !important;}
.hero3 .h1 .hl {display: block;}
.hero3 p {font-size: 18px; line-height: 1.6; margin: 20px 0 28px; max-width: 520px;}
.note {font-size: 13.5px; margin-top: 14px; display: flex; align-items: center; gap: 6px;}

/* product preview */
.pv {border: 1px solid var(--line); border-radius: 16px; background: var(--card); overflow: hidden; margin-top: 5vh;
  box-shadow: 0 1px 2px rgba(0,0,0,.04), 0 24px 48px -24px rgba(24,24,27,.22);}
.pv-bar {display: flex; align-items: center; gap: 6px; padding: 11px 14px; border-bottom: 1px solid var(--line); background: var(--bg2);}
.grid3 {background: var(--line) !important;}
.pv-bar i {width: 9px; height: 9px; border-radius: 50%; background: var(--line);}
.pv-bar span {margin-left: 10px; font-size: 12px; font-weight: 500;}
.pv-body {padding: 18px;}
.pv-main {border: 1px solid var(--line); border-left: 3px solid var(--neg); border-radius: 10px; padding: 14px 16px;}
.pv small {display: block; font-size: 12px; font-weight: 500;}
.pv-main b {display: block; font-size: 24px; font-weight: 700; letter-spacing: -.6px; margin-top: 2px;}
.pv-main b em {font-style: normal; color: var(--neg-txt) !important;}
.pv-kpis {display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin: 12px 0;}
.pv-kpis div {border: 1px solid var(--line); border-radius: 10px; padding: 10px 12px;}
.pv-kpis b {font-size: 19px; font-weight: 700; letter-spacing: -.4px;}
.pv-row {display: grid; grid-template-columns: 96px 1fr 38px; align-items: center; gap: 10px; font-size: 13px; margin: 8px 0;}
.pv-row .tr {height: 7px; border-radius: 99px; background: var(--bg2); overflow: hidden;}
.pv-row .tr i {display: block; height: 100%; background: var(--ac); border-radius: 99px;}
.pv-row b {font-weight: 600; text-align: right;}
.pv-rev {margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--line);}
.pv-rev q {display: block; quotes: none; font-size: 14.5px; font-weight: 500; margin: 6px 0 8px;}

/* trust strip */
.trust3 {display: flex; justify-content: space-between; flex-wrap: wrap; gap: 12px 24px; margin: 72px 0 0; padding: 22px 4px;
  border-top: 1px solid var(--line); border-bottom: 1px solid var(--line);}
.trust3 span {display: inline-flex; align-items: center; gap: 8px; font-size: 14.5px; font-weight: 500;}
.trust3 svg {color: var(--ac-txt);}

/* sections */
.sec3 {margin: 88px 0 30px; max-width: 620px;}
.sec3 small {display: block; font-size: 13.5px; font-weight: 600; color: var(--ac-txt) !important; margin-bottom: 10px;}
.sec3 h2 {font-size: 36px !important; font-weight: 700 !important; letter-spacing: -1.2px !important; line-height: 1.15 !important; margin: 0 !important; padding: 0 !important;}
.sec3 p {font-size: 17px; line-height: 1.6; margin: 12px 0 0;}
.grid3 {display: grid; grid-template-columns: repeat(3, 1fr); gap: 1px; background: var(--line); border: 1px solid var(--line);
  border-radius: 16px; overflow: hidden;}
.grid3 > div {background: var(--card); padding: 26px 24px;}
.grid3 .ico {width: 38px; height: 38px; border-radius: 10px; display: inline-flex; align-items: center; justify-content: center;
  border: 1px solid var(--line); color: var(--ac-txt) !important; margin-bottom: 18px;}
.grid3 b {display: block; font-size: 16.5px; font-weight: 600; margin-bottom: 6px;}
.grid3 p {font-size: 14.5px; line-height: 1.6; margin: 0;}
.steps3 {display: grid; grid-template-columns: repeat(3, 1fr); gap: 28px;}
.steps3 div {border-top: 2px solid var(--line); padding-top: 18px;}
.steps3 div:first-child {border-top-color: var(--ac);}
.steps3 span {font-size: 13px; font-weight: 600; color: var(--ac-txt) !important;}
.steps3 b {display: block; font-size: 17px; font-weight: 600; margin: 6px 0 6px;}
.steps3 p {font-size: 14.5px; line-height: 1.6; margin: 0;}
.st-key-card_cta {margin-top: 88px; padding: 44px 40px !important; text-align: center;}
.st-key-card_cta h2 {font-size: 30px !important; font-weight: 700 !important; letter-spacing: -1px !important; margin: 0 !important; padding: 0 !important;}
.st-key-card_cta p {font-size: 16.5px; margin: 10px 0 22px;}
.st-key-new_hdr {display: none !important;}
.foot3 {display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; margin-top: 56px;
  padding: 22px 0 6px; border-top: 1px solid var(--line); font-size: 13.5px;}
.foot3 a {display: inline-flex; align-items: center; gap: 6px; text-decoration: none !important;}

.pvsp {height: 5vh;}
@media (max-width: 640px) {
  .pvsp {height: 0; display: none;}
  .st-key-home_btn button [data-testid="stMarkdownContainer"] {display: none !important;}
  .st-key-home_btn button {padding: 0 10px !important; min-width: 40px;}
  .st-key-home_btn button span {margin: 0 !important;}
  .st-key-nav [data-testid="stColumn"]:has(.st-key-logo_btn) {flex: 0 0 auto !important; min-width: max-content !important;}
  .st-key-nav [data-testid="stColumn"]:has(.st-key-ui) {flex: 0 0 auto !important;}
  .stColumn:has(.pvsp) .stElementContainer:has(.pvsp) {display: none !important;}
  .navl .links, .st-key-signin, .st-key-nav_cta {display: none !important;}
  .st-key-nav [data-testid="stHorizontalBlock"] {flex-wrap: nowrap !important; gap: 8px;}
  .st-key-nav [data-testid="stColumn"] {min-width: 0 !important; width: auto !important; flex: 0 1 auto !important;}
  .st-key-nav [data-testid="stColumn"]:first-child {flex: 1 1 auto !important;}
  .st-key-nav [data-testid="stColumn"]:has(.st-key-signin), .st-key-nav [data-testid="stColumn"]:has(.st-key-nav_cta) {display: none !important;}
  .hero3 {padding-top: 4vh;}
  .hero3 .h1 .hl {display: inline;}
  .st-key-new_hdr {display: block !important;}
  .hero3 .h1 {font-size: 36px !important; letter-spacing: -1.2px !important;}
  .hero3 p {font-size: 16px;}
  .pv {margin-top: 28px;}
  .trust3 {margin-top: 44px; justify-content: flex-start;}
  .sec3 {margin-top: 60px;}
  .sec3 h2 {font-size: 27px !important;}
  .grid3, .steps3 {grid-template-columns: 1fr;}
  .st-key-card_cta {padding: 30px 20px !important; margin-top: 60px;}
  .st-key-card_cta h2 {font-size: 23px !important;}
}
"""
css3 += """
.st-key-logo_btn button[kind="secondary"], .st-key-logo_btn button {border: none !important; background: transparent !important; box-shadow: none !important; padding: 0 !important;
  min-height: 36px !important; justify-content: flex-start !important;}
.st-key-logo_btn button[kind="secondary"] p {white-space: nowrap; overflow: visible;font-size: 17.5px !important; font-weight: 700 !important; letter-spacing: -.4px;}
.st-key-logo_btn button::before {content: ""; flex: none; width: 26px; height: 26px; border-radius: 7px; margin-right: 9px;
  background: #4f46e5 url("data:image/svg+xml;utf8,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='white' stroke-width='3' stroke-linecap='round'%3E%3Cpath d='M5 20V13'/%3E%3Cpath d='M12 20V5'/%3E%3Cpath d='M19 20v-9'/%3E%3C/svg%3E") center / 14px no-repeat;}
.dlegend {display: flex; justify-content: center; gap: 6px 20px; flex-wrap: wrap; margin-top: -6px;}
.dlegend .lg {display: inline-flex; align-items: center; gap: 7px; font-size: 14px;}
.dlegend .lg b {font-weight: 700;}
.dlegend .lg em {font-style: normal; font-size: 12.5px; opacity: .7;}
[data-testid="stIFrame"], iframe {border: none !important; color-scheme: normal;}
"""
st.markdown(f"<{tag}>{css3}</{tag}>", unsafe_allow_html=True)

# ======================= AI chat =======================
def chat_answer(q, res, S):
    """Review গুলো দেখে মালিকের প্রশ্নের উত্তর দেয়"""
    if client is None:
        top = S["prob"].index[0] if len(S["prob"]) else None
        lines = [t("chat_demo"), "",
                 f"- {t('k_total')}: {S['n']} · {t('k_pos')} {pct(S['pos'], S['n'])}% · {t('k_neg')} {pct(S['neg'], S['n'])}%"]
        if top:
            lines.append(f"- {t('main_label')}: {topic_name(top, False)} ({pct(S['prob'][top], S['comp_n'])}%)")
        lines.append(f"- {t('k_risk')}: {S['risk']}")
        return "\n".join(lines)
    rows = []
    for _, r in res.head(150).iterrows():
        rows.append(f"- [{r['sentiment']} | {', '.join(r['problems']) or '-'} | risk {r['churn_risk']}] "
                    f"{(r['_cust'] + ': ') if r['_cust'] else ''}{r['_text'][:170]}")
    system = ("You are ReviewIQ, a professional customer-insight assistant for a business"
              f"{(' called ' + st.session_state.biz_name) if st.session_state.biz_name else ''}. "
              "Answer the owner's question using ONLY the review data below. Be concise and practical (max about 120 words), "
              "use numbers, bullet points when helpful, and quote 1-2 real reviews when useful. "
              "Reply in the SAME language the owner writes in: Bangla script (formal আপনি tone), English, or Banglish. "
              "If the data cannot answer the question, say so honestly.\n\n"
              f"SUMMARY:\n{facts_text(res, S)}\n\nREVIEWS:\n" + "\n".join(rows))
    msgs = [{"role": "system", "content": system}]
    msgs += [{"role": m["role"], "content": m["content"]} for m in st.session_state.chat[-6:]]
    msgs.append({"role": "user", "content": q})
    try:
        return llm(messages=msgs, temperature=0.4).strip()
    except Exception:
        return t("err")

def stepper(cur):
    html = ""
    for i, name in enumerate([t("s1"), t("s2"), t("s3")], 1):
        cls = "on" if i == cur else ("done" if i < cur else "")
        html += f'<div class="stp {cls}"><span>{"✓" if i < cur else i}</span>{name}</div>' + ('<div class="sep"></div>' if i < 3 else "")
    st.markdown(f'<div class="stepper">{html}</div>', unsafe_allow_html=True)

def sec(title, sub=""):
    st.markdown(f'<p class="sec">{title}</p>' + (f'<p class="sec-d">{sub}</p>' if sub else ""), unsafe_allow_html=True)

def sent_pill(s):
    cls = {"positive": "grn", "neutral": "", "negative": "red"}[s]
    return f'<span class="pill {cls}">{sent_name(s)}</span>'

def avatar(name):
    name = str(name or "?").strip()
    ini = "".join(w[0] for w in name.split()[:2]).upper() or "?"
    return f'<span class="av">{ini}</span>'

def start():
    st.session_state.stage = "upload"
    st.session_state.res = None

def load_sample():
    st.session_state.raw = pd.read_csv(Path(__file__).parent / "sample_reviews.csv", encoding="utf-8-sig")
    st.session_state.src = "sample_reviews.csv"
    st.session_state.biz_name = st.session_state.biz_name or "Rina's Fashion"
    st.session_state.stage = "upload"
    st.session_state.res = None

def reset():
    for k in ("raw", "res", "plan"):
        st.session_state[k] = None
    st.session_state.replies, st.session_state.report, st.session_state.chat = {}, {}, []
    st.session_state.src = ""
    st.session_state.up_id += 1
    st.session_state.stage = "upload"

def go_home():
    st.session_state.stage = "landing"

def go_results():
    st.session_state.stage = "results"

def sign_in():
    st.toast(t("soon"))

# ======================= Landing: swipe করা যায় এমন slider =======================
def landing_carousel():
    """Hero এর পাশে ৫ ধাপের interactive preview: তীর, dot, ফোনে swipe, নিজে নিজে চলে"""
    import streamlit.components.v1 as components
    dk = is_dark()
    c = C
    card, line, txt, mut, bg2 = c["card"], ("rgba(255,255,255,.10)" if dk else "#e1e4ef"), c["txt"], c["muted"], c["bg2"]
    red_bg, red_txt, grn_bg, grn_txt, ac_soft, ac_txt = c["red_bg"], c["red_txt"], c["grn_bg"], c["grn_txt"], c["ac_soft"], c["ac_txt"]
    tn = lambda k: topic_name(k, False)
    L = (lambda b, e: b if bn_ui() else e)
    slides = [
        (L("সবচেয়ে বড় সমস্যা", "Biggest problem"),
         f'<div class="big">{tn("delivery")} <em>71%</em></div><p>{L("অভিযোগের মধ্যে", "of all complaints")}</p>'
         + "".join(f'<div class="row"><span>{tn(k)}</span><div class="tr"><i style="width:{v}%;opacity:{1 if n == 0 else .45}"></i></div>'
                   f'<b>{v}%</b></div>' for n, (k, v) in enumerate([("delivery", 71), ("quality", 24), ("service", 21), ("price", 16)]))),
        (L("কাস্টমারের মনোভাব", "Customer mood"),
         '<div class="donut"><svg viewBox="0 0 42 42" width="150" height="150">'
         f'<circle cx="21" cy="21" r="15.9" fill="none" stroke="{bg2}" stroke-width="5"/>'
         f'<circle cx="21" cy="21" r="15.9" fill="none" stroke="{c["pos"]}" stroke-width="5" stroke-dasharray="36 64" stroke-dashoffset="25"/>'
         f'<circle cx="21" cy="21" r="15.9" fill="none" stroke="{c["neu"]}" stroke-width="5" stroke-dasharray="19 81" stroke-dashoffset="89"/>'
         f'<circle cx="21" cy="21" r="15.9" fill="none" stroke="{c["neg"]}" stroke-width="5" stroke-dasharray="45 55" stroke-dashoffset="70"/>'
         f'<text x="21" y="22" text-anchor="middle" font-size="7" font-weight="700" fill="{txt}">59</text>'
         f'<text x="21" y="27" text-anchor="middle" font-size="2.6" fill="{mut}">reviews</text></svg>'
         f'<div class="leg"><span><i style="background:{c["pos"]}"></i>{L("খুশি", "Positive")} <b>36%</b></span>'
         f'<span><i style="background:{c["neu"]}"></i>{L("মিশ্র", "Neutral")} <b>19%</b></span>'
         f'<span><i style="background:{c["neg"]}"></i>{L("অখুশি", "Negative")} <b>46%</b></span></div></div>'),
        (L("সপ্তাহ অনুযায়ী trend", "Weekly trend"),
         '<svg viewBox="0 0 300 120" width="100%" height="150" preserveAspectRatio="none">'
         f'<path d="M0,95 C40,90 60,70 100,60 S170,40 200,30 S260,22 300,18" fill="none" stroke="{c["neg"]}" stroke-width="3"/>'
         f'<path d="M0,60 C40,58 60,72 100,75 S170,80 200,78 S260,84 300,82" fill="none" stroke="{c["pos"]}" stroke-width="3"/></svg>'
         f'<p class="note"><b style="color:{c["neg"]}">{L("অখুশি review বাড়ছে", "Negative reviews are rising")}</b> · '
         f'{L("ডেলিভারির অভিযোগ শেষ ৩ সপ্তাহে বেশি", "delivery complaints grew in the last 3 weeks")}</p>'),
        (L("চলে যেতে পারেন এমন কাস্টমার", "Customers who may leave"),
         "".join(f'<div class="cust"><span class="av">{ini}</span><div><b>{nm}</b><q>{q}</q>'
                 f'<span class="pill red">{L("চলে যেতে পারে", "May leave")}</span></div></div>'
                 for ini, nm, q in [("SH", "Sabbir Hossain", "Ar kinbo na apnader theke."),
                                    ("NC", "Nadia Chowdhury", "আমার অর্ডার ১২ দিনেও আসেনি। টাকা ফেরত চাই।")])),
        (L("Action plan ও reply", "Action plan and reply"),
         f'<div class="act"><span class="pill red">1</span><b>{L("ডেলিভারি দ্রুত করুন", "Speed up delivery")}</b></div>'
         f'<div class="act"><span class="pill">2</span><b>{L("ছবির মতো পণ্য দিন", "Match product photos")}</b></div>'
         f'<div class="reply"><small>{L("তৈরি reply (Banglish)", "Ready reply (Banglish)")}</small>'
         'Hi Sabbir, apnar oshubidhar jonno amra khub dukkhito. Inbox e order number ta din, aajkei solution janabo.</div>'),
    ]
    body = "".join(f'<section class="s"><div class="step">{n + 1} / {len(slides)} · {h}</div>{b}</section>'
                   for n, (h, b) in enumerate(slides))
    dots = "".join(f'<button class="d" data-i="{i}" aria-label="slide {i + 1}"></button>' for i in range(len(slides)))
    html = f"""
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Noto+Sans+Bengali:wght@400;600;700&display=swap" rel="stylesheet">
<style>
*{{box-sizing:border-box;margin:0;padding:0}} body{{padding:2px 2px 34px;background:transparent;font-family:Inter,'Noto Sans Bengali',sans-serif;color:{txt}}}
.pv{{border:1px solid {line};border-radius:18px;background:{card};overflow:hidden;box-shadow:0 24px 48px -24px rgba(30,27,75,.35)}}
.bar{{display:flex;align-items:center;gap:6px;padding:11px 14px;border-bottom:1px solid {line};background:{bg2};font-size:12px;font-weight:500}}
.bar i{{width:9px;height:9px;border-radius:50%;background:{line}}} .bar span{{margin-left:8px}}
.bar .live{{margin-left:auto;color:{grn_txt};display:flex;align-items:center;gap:6px}}
.bar .live:before{{content:"";width:7px;height:7px;border-radius:50%;background:{c["pos"]};animation:p 1.6s infinite}}
@keyframes p{{50%{{opacity:.3}}}}
.track{{display:flex;overflow-x:auto;scroll-snap-type:x mandatory;scroll-behavior:smooth;scrollbar-width:none}}
.track::-webkit-scrollbar{{display:none}}
.s{{flex:0 0 100%;scroll-snap-align:start;padding:20px 22px;height:290px}}
.step{{font-size:12.5px;font-weight:600;color:{ac_txt};margin-bottom:14px}}
.big{{font-size:34px;font-weight:700;letter-spacing:-1px}} .big em{{font-style:normal;color:{red_txt}}}
p{{font-size:13.5px;color:{mut};margin:2px 0 16px}} .note{{margin-top:12px;line-height:1.5}}
.row{{display:grid;grid-template-columns:90px 1fr 40px;align-items:center;gap:10px;font-size:13.5px;margin:10px 0}}
.tr{{height:8px;border-radius:99px;background:{bg2};overflow:hidden}} .tr i{{display:block;height:100%;border-radius:99px;background:#4f46e5}}
.row b{{text-align:right}}
.donut{{display:flex;align-items:center;gap:26px}} .donut svg{{transform:rotate(0deg)}}
.leg{{display:flex;flex-direction:column;gap:12px;font-size:14px}} .leg i{{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:8px}}
.leg b{{margin-left:6px}}
.cust{{display:flex;gap:12px;padding:12px 0;border-bottom:1px solid {line}}} .cust:last-child{{border:none}}
.av{{flex:none;width:36px;height:36px;border-radius:50%;background:{ac_soft};color:{ac_txt};display:flex;align-items:center;justify-content:center;font-weight:600;font-size:13px}}
.cust b{{font-size:14px}} .cust q{{display:block;quotes:none;font-size:13.5px;margin:3px 0 6px}}
.pill{{display:inline-block;font-size:11.5px;font-weight:500;padding:2px 8px;border-radius:6px;background:{bg2}}}
.pill.red{{background:{red_bg};color:{red_txt}}}
.act{{display:flex;align-items:center;gap:10px;margin:0 0 10px;font-size:14.5px}}
.reply{{margin-top:14px;padding:12px 14px;border-radius:12px;background:{ac_soft};font-size:13.5px;line-height:1.55}}
.reply small{{display:block;font-size:11.5px;font-weight:600;color:{ac_txt};margin-bottom:4px}}
.nav{{display:flex;align-items:center;justify-content:space-between;padding:10px 14px;border-top:1px solid {line}}}
.dots{{display:flex;gap:6px}} .d{{width:7px;height:7px;border-radius:99px;border:none;background:{line};cursor:pointer;transition:all .25s}}
.d.on{{width:22px;background:#4f46e5}}
.arr{{display:flex;gap:6px}} .arr button{{width:32px;height:32px;border-radius:9px;border:1px solid {line};background:{card};color:{txt};cursor:pointer;font-size:15px}}
.arr button:hover{{border-color:#4f46e5}}
</style>
<div class="pv"><div class="bar"><i></i><i></i><i></i><span>ReviewIQ · Rina's Fashion</span><span class="live">{L("লাইভ", "Live")}</span></div>
<div class="track" id="t">{body}</div>
<div class="nav"><div class="dots">{dots}</div><div class="arr"><button id="pv">&#8592;</button><button id="nx">&#8594;</button></div></div></div>
<script>
const t=document.getElementById('t'), ds=[...document.querySelectorAll('.d')], n=ds.length; let i=0, timer;
function go(k){{i=(k+n)%n; t.scrollTo({{left:i*t.clientWidth}}); mark();}}
function mark(){{ds.forEach((d,j)=>d.classList.toggle('on',j===i));}}
t.addEventListener('scroll',()=>{{const k=Math.round(t.scrollLeft/t.clientWidth); if(k!==i){{i=k; mark();}}}});
ds.forEach((d,j)=>d.onclick=()=>{{go(j); reset();}});
document.getElementById('nx').onclick=()=>{{go(i+1); reset();}}; document.getElementById('pv').onclick=()=>{{go(i-1); reset();}};
function reset(){{clearInterval(timer); timer=setInterval(()=>go(i+1),4500);}}
mark(); reset();
</script>"""
    components.html(html, height=440)

# ======================= Navigation bar =======================
LOGO = ('<span class="logo"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="3" '
        'stroke-linecap="round"><path d="M5 20V13"/><path d="M12 20V5"/><path d="M19 20v-9"/></svg></span>')
landing = st.session_state.stage == "landing"
links = (f'<div class="links"><a href="#features">{t("nav_features")}</a><a href="#how">{t("nav_how")}</a></div>'
         if landing else "")
if bn_ui():
    st.markdown(f"<{tag}>.hero3 .h1 {{letter-spacing: -.8px !important; line-height: 1.22 !important; font-size: 46px !important;}}"
                f"@media (max-width:640px) {{.hero3 .h1 {{font-size: 32px !important;}}}}</{tag}>", unsafe_allow_html=True)
nav = st.container(key="nav").columns([3.7, 1.6, 0.5, 1.15, 1.75], vertical_alignment="center")
with nav[0]:
    b0, b1 = st.columns([1.35, 3], vertical_alignment="center")
    b0.button("ReviewIQ", key="logo_btn", on_click=go_home, help=t("home"))
    b1.markdown(f'<div class="navl">{links}</div>', unsafe_allow_html=True)
with nav[1]:
    st.segmented_control("lang", ["English", "বাংলা"], key="ui", label_visibility="collapsed")
nav[2].button("", key="theme_btn", icon=":material/light_mode:" if is_dark() else ":material/dark_mode:",
              on_click=toggle_theme, help="Light / Dark")
if landing:
    nav[3].button(t("signin"), key="signin", on_click=sign_in, width="stretch")
else:
    nav[3].button(t("home"), key="home_btn", icon=":material/home:", on_click=go_home, width="stretch")
if landing and st.session_state.res is not None:
    nav[4].button(t("back_res"), key="nav_cta", type="primary", icon=":material/insights:", on_click=go_results, width="stretch")
elif landing:
    nav[4].button(t("get_started"), key="nav_cta", type="primary", on_click=start, width="stretch")
elif st.session_state.res is None:
    nav[4].button(t("view_demo"), key="nav_cta", on_click=load_sample, width="stretch")
else:
    nav[4].button(t("new"), key="nav_cta", type="primary", icon=":material/add:", on_click=reset, width="stretch")

# ======================= ১. Landing page =======================
if landing:
    left, right = st.columns([1.05, 1], gap="large")
    with left:
        st.markdown(f'<div class="hero3"><span class="eyebrow"><b>New</b>{t("eyebrow").split("·")[-1].strip()}</span>'
                    f'<div class="h1">{t("hero_a")} <span class="hl">{t("hero_b")}</span></div><p>{t("tagline")}</p></div>',
                    unsafe_allow_html=True)
        b1, b2, _ = st.columns([1, 1.15, 0.4])
        b1.button(t("get_started"), key="hero_start", type="primary", on_click=start, width="stretch",
                  icon=":material/arrow_forward:")
        b2.button(t("view_demo"), key="hero_demo", on_click=load_sample, width="stretch", icon=":material/play_circle:")
        st.markdown(f'<div class="note">{icon("check", 15)}{t("note")}</div>', unsafe_allow_html=True)
    with right:
        st.markdown('<div class="pvsp"></div>', unsafe_allow_html=True)
        landing_carousel()

    trust = "".join(f'<span>{icon("check", 16)}{x}</span>' for x in t("trust"))
    st.markdown(f'<div class="trust3">{trust}</div>', unsafe_allow_html=True)

    feats = "".join(f'<div><span class="ico">{icon(ic, 19)}</span><b>{a}</b><p>{b}</p></div>' for ic, a, b in t("feats"))
    st.markdown(f'<div class="sec3" id="features"><small>{t("feat_eyebrow")}</small><h2>{t("feat_h")}</h2><p>{t("feat_d")}</p></div>'
                f'<div class="grid3">{feats}</div>', unsafe_allow_html=True)

    steps = "".join(f'<div><span>0{i}</span><b>{t(f"h{i}")}</b><p>{t(f"h{i}d")}</p></div>' for i in (1, 2, 3))
    st.markdown(f'<div class="sec3" id="how"><small>{t("how_eyebrow")}</small><h2>{t("how_h")}</h2></div>'
                f'<div class="steps3">{steps}</div>', unsafe_allow_html=True)

    with st.container(key="card_cta"):
        st.markdown(f'<h2>{t("cta_h")}</h2><p>{t("cta_d")}</p>', unsafe_allow_html=True)
        _, c1, c2, _ = st.columns([1.2, 1, 1, 1.2])
        c1.button(t("get_started"), key="cta_start", type="primary", on_click=start, width="stretch")
        c2.button(t("view_demo"), key="cta_demo", on_click=load_sample, width="stretch")

    st.markdown(f'<div class="foot3"><div class="brand">{LOGO}ReviewIQ</div><span>{t("foot")}</span>'
                f'<a href="https://github.com/sanzida-siddike" target="_blank">{icon("github", 15)}GitHub</a></div>',
                unsafe_allow_html=True)
    st.stop()

# ======================= ২. Review দেওয়া =======================
if st.session_state.res is None or st.session_state.stage == "upload":
    raw = st.session_state.raw
    stepper(2 if raw is not None else 1)
    st.markdown(f'<p class="page-h">{t("up_h")}</p><p class="page-d">{t("up_d")}</p>', unsafe_allow_html=True)
    if client is None:
        st.caption(t("demo"))
    with st.container(key="card_input"):
        tab_u, tab_p, tab_s = st.tabs([t("upload"), t("paste"), t("sample")])
        with tab_u:
            f = st.file_uploader("CSV / Excel", type=["csv", "xlsx", "xls"], key=f"up{st.session_state.up_id}",
                                 label_visibility="collapsed")
            if f is not None and st.session_state.src != f.name:
                try:
                    st.session_state.raw, st.session_state.src = read_file(f), f.name
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
        with tab_p:
            txt = st.text_area("reviews", height=150, placeholder=t("paste_ph"), label_visibility="collapsed")
            if st.button(t("use_paste"), disabled=not txt.strip()):
                rows = [l.strip() for l in txt.splitlines() if l.strip()]
                st.session_state.raw, st.session_state.src = pd.DataFrame({"review": rows}), "pasted"
                st.rerun()
        with tab_s:
            st.markdown(f'<p class="sec-d">{t("sample_d")}</p>', unsafe_allow_html=True)
            st.button(t("load_sample"), on_click=load_sample)

    if raw is not None and len(raw):
        cols = list(raw.columns)
        none = t("none")
        g_text = guess(cols, raw, ["review", "comment", "text", "feedback", "message", "মতামত", "মন্তব্য"], text=True)
        if g_text is None:
            st.error(t("no_col"))
            st.stop()
        g_cust = guess(cols, raw, ["customer", "name", "user", "author", "নাম"])
        g_date = guess(cols, raw, ["date", "time", "তারিখ", "created"])
        g_lab = guess(cols, raw, ["label", "true", "actual", "sentiment"])
        n_ok = min(len(raw), MAX_REVIEWS)
        st.markdown(f'<div style="height:10px"></div><p class="ok"><b>✓</b> {t("ready").format(n=n_ok)} · {st.session_state.src}</p>',
                    unsafe_allow_html=True)
        with st.expander(t("adv")):
            c1, c2 = st.columns(2)
            text_col = c1.selectbox(t("col_text"), cols, index=cols.index(g_text))
            opts = [none] + cols
            cust_col = c2.selectbox(t("col_cust"), opts, index=opts.index(g_cust) if g_cust in cols else 0)
            c3, c4 = st.columns(2)
            date_col = c3.selectbox(t("col_date"), opts, index=opts.index(g_date) if g_date in cols else 0)
            lab_col = c4.selectbox(t("col_label"), opts, index=opts.index(g_lab) if g_lab in cols else 0)
            st.session_state.biz_name = st.text_input(t("biz"), value=st.session_state.biz_name, placeholder="Rina's Fashion")
            st.dataframe(raw.head(5), width="stretch", hide_index=True)
        if st.button(t("analyze"), type="primary", icon=":material/auto_awesome:", width="stretch"):
            df = raw[raw[text_col].fillna("").astype(str).str.strip() != ""].reset_index(drop=True)
            if len(df) > MAX_REVIEWS:
                st.info(t("limit").format(n=MAX_REVIEWS))
                df = df.head(MAX_REVIEWS)
            res, failed = analyze(df, text_col)
            res["_cust"] = df[cust_col].astype(str) if cust_col != none else ""
            res["_date"] = pd.to_datetime(df[date_col], errors="coerce") if date_col != none else pd.NaT
            res["_label"] = df[lab_col].astype(str).str.lower().str.strip() if lab_col != none else ""
            st.session_state.res = res
            st.session_state.stage = "results"
            st.session_state.plan, st.session_state.replies, st.session_state.chat = None, {}, []
            st.session_state.report = {}
            st.session_state.used_ai = client is not None and not failed
            if failed:
                st.session_state.warn = t("err")
            st.rerun()
    st.markdown(f'<div class="foot">{t("foot")}</div>', unsafe_allow_html=True)
    st.stop()

# ======================= ৩. ফলাফল =======================
res = st.session_state.res
S = stats(res)
stepper(3)
h1, h2 = st.columns([4, 1.3], vertical_alignment="bottom")
h1.markdown(f'<p class="page-h">{t("res_h")}</p><p class="page-d" style="margin:0">{S["n"]} reviews · {st.session_state.src}</p>',
            unsafe_allow_html=True)
h2.button(t("new"), key="new_hdr", icon=":material/add:", on_click=reset, width="stretch")
if not st.session_state.get("used_ai"):
    st.caption(t("demo") if client is None else st.session_state.get("warn", ""))
st.markdown('<div style="height:14px"></div>', unsafe_allow_html=True)

# ---------- মূল উত্তর ----------
if len(S["prob"]):
    tp = S["prob"].index[0]
    share = pct(S["prob"].iloc[0], S["comp_n"])
    extra_line = ""
    r = rising_issue(res)
    if r:
        extra_line = " " + t("rising").format(t=topic_name(r[0], False), x=r[1])
    nxt = FALLBACK_PLAN.get(tp, (("কাস্টমারের সাথে কথা বলো", "Talk to these customers"),))[0][0 if bn_ui() else 1]
    if st.session_state.plan:
        nxt = st.session_state.plan[0].get("title", nxt)
    st.markdown(f'<div class="main-card"><span class="pill red">{t("main_label")}</span>'
                f'<div class="big">{topic_name(tp, False)} · <em>{share}%</em></div>'
                f'<p>{t("main_p").format(p=share, t=topic_name(tp, False))}{extra_line}</p>'
                f'<div class="next">{t("next")}: <b>{nxt}</b></div></div>', unsafe_allow_html=True)
else:
    st.markdown(f'<div class="main-card" style="border-left-color:var(--grn-txt)"><div class="big">{t("no_neg")}</div></div>',
                unsafe_allow_html=True)

st.markdown('<div style="height:14px"></div>', unsafe_allow_html=True)
k = st.container(key="kpis").columns(4)
tiles = [(t("k_total"), S["n"], st.session_state.src[:22]),
         (t("k_pos"), f"{pct(S['pos'], S['n'])}%", f"{S['pos']} reviews"),
         (t("k_neg"), f"{pct(S['neg'], S['n'])}%", f"{S['neg']} reviews"),
         (t("k_risk"), S["risk"], t("k_risk_d"))]
for n, (col, (a, b, c)) in enumerate(zip(k, tiles)):
    with col.container(key=f"card_k{n}"):
        st.markdown(f'<div class="kpi"><small>{a}</small><b>{b}</b><em>{c}</em></div>', unsafe_allow_html=True)

st.markdown('<div style="height:18px"></div>', unsafe_allow_html=True)
tab_o, tab_c, tab_ai, tab_r = st.tabs([t("t_over"), f"{t('t_cust')} ({S['risk']})", t("t_chat"), t("t_rep")])

# ---------- সারাংশ ----------
with tab_o:
    a, b = st.columns([1, 1.45])
    with a.container(key="card_mood"):
        sec(t("mood_h"))
        st.plotly_chart(chart_donut(S), width="stretch", config=CFG)
        st.markdown(f'<div class="dlegend">{donut_legend(S)}</div>', unsafe_allow_html=True)
    with b.container(key="card_prob"):
        sec(t("top_prob"), t("top_prob_d"))
        if len(S["prob"]):
            st.plotly_chart(chart_problems(S), width="stretch", config=CFG)
        else:
            st.write(t("no_neg"))

    d = weekly(res)
    if d is not None and d["week"].nunique() >= 2:
        with st.container(key="card_trend"):
            sec(t("trend"), t("trend_d"))
            st.plotly_chart(chart_trend(d), width="stretch", config=CFG)

    a, b = st.columns(2)
    with a.container(key="card_praise"):
        sec(t("praise"))
        chips = "".join(f'<span class="pill grn">{topic_name(k_, False)} · {v}</span>' for k_, v in S["praise"].head(6).items())
        st.markdown(f'<div class="chips">{chips or "-"}</div>', unsafe_allow_html=True)
    with b.container(key="card_lang"):
        sec(t("langmix"))
        chips = "".join(f'<span class="pill">{lang_name(k_)} · {pct(v, S["n"])}%</span>' for k_, v in S["lang"].items())
        st.markdown(f'<div class="chips">{chips}</div>', unsafe_allow_html=True)

    st.markdown('<div style="height:18px"></div>', unsafe_allow_html=True)
    sec(t("plan_h"), t("plan_d"))
    if st.button(t("remake") if st.session_state.plan else t("make_plan"), icon=":material/auto_awesome:",
                 type="secondary" if st.session_state.plan else "primary"):
        with st.spinner("..."):
            st.session_state.plan = make_plan(res, S)
            st.session_state.plan_bn = bn_ui()
        st.rerun()
    prio = t("prio")
    for n, a_ in enumerate(st.session_state.plan or [], 1):
        p = a_.get("priority", "medium")
        cls = "red" if p == "high" else ("amb" if p == "medium" else "grn")
        steps_html = "".join(f"<li>{s}</li>" for s in a_.get("steps", []))
        with st.container(key=f"card_p{n}"):
            st.markdown(f'<div class="plan"><div class="head"><span class="pill {cls}">{n}. {prio.get(p, p)}</span>'
                        f'<span class="pill ind">{topic_name(a_.get("problem", "other"), False)}</span></div>'
                        f'<b>{a_.get("title", "")}</b><p>{a_.get("why", "")}</p><ul>{steps_html}</ul>'
                        f'<p style="margin-top:8px"><span class="pill grn">{t("impact")}</span> {a_.get("impact", "")}</p></div>',
                        unsafe_allow_html=True)

# ---------- রাগী কাস্টমার + reply ----------
with tab_c:
    sec(t("alert_h"), t("alert_d"))
    risky = res[res["churn_risk"] == "high"]
    if risky.empty:
        st.success(t("no_alert"))
    else:
        c1, c2 = st.columns(2)
        if c1.button(t("bulk_btn"), icon=":material/bolt:", width="stretch"):
            bar = st.progress(0.0)
            for n, (i, r) in enumerate(risky.iterrows(), 1):
                if i not in st.session_state.replies:
                    st.session_state.replies[i] = make_reply(r)
                bar.progress(n / len(risky))
            bar.empty()
        done = {i: v for i, v in st.session_state.replies.items() if i in res.index}
        if done:
            table = pd.DataFrame({"customer": [res.loc[i, "_cust"] for i in done],
                                  "review": [res.loc[i, "_text"] for i in done], "reply": list(done.values())})
            c2.download_button(t("dl_replies"), table.to_csv(index=False).encode("utf-8-sig"), "reviewiq_replies.csv",
                               "text/csv", icon=":material/download:", width="stretch")
    for i, r in risky.iterrows():
        with st.container(key=f"card_a{i}"):
            when = r["_date"].strftime("%d %b") if pd.notna(r.get("_date")) else ""
            ch = r.get("channel", "") if "channel" in res else ""
            pills = f'<span class="pill red">{t("risk_pill")}</span>' + "".join(
                f'<span class="pill amb">{topic_name(p, False)}</span>' for p in r["problems"])
            meta = " · ".join(x for x in [str(ch), when, lang_name(r["language"])] if x and x != "nan")
            st.markdown(f'<div class="acard">{avatar(r.get("_cust"))}<div class="body"><div class="who">{r.get("_cust") or "—"}</div>'
                        f'<div class="meta">{meta}</div><q>{r["_text"]}</q><div class="chips">{pills}</div></div></div>',
                        unsafe_allow_html=True)
            if i in st.session_state.replies:
                st.code(st.session_state.replies[i], language=None, wrap_lines=True)
            elif st.button(t("write_reply"), key=f"ar{i}", icon=":material/edit:"):
                with st.spinner("..."):
                    st.session_state.replies[i] = make_reply(r)
                st.rerun()

    with st.expander(t("other_reply")):
        pool = res[res["sentiment"] != "positive"]
        pool = pool if len(pool) else res
        labels = {i: f"{(r['_cust'] + ': ') if r['_cust'] else ''}{r['_text'][:70]}" for i, r in pool.iterrows()}
        c1, c2 = st.columns([3, 1.2])
        pick = c1.selectbox(t("pick"), list(labels), format_func=lambda i: labels[i])
        tone = c2.selectbox(t("tone"), t("tones"))
        if st.button(t("write_reply"), key="pick_reply", type="primary", icon=":material/edit:"):
            with st.spinner("..."):
                st.session_state.replies[pick] = make_reply(res.loc[pick], formal=tone in ("ফরমাল", "Formal"))
        if pick in st.session_state.replies:
            st.code(st.session_state.replies[pick], language=None, wrap_lines=True)

# ---------- AI কে জিজ্ঞেস ----------
with tab_ai:
    sec(t("chat_h"), t("chat_d"))
    qs = t("chat_q")
    qc = st.columns(len(qs))
    asked = None
    for n, (col, q) in enumerate(zip(qc, qs)):
        if col.button(q, key=f"q{n}", width="stretch"):
            asked = q
    box = st.container(key="card_chat")
    with box:
        if not st.session_state.chat:
            st.markdown(f'<p class="sec-d" style="margin:0">{t("chat_empty")}</p>', unsafe_allow_html=True)
        for m in st.session_state.chat:
            with st.chat_message(m["role"], avatar=":material/person:" if m["role"] == "user" else ":material/auto_awesome:"):
                st.markdown(m["content"])
    typed = st.chat_input(t("chat_ph"), key="chat_in")
    q = typed or asked
    if q:
        with st.spinner("..."):
            ans = chat_answer(q, res, S)
        st.session_state.chat += [{"role": "user", "content": q}, {"role": "assistant", "content": ans}]
        st.rerun()

# ---------- Report ----------
with tab_r:
    sec(t("rep_h"), t("rep_d"))
    c1, c2 = st.columns([1.3, 2], vertical_alignment="bottom")
    rl = c1.segmented_control(t("rep_lang"), ["বাংলা", "English"], default="বাংলা" if bn_ui() else "English", key="rep_lang")
    rl = rl or "English"
    if c2.button(t("make_rep"), type="primary", icon=":material/description:"):
        with st.spinner("..."):
            st.session_state.report[rl] = make_report(res, S, rl)
            try:
                st.session_state.report["pdf_" + rl] = build_pdf(res, S, rl)
            except Exception as e:
                st.session_state.report["pdf_" + rl] = None
                st.warning(f"PDF: {e}")
    md = st.session_state.report.get(rl)
    if md:
        d0, d1, d2 = st.columns(3)
        pdf_bytes = st.session_state.report.get("pdf_" + rl)
        if pdf_bytes:
            d0.download_button(t("dl_pdf"), pdf_bytes, f"ReviewIQ_report_{'en' if rl == 'English' else 'bn'}.pdf",
                               "application/pdf", icon=":material/picture_as_pdf:", type="primary", width="stretch")
        d1.download_button(t("dl_md"), md.encode("utf-8"), f"ReviewIQ_report_{'en' if rl == 'English' else 'bn'}.md",
                           "text/markdown", icon=":material/download:", width="stretch")
        with st.container(key="card_report_box"):
            st.markdown(md)
        d2.download_button(t("dl_xlsx"), to_excel(res, S), "ReviewIQ_results.xlsx", icon=":material/table:",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")

    with st.expander(t("all_rev")):
        c1, c2, c3 = st.columns(3)
        fs = c1.multiselect(t("filter_s"), list(SENT), format_func=sent_name)
        fi = c2.multiselect(t("filter_i"), list(TOPICS), format_func=lambda k_: topic_name(k_, False))
        fl = c3.multiselect(t("filter_l"), list(res["language"].unique()), format_func=lang_name)
        q = st.text_input(t("search"), placeholder="delivery, refund, ডেলিভারি ...")
        d = res
        if fs:
            d = d[d["sentiment"].isin(fs)]
        if fi:
            d = d[d["problems"].apply(lambda l: any(k_ in l for k_ in fi))]
        if fl:
            d = d[d["language"].isin(fl)]
        if q:
            d = d[d["_text"].str.contains(q, case=False, regex=False)]
        show = pd.DataFrame({"review": d["_text"], "sentiment": d["sentiment"].map(sent_name),
                             "problems": d["problems"].apply(lambda l: ", ".join(topic_name(k_, False) for k_ in l)),
                             "risk": d["churn_risk"], "language": d["language"].map(lang_name), "customer": d["_cust"]})
        st.caption(f"{len(d)} / {len(res)}")
        st.dataframe(show, width="stretch", hide_index=True, height=420,
                     column_config={"review": st.column_config.TextColumn(width="large")})

    lab = res["_label"] if "_label" in res else pd.Series(dtype=str)
    valid = lab.isin(SENT.keys()) if len(lab) else pd.Series(dtype=bool)
    if len(lab) and valid.sum() >= 5:
        st.markdown('<div style="height:18px"></div>', unsafe_allow_html=True)
        sec(t("acc_h"), t("acc_d"))
        v = res[valid]
        cols = st.columns(4)
        groups = [(t("acc"), v)] + [(lang_name(lg), v[v["language"] == lg]) for lg in ["bn", "en", "banglish"]]
        for n, (col, (name, part)) in enumerate(zip(cols, groups)):
            if len(part):
                with col.container(key=f"card_acc{n}"):
                    st.markdown(f'<div class="kpi"><small>{name}</small><b>{(part["sentiment"] == part["_label"]).mean():.0%}</b>'
                                f'<em>{len(part)} reviews</em></div>', unsafe_allow_html=True)
        cm = pd.crosstab(v["_label"].map(sent_name), v["sentiment"].map(sent_name), rownames=["true ↓"], colnames=["AI →"])
        st.dataframe(cm, width="stretch")

st.markdown(f'<div class="foot">{t("foot")}</div>', unsafe_allow_html=True)
