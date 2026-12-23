"""Validate per-person web research and attach separately from certificate evidence."""
import json
from html import escape
from urllib.parse import urlsplit

TYPES = ("成绩", "待核线索", "名单", "未检出", "检索受限")


def read_results(path, people):
    if not path:
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or len(data) != len(people):
        raise ValueError("公开赛事检索须逐人覆盖")
    results = {}
    for i, (item, person) in enumerate(zip(data, people), 1):
        if item["name"] != person["姓名"] or item["row"] != i or not item["events"]:
            raise ValueError(f"第 {i} 行缺失或姓名不符")
        events = item["events"]
        if not item.get("scope") or not item.get("date"):
            raise ValueError("缺检索日期或范围")
        seen = set()
        for ev in events:
            kind = ev["kind"]
            if kind not in TYPES or not ev.get("result"):
                raise ValueError("缺少分类或记录说明")
            if kind in ("未检出", "检索受限"):
                if kind == "未检出" and len(events)>1:
                    raise ValueError("未检出不得和命中混列")
                continue
            if not ev.get("event") or not ev.get("sources"):
                raise ValueError("命中需有赛事和证据")
            key = (ev["event"], ev["result"])
            if key in seen:
                raise ValueError("请合并重复报道")
            seen.add(key)
            for title, url in ev["sources"]:
                parsed = urlsplit(url)
                if not title or parsed.scheme not in ("https","http") or not parsed.hostname:
                    raise ValueError("来源须为可复查网页")
        results[i] = item
    return results


def label(item):
    kinds = {ev["kind"] for ev in item["events"]}
    if "成绩" in kinds:
        return "有同名成绩"
    if "待核线索" in kinds or "名单" in kinds:
        return "仅线索"
    return "检索受限" if "检索受限" in kinds else "未检出"


def section(item, link):
    parts = ["<div class='events'><h3>公开赛事 · 独立核查</h3>",
             f"<p>{escape(item['date'])}　{escape(item['scope'])}</p>"]
    for ev in item["events"]:
        kind = ev["kind"]
        parts.append(f"<article><small>{kind}</small>　<b>{escape(ev.get('event',''))}</b>")
        parts.append(f"<p>{escape(ev['result'])}</p>")
        if ev.get("note"):
            parts.append(f"<p>{escape(ev['note'])}</p>")
        parts.append("　".join(link(url,escape(title)) for title,url in ev.get("sources",[])))
        parts.append("</article>")
    return "".join(parts)+"</div>"
