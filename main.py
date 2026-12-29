import os
import requests
from datetime import datetime, timedelta, timezone
from bs4 import BeautifulSoup
from google import genai

NOTION_TOKEN = os.environ.get("NOTION_TOKEN")
DATABASE_ID = os.environ.get("NOTION_DATABASE_ID")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
client = genai.Client(api_key=GEMINI_API_KEY)
HEADERS = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Notion-Version": "2022-06-28",
    "Content-Type": "application/json",
}

def get_pages():
    url = f"https://api.notion.com/v1/databases/{DATABASE_ID}/query"
    payload = {
        "filter": {"and": [
            {"property": "URL", "url": {"is_not_empty": True}},
            {"property": "収集日", "date": {"is_empty": True}},
        ]},
        "page_size": 50,
    }
    r = requests.post(url, json=payload, headers=HEADERS)
    if r.status_code != 200:
        print("Notionからのデータ取得に失敗しました:", r.text)
        return []
    return r.json().get("results", [])

def update_page(page_id, summary_text):
    today = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d")
    props = {"収集日": {"date": {"start": today}}}
    if summary_text:
        props["概要・要約"] = {"rich_text": [{"text": {"content": summary_text[:1900]}}]}
    r = requests.patch(
        f"https://api.notion.com/v1/pages/{page_id}",
        json={"properties": props}, headers=HEADERS)
    if r.status_code != 200:
        print("Notionへの書き込みに失敗しました:", r.text)
    return r.status_code == 200

def get_web_content(url):
    try:
        res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        res.raise_for_status()
        soup = BeautifulSoup(res.text, "html.parser")
        return " ".join(p.text for p in soup.find_all("p"))[:3000]
    except Exception as e:
        print(f"URLの取得に失敗しました ({url}): {e}")
        return None

def summarize(text):
    try:
        prompt = f"以下のウェブページの内容を、日本語で3行程度の分かりやすい箇条書きで要約してください。\n\n{text}"
        return client.models.generate_content(
            model="gemini-2.5-flash", contents=prompt).text
    except Exception as e:
        print(f"Geminiでの要約に失敗しました: {e}")
        return None

def main():
    pages = get_pages()
    if not pages:
        print("収集日が空欄のページが見つかりませんでした。")
        return
    for page in pages:
        props = page["properties"]
        url = props.get("URL", {}).get("url")
        if not url:
            continue
        print(f"処理中: {url}")
        current = "".join(
            t.get("plain_text", "")
            for t in props.get("概要・要約", {}).get("rich_text", []))
        summary = None
        if not current or "エラー" in current:
            web_text = get_web_content(url)
            if web_text:
                summary = summarize(web_text)
        if update_page(page["id"], summary):
            print("収集日を入れました。")

if __name__ == "__main__":
    main()
