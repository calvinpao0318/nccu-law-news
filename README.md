
# 政大法律在職專班 AI 備考系統 v1.0

本專案以「找新聞」為核心：搜尋最近 1～3 天的台灣新聞與司法／政府機關消息，
依歷屆政大法律在職專班考題偏好，標示分數、議題內容與相關權利或法律概念。

## 最簡單的網站部署方式：Streamlit Community Cloud

1. 建立 GitHub 帳號與一個新的 repository。
2. 將本資料夾所有檔案上傳至 repository 根目錄。
3. 登入 Streamlit Community Cloud。
4. 選擇該 repository，Main file path 填入 `app.py`。
5. 完成部署後，即可取得網站網址。

## 本機測試

需安裝 Python 3.10 以上。

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

瀏覽器通常會開啟 `http://localhost:8501`。

## 新聞來源

預設使用 Google News RSS 作為跨站索引，再以 `site:網域` 限定來源。內建來源包括：

- 中央社、聯合新聞網、中國時報、公視、自由時報
- TVBS、ETtoday、風傳媒、上報、NOWnews、關鍵評論網、報導者
- 司法院、憲法法庭、行政院及主要部會

## 注意

- Google News RSS 有時只提供標題與短摘要，完整內容請點原文。
- 分數代表備考優先度，不代表新聞真實性或法院見解。
- 新聞網站與搜尋服務若改版，可能需要調整查詢方式。
