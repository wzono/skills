"""Optional independent check through the public search form in Chrome."""
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from playwright.sync_api import sync_playwright, expect
from registry import ENTRY, SPORT, now, name_key


def capture(page, entry, folder):
    name = name_key(entry["name"])
    page.goto(ENTRY, wait_until="domcontentloaded")
    page.locator("input[name=name]").fill(name)
    choice = page.locator("#select_xiangm")
    choice.select_option(label="羽毛球")
    expect(choice).to_have_value(SPORT)
    page.locator(".inquire_main").screenshot(path=folder / "conditions.png")
    with page.expect_response(lambda r: "c=rank&a=search&" in r.url) as pending:
        page.locator(".ydy_sub").tap(position={"x":10,"y":10})
    resp = pending.value
    args = parse_qs(urlsplit(resp.url).query)
    if args.get("name") != [name] or args.get("item") != [SPORT] or not resp.ok:
        raise RuntimeError("查询条件或响应不符")
    payload = resp.json()
    if payload.get("error") != 0 or payload.get("response") != 1:
        raise RuntimeError("站点返回异常")
    data = payload["data"]
    if int(data["total"]) != entry["total"] or (not data["list_data"]) != (entry["total"] == 0):
        raise RuntimeError("网页与查询记录总数不一致")
    expect(page.locator(".total")).to_have_text(str(entry["total"]))
    page.locator(".inquire_main h5").screenshot(path=folder / "results.png")
    proof = dict(checked_at=now(), name=name, item=SPORT, total=entry["total"])
    if entry["total"] == 0 and data["list_data"] == []:
        proof["response"] = dict(response=1, error=0, data=dict(total=data["total"], list_data=[]))
    (folder / "proof.json").write_text(json.dumps(proof, ensure_ascii=False),encoding="utf-8")


def main(source, dest):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(user_agent=pw.devices["iPhone 13"]["user_agent"],viewport={"width":415, "height":690}, has_touch=True,
                                is_mobile=True, locale="zh-CN", device_scale_factor=1.5)
        page.set_default_timeout(18000)
        for i, line in enumerate(Path(source).read_text(encoding="utf-8").splitlines(), 1):
            entry = json.loads(line)
            if entry["errors"]:
                continue
            folder = Path(dest) / str(i)
            folder.mkdir(parents=True,exist_ok=True)
            (folder / "proof.json").unlink(missing_ok=True)
            capture(page, entry, folder)
            print(i, entry["total"], flush=True)
        browser.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
