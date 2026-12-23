"""Public badminton registry. Cache only selected public fields, scoped to this run."""
import datetime as dt
import http.client
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = "https://www.univsport.com"
ENTRY = ROOT + "/html/ydy_search.html?show_tb=Y"
OFFICIAL = "https://zwfw.sport.gov.cn/level.html"
SPORT = "36.1"
ZONE = dt.timezone(dt.timedelta(hours=8))


def now():
    return dt.datetime.now(ZONE).isoformat(timespec="seconds")


def clean(value):
    return "" if value is None else unicodedata.normalize("NFC", str(value)).strip()


def name_key(value):
    name = clean(value)
    if not 2 <= len(name) <= 60 or not all(c.isalpha() or c in " ·•.-'’" for c in name):
        raise ValueError("姓名格式异常，请分离姓名和身份信息后再查")
    return name


class Failure(Exception):
    pass


class StopRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise Failure("查询被重定向，需人工检查")


class Registry:
    def __init__(self):
        self.opener = urllib.request.build_opener(StopRedirect)
        self.stop = False

    def request(self, **params):
        if self.stop:
            raise Failure("站点限制，暂停请求")
        url = ROOT + "/index.php?" + urllib.parse.urlencode(dict(m="api", c="rank", **params))
        req = urllib.request.Request(url, data=b"", headers={"Referer": ENTRY})
        for wait in (0.32, 1.5, 4):
            time.sleep(wait)
            try:
                with self.opener.open(req, timeout=14) as resp:
                    raw = resp.read(4000000)
                payload = json.loads(raw)
                if (not isinstance(payload, dict) or payload.get("response") != 1
                        or payload.get("error") != 0 or not isinstance(payload.get("data"), dict)):
                    self.stop = True
                    raise Failure("站点返回异常，需检查页面")
                return payload["data"]
            except urllib.error.HTTPError as exc:
                if exc.code < 500:
                    self.stop = exc.code in (401, 403, 429)
                    raise Failure(f"HTTP {exc.code}") from None
            except (ValueError, UnicodeError):
                self.stop = True
                raise Failure("非预期响应，需检查页面") from None
            except (OSError, http.client.HTTPException):
                pass
        raise Failure("网络或站点异常，重试未成功")

    def verify_sport(self):
        items = self.request(a="index", type="null").get("item_data")
        if not isinstance(items, list) or not any(
            isinstance(r, dict) and r.get("big_item_name") == "羽毛球"
            and str(r.get("big_item_number")) == SPORT for r in items
        ):
            raise Failure("无法核实羽毛球项目代码，暂停查询")

    def detail(self, row):
        key = row["athletes_info_id"]
        data = self.request(a="rank_detail", athletes_info_id=key)
        d = data.get("data")
        if not isinstance(d, dict) or not clean(d.get("big_item")).startswith("羽毛球"):
            raise Failure("详情项目无法核实")
        for field, other in [("athlete_number","athlete_number"), ("athlete_realname","athlete_realname"),
                             ("rank","rank_tilte"), ("sex","sex"), ("audit_danwei","audit_danwei")]:
            if clean(row.get(field)) and clean(d.get(other)) != clean(row[field]):
                raise Failure("列表与详情字段不一致，需复查")
        result = {k: clean(d.get(k)) for k in ("small_item","audit_danwei_time","event_time",
                                                "event_name","event_place","event_grade")}
        url = clean(data.get("certificate_url"))
        if re.fullmatch(re.escape(ROOT) + r"/html/[a-zA-Z0-9_]+\.html\?athletes_info_id=" + re.escape(key), url):
            result["certificate_url"] = url
        return result

    def lookup(self, name):
        name = name_key(name)
        result = dict(name=name, checked_at=now(), total=None, pages=[], records=[], errors=[])
        seen = set()
        rows = []
        try:
            for page in range(1, 501):
                data = self.request(a="search", page=page, page_size=6, number="", name=name,
                                    rank="", dict_value="", danwei="", nation_danwei="",
                                    item=SPORT, starttime="", endtime="", type="null")
                batch = data.get("list_data")
                if not isinstance(batch, list) or not re.fullmatch(r"[0-9]+", str(data.get("total"))):
                    raise Failure("列表格式异常")
                total = int(data["total"])
                if result["total"] not in (None, total):
                    raise Failure("翻页期间总数变化")
                result["total"] = total
                result["pages"].append(len(batch))
                for row in batch:
                    if not isinstance(row, dict):
                        raise Failure("列表行格式异常")
                    key = row.get("athletes_info_id")
                    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", key) or key in seen:
                        raise Failure("记录标识缺失或分页重复")
                    seen.add(key)
                    if clean(row.get("athlete_realname")) != name or clean(row.get("item")) != "羽毛球":
                        raise Failure("姓名或项目筛选异常")
                    if not clean(row.get("athlete_number")) or not clean(row.get("rank")):
                        raise Failure("证书字段缺失")
                    rows.append(row)
                if len(seen) == total:
                    break
                if not batch or len(seen) > total:
                    raise Failure("分页数量与总数不符")
            else:
                raise Failure("超出分页上限")
        except Failure as exc:
            result["errors"].append(str(exc))
        for row in rows:
            info = {k: clean(row.get(k)) for k in ("athlete_number","rank","sex","item","audit_danwei")}
            info["detail_url"] = ROOT + "/html/space_YDYmsg.html?athletes_info_id=" + row["athletes_info_id"]
            try:
                info.update(self.detail(row))
            except Failure as exc:
                info["error"] = str(exc)
                result["errors"].append(info["athlete_number"] + " " + str(exc))
            result["records"].append(info)
        result["finished_at"] = now()
        return result


def query(names, dest):
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    client = Registry()
    if dest.exists():
        raise FileExistsError("请选择新的批次日志路径")
    try:
        client.verify_sport()
    except Failure as exc:
        raise SystemExit(f"项目检验失败，本批未查询：{exc}") from None
    with dest.open("x", encoding="utf-8") as out:
        for i, name in enumerate(dict.fromkeys(names), 1):
            entry = client.lookup(name)
            out.write(json.dumps(entry, ensure_ascii=False) + "\n")
            out.flush()
            print(i, entry["total"], len(entry["records"]), len(entry["errors"]), flush=True)
