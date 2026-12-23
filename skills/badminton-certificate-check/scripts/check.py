"""Query named people and render a portable evidence report."""
import argparse
import base64
import csv
import json
import re
from collections import Counter
from html import escape
from pathlib import Path

import results
from registry import ENTRY, OFFICIAL, SPORT, clean, name_key, query


def people(path, names):
    if path is None:
        rows = [{"姓名": n} for n in names]
    elif path.suffix.lower() == ".txt":
        rows = [{"姓名": n} for n in path.read_text(encoding="utf-8-sig").splitlines() if n.strip()]
    elif path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
    else:
        raise ValueError("请提供 UTF-8 txt 或 csv")
    if not rows:
        raise ValueError("名单为空")
    for i, row in enumerate(rows, 1):
        if set(row) - {"姓名", "性别", "出生年", "证书编号", "比赛名称", "授予单位", "地区"}:
            raise ValueError("请只提供受支持的列，勿传身份证号")
        row.update({key: clean(value) for key, value in row.items()})
        row["姓名"] = name_key(row.get("姓名"))
        year = row.get("出生年")
        if year and not re.fullmatch(r"(19|20)\d\d", year):
            raise ValueError(f"第 {i} 条出生年异常")
        if row.get("性别") not in (None, "", "男", "女"):
            raise ValueError(f"第 {i} 条性别异常")
        number = row.get("证书编号")
        if number and (re.fullmatch(r"\d{17}[\dXx]", number) or "*" in number):
            raise ValueError(f"第 {i} 条证书编号需核实，请勿传身份证号")
    return rows


def assess(person, r):
    notes, conflicts = [], []
    same_number = bool(person.get("证书编号")) and person["证书编号"] == r["athlete_number"]
    if person.get("证书编号"):
        notes.append("所给证号一致" if same_number else "与所给证号不同")
    if person.get("性别") and r.get("sex") in ("男", "女"):
        if person["性别"] != r["sex"]:
            conflicts.append("性别不一致")
        else:
            notes.append("性别一致")
    if person.get("出生年"):
        for field, label in [("event_time","比赛"), ("audit_danwei_time","授予")]:
            year = re.match(r"(?:19|20)\d{2}", r.get(field,""))
            if year and int(year[0]) < int(person["出生年"]):
                conflicts.append(label + "早于出生年")
                break
    event_match = bool(person.get("比赛名称")) and person["比赛名称"] == r.get("event_name")
    unit_match = bool(person.get("授予单位")) and person["授予单位"] == r.get("audit_danwei")
    if event_match:
        notes.append("比赛全称一致")
    if unit_match:
        notes.append("授予单位一致")
    if person.get("地区") and any(person["地区"] in r.get(k,"") for k in ("event_place","audit_danwei")):
        notes.append("地区文字相符，仅供参考")
    if conflicts:
        status = "信息冲突"
    elif r.get("error"):
        status = "详情待核"
    elif same_number:
        status = "姓名与证号相符"
    elif event_match and unit_match and not person.get("证书编号"):
        status = "疑似本人"
    else:
        status = "同名待核"
    return status, "，".join(conflicts + notes) or "缺少可区分同名者的证据"


def classify(person, entry):
    candidates = [assess(person, r) for r in entry["records"]]
    if entry["errors"] or entry["total"] != len(candidates) or not entry["pages"]:
        return "查询不完整", candidates
    if not candidates:
        return "未查到记录", candidates
    labels = [v for v, _ in candidates]
    for label in ("姓名与证号相符","疑似本人"):
        if label in labels:
            return label, candidates
    return ("信息冲突" if set(labels)=={"信息冲突"} else "同名待核"), candidates


def link(url, label):
    return f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">{label}</a>'


def evidence(entry, folder):
    if not folder or not (folder/"proof.json").is_file():
        return ""
    proof = json.loads((folder/"proof.json").read_text(encoding="utf-8"))
    if (entry["name"], SPORT, entry["total"]) != (proof["name"], proof["item"], proof["total"]):
        raise ValueError("截图与记录不匹配")
    stamp = escape(proof["checked_at"][:19].replace("T"," "))
    html = f'<h3>网页复核 · {stamp}</h3><p>下方依次为查询表单和结果条数的页面截图。</p><div class="shots">'
    for which,label in [("conditions","查询表单"),("results","结果总数")]:
        body = base64.b64encode((folder/(which+".png")).read_bytes()).decode()
        html += f'<img alt="{label}" src="data:image/png;base64,{body}">'
    return html + "</div>"


def details(record, decision):
    title, note = decision
    lines = [record["rank"], record["athlete_number"], record["sex"], record.get("small_item"),
             record["audit_danwei"], record.get("audit_danwei_time")]
    event = [record.get(k) for k in ("event_name","event_time","event_place","event_grade")]
    blocks = [" · ".join(escape(s) for s in group if s) for group in (lines,event)]
    links = link(record["detail_url"],"查询详情")
    if record.get("certificate_url"):
        links += "　" + link(record["certificate_url"],"证书页面")
    return f'<article><b>{blocks[0]}</b><br>{blocks[1]}<p>{title} · {escape(note)}</p>{links}</article>'


def report(rows, entries, target, shots=None, research=None):
    index = {e["name"]:(i,e) for i,e in enumerate(entries,1)}
    if len(entries)!=len(index) or set(index)!={r["姓名"] for r in rows}:
        raise ValueError("查询记录与输入名单不匹配")
    summary, cards, counts = [], [], Counter()
    for i, person in enumerate(rows,1):
        num, e = index[person["姓名"]]
        status, decisions = classify(person, e)
        counts[status] += 1
        name = escape(e["name"])
        total = e["total"] if e["total"] is not None else "—"
        stamp = escape(e["checked_at"][:19].replace("T"," "))
        public = f'<td>{results.label(research[i])}</td>' if research else ""
        if research and research[i].get("highlight") and results.label(research[i]) == "有同名成绩":
            public = '<td><span class="wide">' + escape(research[i]["highlight"]) + '</span><span class="narrow">有同名成绩</span></td>'
        summary.append(f'<tr><td>{i:02}</td><td>{name}</td><td>{total}</td><td>{status}</td>{public}<td><a href="#r{i}">证据 ↘</a></td></tr>')
        parts = [f'<section id="r{i}"><a class="back" href="#top">返回名单 ↑</a><h2>{i:02}　{name}</h2>',
                 f'<strong>{status}</strong><p>{stamp} · 羽毛球 · 全部等级<br>系统返回 {total} 条，已读取 {len(e["records"])} 条</p>']
        if e["errors"]:
            parts.append("<p>" + escape(" / ".join(e["errors"])) + "</p>")
        for rec, dec in zip(e["records"], decisions):
            parts.append(details(rec,dec))
        if research:
            parts.append(results.section(research[i], link))
        parts.append(evidence(e, shots/str(num) if shots else None))
        cards.append("".join(parts)+"</section>")
    stats = "　·　".join(f"{key} {n} 人次" for key,n in counts.items())
    dates = sorted(e["checked_at"][:10] for e in entries)
    day = dates[0] if dates[0]==dates[-1] else dates[0]+" 至 "+dates[-1]
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    extra = "<th>公开赛事（同名）</th>" if research else ""
    heading = "羽毛球等级证与公开赛绩" if research else "羽毛球等级证核查"
    intro = ""
    if research:
        hits = sum(results.label(v) == "有同名成绩" for v in research.values())
        intro = f"<p><b>名单中有 {hits} 人次查到同名赛绩。</b> 赛事成绩和等级证分别核查。同名候选可能来自不同人，不能合并为个人履历。未检出仅限可公开检索的来源。</p>"
    body = f"""<header id="top"><small>运动员技术等级查询　 /　 {day}　北京时间</small>
    <h1>{heading}</h1><b>名单共 {len(rows)} 人次　·　{stats}</b>
    <p>按姓名原字查询羽毛球项目，不限制等级、授予单位或日期。未查到仅表示当次公开查询返回零条。同名记录须另核持证人身份。</p>{intro}
    {link(OFFICIAL,'国家体育总局政务服务网')}　{link(ENTRY,'重新查询')}</header>
    <table><thead><tr><th>序号</th><th>姓名</th><th>证书记录</th><th>核查结论</th>{extra}<th>查看</th></tr></thead>
    <tbody>{''.join(summary)}</tbody></table><main>{''.join(cards)}</main>"""
    target.parent.mkdir(exist_ok=True,parents=True)
    target.write_text(template.replace("<title>羽毛球等级证核查</title>",f"<title>{heading}</title>").replace("<!--BODY-->",body),encoding="utf-8")
    print(dict(counts))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("names",nargs="*")
    p.add_argument("--file",type=Path)
    p.add_argument("--log",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--render-only",action="store_true")
    p.add_argument("--shots",type=Path)
    p.add_argument("--results",type=Path,help="已逐条核对的公开赛事检索 JSON")
    args = p.parse_args()
    if bool(args.file)==bool(args.names):
        p.error("指定一个输入文件或一组姓名")
    if args.out.suffix.lower()!=".html" or args.out.resolve() in {a.resolve() for a in (args.file,args.log) if a}:
        p.error("请另选 HTML 输出文件")
    rows = people(args.file,args.names)
    research = results.read_results(args.results,rows)
    if not args.render_only:
        query([r["姓名"] for r in rows],args.log)
    entries = [json.loads(s) for s in args.log.read_text(encoding="utf-8").splitlines()]
    report(rows,entries,args.out,args.shots,research)


if __name__=="__main__":
    main()
