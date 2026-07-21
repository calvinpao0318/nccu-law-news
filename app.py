
from __future__ import annotations

import html
import io
import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable
from urllib.parse import quote_plus

import feedparser
import pandas as pd
import requests
import streamlit as st
from bs4 import BeautifulSoup
from dateutil import parser as dtparser


TZ_TAIPEI = timezone(timedelta(hours=8))
APP_TITLE = "政大法律在職專班｜新聞雷達"

# 以 Google News RSS 做跨站新聞索引，避免逐站爬蟲因版面改版失效。
# 來源可在側邊欄複選；保留官方與大型媒體。
SOURCES = {
    "中央社": "cna.com.tw",
    "聯合新聞網": "udn.com",
    "中國時報": "chinatimes.com",
    "公視新聞網": "news.pts.org.tw",
    "自由時報": "ltn.com.tw",
    "TVBS": "news.tvbs.com.tw",
    "ETtoday": "ettoday.net",
    "風傳媒": "storm.mg",
    "上報": "upmedia.mg",
    "NOWnews": "nownews.com",
    "關鍵評論網": "thenewslens.com",
    "報導者": "twreporter.org",
    "司法院": "judicial.gov.tw",
    "憲法法庭": "cons.judicial.gov.tw",
    "行政院": "ey.gov.tw",
    "法務部": "moj.gov.tw",
    "勞動部": "mol.gov.tw",
    "衛福部": "mohw.gov.tw",
    "環境部": "moenv.gov.tw",
    "數位發展部": "moda.gov.tw",
    "金管會": "fsc.gov.tw",
}

# 主題詞：盡量擴大召回，再靠分數與概念命中排序。
TOPIC_TERMS = [
    "修法", "草案", "三讀", "違憲", "憲法法庭", "判決", "裁定", "釋憲",
    "人權", "基本權", "平等權", "言論自由", "隱私權", "個資", "比例原則",
    "正當法律程序", "法律保留", "行政裁量", "國家賠償", "司法改革",
    "死刑", "無期徒刑", "少年犯罪", "刑事責任", "精神疾病 犯罪",
    "兒少", "未成年人", "性別平等", "同性婚姻", "代理孕母", "人工生殖",
    "勞基法", "勞權", "工時", "職場霸凌", "移工", "長照", "年金改革",
    "人工智慧 法律", "AI 監管", "演算法 歧視", "生成式AI 著作權",
    "假訊息", "平台責任", "深度偽造", "網路霸凌", "數位性暴力",
    "安樂死", "病人自主", "疫苗 強制", "公共衛生",
    "ESG", "氣候訴訟", "碳費", "能源轉型", "環境影響評估",
    "公平交易法", "壟斷", "公司治理", "金融詐騙", "洗錢", "虛擬貨幣",
    "消費者保護", "定型化契約", "懲罰性賠償", "保險理賠",
    "都市更新", "土地徵收", "居住權", "住宅正義",
    "國會改革", "選舉制度", "不在籍投票", "罷免", "公民投票",
    "國家安全 言論自由", "兩岸 法律", "移民 難民",
    "跟蹤騷擾", "家庭暴力", "被害人保護", "動物保護",
]

CONCEPT_RULES = {
    "平等權／禁止歧視": ["歧視", "差別待遇", "平等權", "性別平等", "合理調整"],
    "言論自由／新聞自由": ["言論自由", "新聞自由", "假訊息", "內容下架", "媒體", "平台責任"],
    "隱私權／資訊自決": ["隱私", "個資", "個人資料", "人臉辨識", "監控", "資料外洩", "基因"],
    "生命權／身體自主": ["死刑", "安樂死", "協助死亡", "病人自主", "墮胎", "身體自主", "生命權"],
    "工作權／勞動權": ["勞基法", "勞工", "工時", "加班", "解僱", "工會", "罷工", "職場霸凌", "移工"],
    "財產權／契約自由": ["財產權", "徵收", "都市更新", "契約", "保險", "賠償", "土地"],
    "兒少最佳利益": ["兒少", "兒童", "少年", "未成年人", "兒少保護"],
    "正當法律程序": ["正當法律程序", "程序保障", "聽證", "陳述意見", "救濟", "公開審判"],
    "比例原則": ["比例原則", "必要性", "最小侵害", "過度限制", "管制過當"],
    "法律明確性／罪刑法定": ["法律明確性", "構成要件", "罪刑法定", "定義模糊"],
    "法律保留／授權明確性": ["法律保留", "授權命令", "行政命令", "授權明確"],
    "司法獨立／權力分立": ["司法獨立", "權力分立", "法官", "檢察官", "國會調查權", "憲法法庭"],
    "行政責任／國家賠償": ["行政責任", "國家賠償", "行政裁量", "行政處分", "政府責任"],
    "消費者保護": ["消費者", "定型化契約", "商品責任", "懲罰性賠償", "不公平條款"],
    "競爭法／市場秩序": ["公平交易法", "壟斷", "聯合行為", "市場支配", "併購"],
    "環境權／世代正義": ["氣候", "碳費", "淨零", "環境影響評估", "能源轉型", "ESG", "世代正義"],
    "刑事政策／被害人保護": ["死刑", "量刑", "假釋", "被害人", "跟蹤騷擾", "家庭暴力", "少年犯罪"],
}

CATEGORY_RULES = {
    "憲法與人權": ["違憲", "憲法法庭", "基本權", "人權", "平等權", "言論自由", "比例原則"],
    "司法與刑事政策": ["法院", "判決", "裁定", "死刑", "量刑", "少年犯罪", "刑事責任", "司法改革"],
    "行政法與公共政策": ["行政院", "行政處分", "行政裁量", "國家賠償", "政策", "管制"],
    "勞動與社會法": ["勞工", "勞基法", "工時", "職場霸凌", "移工", "年金", "長照"],
    "科技、AI與個資": ["AI", "人工智慧", "演算法", "個資", "隱私", "深度偽造", "平台責任"],
    "醫療與生命倫理": ["醫療", "安樂死", "病人自主", "疫苗", "公共衛生", "代理孕母", "人工生殖"],
    "兒少、家庭與性別": ["兒少", "兒童", "少年", "家庭暴力", "同性婚姻", "性別平等"],
    "企業、金融與競爭法": ["公平交易法", "公司治理", "金融", "洗錢", "虛擬貨幣", "詐騙", "壟斷"],
    "環境、能源與ESG": ["ESG", "氣候", "碳費", "能源", "環境影響評估", "淨零"],
    "土地、住宅與消費": ["都市更新", "土地徵收", "住宅正義", "消費者", "保險", "定型化契約"],
    "民主、選舉與國會": ["選舉", "罷免", "公投", "國會改革", "不在籍投票", "政治獻金"],
    "國際、兩岸與國安": ["國家安全", "兩岸", "移民", "難民", "引渡", "國際人權"],
}

HIGH_TRIGGER = ["修法", "草案", "三讀", "違憲", "憲法法庭", "大法庭", "最高法院", "重大判決", "新制", "廢止"]
MID_TRIGGER = ["爭議", "質疑", "民團", "人權團體", "公聽會", "政策", "改革", "管制", "救濟", "責任"]
NEGATIVE_ONLY = ["車禍", "火警", "地震", "颱風", "娛樂", "球賽", "演唱會"]


@dataclass
class NewsItem:
    title: str
    link: str
    published: str
    source: str
    summary: str
    score: int
    concepts: list[str]
    category: str
    reasons: list[str]


def clean_html(value: str) -> str:
    soup = BeautifulSoup(value or "", "html.parser")
    text = soup.get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text)


def parse_dt(value: str) -> datetime | None:
    try:
        dt = dtparser.parse(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(TZ_TAIPEI)
    except Exception:
        return None


def google_news_rss(query: str) -> str:
    return (
        "https://news.google.com/rss/search?"
        f"q={quote_plus(query)}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
    )


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_feed(query: str) -> list[dict]:
    url = google_news_rss(query)
    headers = {"User-Agent": "Mozilla/5.0 NCCU-Law-News-Radar/1.0"}
    response = requests.get(url, headers=headers, timeout=20)
    response.raise_for_status()
    feed = feedparser.parse(response.content)
    return list(feed.entries)


def extract_source(entry: dict, fallback: str) -> str:
    source = entry.get("source")
    if isinstance(source, dict):
        return source.get("title") or fallback
    return fallback


def infer_concepts(text: str) -> list[str]:
    matched = []
    for concept, words in CONCEPT_RULES.items():
        if any(word.lower() in text.lower() for word in words):
            matched.append(concept)
    return matched[:6] or ["尚待進一步辨識"]


def infer_category(text: str) -> str:
    ranked = []
    lowered = text.lower()
    for category, words in CATEGORY_RULES.items():
        count = sum(1 for word in words if word.lower() in lowered)
        ranked.append((count, category))
    ranked.sort(reverse=True)
    return ranked[0][1] if ranked and ranked[0][0] > 0 else "其他公共議題"


def score_item(title: str, summary: str, source: str, concepts: list[str]) -> tuple[int, list[str]]:
    text = f"{title} {summary}"
    score = 1
    reasons: list[str] = []

    high_hits = [word for word in HIGH_TRIGGER if word in text]
    if high_hits:
        add = min(3, len(high_hits))
        score += add
        reasons.append(f"涉及制度變動或重大司法事件：{'、'.join(high_hits[:3])}")

    mid_hits = [word for word in MID_TRIGGER if word in text]
    if mid_hits:
        score += min(2, len(mid_hits))
        reasons.append(f"具有公共爭議或政策討論：{'、'.join(mid_hits[:3])}")

    valid_concepts = [c for c in concepts if c != "尚待進一步辨識"]
    if valid_concepts:
        add = min(3, max(1, len(valid_concepts) // 2 + 1))
        score += add
        reasons.append(f"可連結法律概念：{'、'.join(valid_concepts[:3])}")

    if source in {"司法院", "憲法法庭", "行政院", "法務部", "勞動部", "衛福部", "環境部", "數位發展部", "金管會"}:
        score += 1
        reasons.append("來源為政府或司法機關")

    if any(word in text for word in ["正反", "衝突", "爭議", "質疑", "批評", "反對", "支持"]):
        score += 1
        reasons.append("具備正反立場或權利衝突")

    # 僅有事故性字詞、缺乏法律觸發時扣分
    if any(word in text for word in NEGATIVE_ONLY) and not high_hits and not valid_concepts:
        score -= 2
        reasons.append("較偏單純事件報導，制度性較低")

    return max(0, min(10, score)), reasons


def build_queries(selected_sources: list[str], days: int) -> list[tuple[str, str]]:
    queries: list[tuple[str, str]] = []
    # 將主題拆成小批次，避免查詢字串過長。
    batches = [TOPIC_TERMS[i:i+8] for i in range(0, len(TOPIC_TERMS), 8)]
    for source_name in selected_sources:
        domain = SOURCES[source_name]
        for batch in batches:
            topic_clause = " OR ".join(f'"{term}"' for term in batch)
            query = f"site:{domain} ({topic_clause}) when:{days}d"
            queries.append((source_name, query))
    return queries


def collect_news(selected_sources: list[str], days: int, max_raw: int = 500) -> list[NewsItem]:
    cutoff = datetime.now(TZ_TAIPEI) - timedelta(days=days)
    items: list[NewsItem] = []
    seen: set[str] = set()

    queries = build_queries(selected_sources, days)
    progress = st.progress(0, text="正在搜尋新聞…")
    for idx, (fallback_source, query) in enumerate(queries, start=1):
        try:
            entries = fetch_feed(query)
        except Exception:
            entries = []

        for entry in entries:
            title = clean_html(entry.get("title", ""))
            link = entry.get("link", "")
            summary = clean_html(entry.get("summary", "") or entry.get("description", ""))
            published_dt = parse_dt(entry.get("published", "") or entry.get("updated", ""))
            if not title or not link:
                continue
            if published_dt and published_dt < cutoff:
                continue

            # 同標題去重，比 URL 去重更能處理 Google News 的不同追蹤連結。
            key = re.sub(r"\W+", "", title).lower()
            if key in seen:
                continue
            seen.add(key)

            source = extract_source(entry, fallback_source)
            text = f"{title} {summary}"
            concepts = infer_concepts(text)
            category = infer_category(text)
            score, reasons = score_item(title, summary, fallback_source, concepts)

            items.append(
                NewsItem(
                    title=title,
                    link=link,
                    published=published_dt.strftime("%Y-%m-%d %H:%M") if published_dt else "時間未標示",
                    source=fallback_source if fallback_source in SOURCES else source,
                    summary=summary[:500] or "RSS未提供摘要，請點擊原文。",
                    score=score,
                    concepts=concepts,
                    category=category,
                    reasons=reasons,
                )
            )
            if len(items) >= max_raw:
                break

        progress.progress(idx / len(queries), text=f"正在搜尋新聞… {idx}/{len(queries)}")
        if len(items) >= max_raw:
            break

    progress.empty()
    items.sort(key=lambda x: (x.score, x.published), reverse=True)
    return items


def make_html_report(items: Iterable[NewsItem], days: int) -> str:
    cards = []
    for item in items:
        cards.append(f"""
        <article>
          <h2><a href="{html.escape(item.link)}" target="_blank">{html.escape(item.title)}</a></h2>
          <div class="meta">{html.escape(item.source)}｜{html.escape(item.published)}｜分數 {item.score}/10｜{html.escape(item.category)}</div>
          <p>{html.escape(item.summary)}</p>
          <p><b>權利／法律概念：</b>{html.escape("、".join(item.concepts))}</p>
          <p><b>評分理由：</b>{html.escape("；".join(item.reasons) or "一般公共議題")}</p>
        </article>
        """)
    return f"""<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8"><title>{APP_TITLE}</title>
<style>
body{{font-family:Arial,"Microsoft JhengHei",sans-serif;max-width:1000px;margin:32px auto;padding:0 16px;line-height:1.7;background:#f7f7f8}}
article{{background:white;padding:20px;margin:16px 0;border-radius:12px;box-shadow:0 1px 5px #ddd}}
a{{color:#0b57d0;text-decoration:none}} .meta{{color:#666;font-size:14px}}
</style></head><body>
<h1>{APP_TITLE}</h1><p>最近 {days} 天｜產生時間：{datetime.now(TZ_TAIPEI).strftime("%Y-%m-%d %H:%M")}</p>
{''.join(cards)}</body></html>"""


st.set_page_config(page_title=APP_TITLE, page_icon="⚖️", layout="wide")
st.title("⚖️ 政大法律在職專班 AI 備考系統 v1.0")
st.caption("核心功能：從多家媒體與政府／司法機關搜尋近三日新聞，依歷屆考題傾向評分與標示法律概念。")

with st.sidebar:
    st.header("搜尋設定")
    days = st.selectbox("新聞時間範圍", [1, 2, 3], index=2, format_func=lambda x: f"最近 {x} 天")
    default_sources = ["中央社", "聯合新聞網", "中國時報", "公視新聞網", "自由時報", "司法院", "憲法法庭"]
    selected_sources = st.multiselect("新聞來源", list(SOURCES.keys()), default=default_sources)
    min_score = st.slider("最低分數", 0, 10, 3)
    max_items = st.slider("最多顯示筆數", 10, 150, 60, step=10)
    run = st.button("開始搜尋", type="primary", use_container_width=True)
    st.divider()
    st.caption("分數是備考優先度，不代表新聞真實性或法律結論。")

if "news_items" not in st.session_state:
    st.session_state.news_items = []

if run:
    if not selected_sources:
        st.warning("請至少選擇一個來源。")
    else:
        st.session_state.news_items = collect_news(selected_sources, days)

items: list[NewsItem] = [
    item for item in st.session_state.news_items
    if item.score >= min_score
][:max_items]

if not st.session_state.news_items:
    st.info("請在左側選擇來源後按「開始搜尋」。")
else:
    categories = ["全部"] + sorted({item.category for item in items})
    selected_category = st.selectbox("依議題分類篩選", categories)
    if selected_category != "全部":
        items = [item for item in items if item.category == selected_category]

    st.subheader(f"搜尋結果：{len(items)} 篇")
    col1, col2, col3 = st.columns(3)
    col1.metric("高優先度（8–10）", sum(i.score >= 8 for i in items))
    col2.metric("值得準備（5–7）", sum(5 <= i.score <= 7 for i in items))
    col3.metric("觀察名單（0–4）", sum(i.score <= 4 for i in items))

    export_rows = []
    for item in items:
        export_rows.append({
            "分數": item.score,
            "新聞標題": item.title,
            "來源": item.source,
            "時間": item.published,
            "分類": item.category,
            "權利或法律概念": "、".join(item.concepts),
            "議題內容": item.summary,
            "評分理由": "；".join(item.reasons),
            "連結": item.link,
        })

    df = pd.DataFrame(export_rows)
    csv_data = df.to_csv(index=False).encode("utf-8-sig")
    json_data = json.dumps([asdict(i) for i in items], ensure_ascii=False, indent=2).encode("utf-8")
    html_data = make_html_report(items, days).encode("utf-8")

    d1, d2, d3 = st.columns(3)
    d1.download_button("下載 CSV", csv_data, "law_news.csv", "text/csv", use_container_width=True)
    d2.download_button("下載 JSON", json_data, "law_news.json", "application/json", use_container_width=True)
    d3.download_button("下載 HTML 報告", html_data, "law_news.html", "text/html", use_container_width=True)

    for item in items:
        score_icon = "🔴" if item.score >= 8 else "🟠" if item.score >= 5 else "🟡"
        with st.container(border=True):
            st.markdown(f"### {score_icon} [{item.title}]({item.link})")
            st.caption(f"{item.source}｜{item.published}｜**{item.score}/10**｜{item.category}")
            st.write(item.summary)
            st.markdown(f"**涉及的權利或法律概念：** {'、'.join(item.concepts)}")
            if item.reasons:
                st.markdown(f"**分數理由：** {'；'.join(item.reasons)}")
