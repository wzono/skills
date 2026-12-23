# wzono / skills

这里收集我自己使用的 AI Agent Skills。每个技能都能单独安装，也可以下载 ZIP 手动安装。

## 羽毛球等级证与公开赛绩

[直接下载 ZIP](https://github.com/wzono/skills/releases/download/badminton-certificate-check-v1.0.0/badminton-certificate-check.zip) · [查看技能源码](skills/badminton-certificate-check/) · [版本说明](https://github.com/wzono/skills/releases/tag/badminton-certificate-check-v1.0.0)

给出一个姓名或一份名单，查询羽毛球运动员技术等级，检索公开比赛成绩，生成附有来源链接的 HTML 报告。报告会区分同名记录、身份匹配情况、报名名单和实际赛果。

### 安装到 Codex

有 Node.js 的用户可以运行以下命令，全局安装这一个技能。

```sh
npx skills add wzono/skills --skill badminton-certificate-check --agent codex -g
```

也可以下载上方 ZIP，解压后把整个 `badminton-certificate-check` 文件夹放进 `~/.codex/skills/`。确认 `~/.codex/skills/badminton-certificate-check/SKILL.md` 存在，然后在 Codex 新会话中试用。

### 使用示例

> 请用 $badminton-certificate-check 查一下这份名单的羽毛球等级证和公开比赛成绩。逐人列出证据，把不能确认是本人的同名记录单独标出来。

- 等级证查询需要 Python 3.10 或更高版本和网络连接。脚本支持姓名、TXT 和 CSV。可将 Excel 交给 Agent 提取名单。
- 公开赛绩由具备联网搜索能力的 Agent 检索并核对。可选的网页截图功能需要 Chrome 和 Python Playwright。
- 查询会把姓名发送给公开查询服务和搜索服务。请勿提交完整身份证号、电话或证件照片，也不要将个人名单或查询报告上传至本仓库。
- [国家体育总局查询入口](https://zwfw.sport.gov.cn/level.html)的零结果仅表示当次未检出。同名成绩不能单独证明本人身份或技术等级。

## 仓库结构

每个技能位于 `skills/<技能名>/`，入口为 `SKILL.md`。可用以下命令查看可安装的技能。

```sh
npx skills add wzono/skills --list
```
