import streamlit as st
import re
from datetime import timedelta

# ============================
# 基本設定
# ============================
st.set_page_config(page_title="字幕整形ツール MVP", layout="wide")
st.title("🎬 字幕整形ツール（MVP）")
st.write("PremiereのSRTを入力 → 分割・結合 → 読める字幕にしてSRT出力")

MIN_DUR_SEC = 1.0
MAX_CHARS = 22
MAX_LINES = 2
MAX_TOTAL = MAX_CHARS * MAX_LINES
SINGLE_LINE_SOFT_LIMIT = 34

SPLIT_MARK = "<<<SPLIT>>>"

HEADER_PHRASES = (
    "その理由というのは",
    "ポイントは",
    "結論としては",
    "理由としては",
)

ENUM_ENDINGS = ("たり",)
CONTINUATION_STARTS = (
    "が","を","に","は","と","で","も","の","へ","や",
    "そして","なので","ただ","でも","いきなり","仕事"
)

JP = r"一-龠ぁ-んァ-ヶー"

# ============================
# 時間処理
# ============================
def parse_ts(ts: str) -> float:
    hh, mm, rest = ts.split(":")
    ss, ms = rest.split(",")
    return int(hh)*3600 + int(mm)*60 + int(ss) + int(ms)/1000

def format_ts(sec: float) -> str:
    td = timedelta(seconds=max(sec, 0))
    total = int(td.total_seconds())
    hh = total // 3600
    mm = (total % 3600) // 60
    ss = total % 60
    ms = int((sec - int(sec)) * 1000)
    return f"{hh:02d}:{mm:02d}:{ss:02d},{ms:03d}"

# ============================
# SRT読み込み
# ============================
def parse_srt(srt: str):
    blocks = re.split(r"\n\s*\n", srt.strip())
    out = []
    for b in blocks:
        lines = [l for l in b.splitlines() if l.strip()]
        if len(lines) >= 3 and "-->" in lines[1]:
            start, end = [x.strip() for x in lines[1].split("-->")]
            text = " ".join(lines[2:])
            out.append((start, end, text))
    return out

def build_srt(rows):
    return "\n\n".join(
        f"{i+1}\n{start} --> {end}\n{text}"
        for i,(start,end,text) in enumerate(rows)
    )

# ============================
# テキスト正規化
# ============================
def normalize(text: str) -> str:
    text = text.replace("\n", " ")
    text = re.sub(r"\s+", " ", text).strip()
    text = text.replace("。", SPLIT_MARK)
    text = re.sub(r"、\s*", "、 ", text)

    for h in HEADER_PHRASES:
        text = re.sub(rf"{re.escape(h)}\s*[、,]?\s*", h+SPLIT_MARK, text)

    text = re.sub(r"多くの場合\s*[、,]?\s*", "多くの場合"+SPLIT_MARK, text)
    text = re.sub(rf"([{JP}])\s+([{JP}])", r"\1\2", text)
    text = re.sub(r"\s*"+re.escape(SPLIT_MARK)+r"\s*", SPLIT_MARK, text)
    return text.strip()

# ============================
# 改行判断
# ============================
def wrap(text: str) -> str:
    if len(text) <= MAX_CHARS or len(text) <= SINGLE_LINE_SOFT_LIMIT:
        return text

    for i in range(MAX_CHARS, 0, -1):
        if text[i-1] in ["、"," ","　"]:
            return text[:i].strip()+"\n"+text[i:].strip()
    return text[:MAX_CHARS]+"\n"+text[MAX_CHARS:]

# ============================
# 分割
# ============================
def split_units(text: str):
    text = normalize(text)
    parts = [p for p in text.split(SPLIT_MARK) if p]
    out = []
    for p in parts:
        while len(p) > MAX_TOTAL:
            out.append(p[:MAX_TOTAL])
            p = p[MAX_TOTAL:]
        out.append(p)
    return [wrap(p.strip()) for p in out if p.strip()]

# ============================
# 時間配分
# ============================
def allocate(start, end, n):
    total = max(parse_ts(end)-parse_ts(start), n*MIN_DUR_SEC)
    dur = total/n
    cur = parse_ts(start)
    return [(format_ts(cur+i*dur), format_ts(cur+(i+1)*dur)) for i in range(n)]

# ============================
# 隣接結合
# ============================
def merge(rows):
    out = [rows[0]]
    for s,e,t in rows[1:]:
        ps,pe,pt = out[-1]
        if abs(parse_ts(s)-parse_ts(pe)) < 0.1:
            raw = (pt.replace("\n"," ")+" "+t.replace("\n"," ")).strip()
            if len(raw.replace(" ","")) <= MAX_TOTAL:
                out[-1] = (ps, e, wrap(raw))
                continue
        out.append((s,e,t))
    return out

# ============================
# UI
# ============================
up = st.file_uploader("SRTをアップロード", type=["srt"])
if up:
    raw = up.read().decode("utf-8", errors="ignore")
    blocks = parse_srt(raw)

    rows = []
    for s,e,t in blocks:
        units = split_units(t)
        times = allocate(s,e,len(units))
        for (ns,ne),u in zip(times, units):
            rows.append((ns,ne,u))

    rows = merge(rows)
    srt = build_srt(rows)

    st.text_area("整形後SRT", srt, height=420)
    st.download_button("⬇ ダウンロード", srt, "formatted.srt")