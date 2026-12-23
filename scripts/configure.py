#!/usr/bin/env python3
"""把域名写进配置,并生成一份照着点就能部署的清单。

用法: python3 scripts/configure.py --domain tv.example.com \
          --repo https://github.com/you/tvbox-live-source \
          --pages-project tvbox-live [--dry-run]
"""
import argparse, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--domain", required=True, help="如 tv.yourdomain.com")
    ap.add_argument("--repo", default="", help="GitHub 仓库地址")
    ap.add_argument("--pages-project", default="tvbox-live")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    domain = a.domain.strip().lower().removeprefix("https://").removeprefix("http://").rstrip("/")
    if not re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+", domain):
        print(f"域名格式不对: {a.domain}", file=sys.stderr); return 2
    base = f"https://{domain}"

    cfg_path = ROOT / "config/sources.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["base_url"] = base
    checklist = f"""# 部署清单(GitHub + Cloudflare Pages)

域名: {domain}
仓库: {a.repo or '(待填)'}
Pages 项目: {a.pages_project}
最终 TVBox 地址: {base}/tvbox.json

## 1. GitHub 仓库
- [ ] 把本项目推到仓库 main 分支
- [ ] Settings -> Secrets and variables -> Actions -> Variables 添加:
      BASE_URL = {base}
      CF_PAGES_PROJECT = {a.pages_project}
- [ ] 同一页 Secrets 添加(值不要发到聊天里):
      CLOUDFLARE_API_TOKEN   (Cloudflare -> My Profile -> API Tokens,
                              模板选 Edit Cloudflare Workers,或自建给
                              Account / Cloudflare Pages / Edit 权限)
      CLOUDFLARE_ACCOUNT_ID  (Cloudflare 控制台右侧栏)
- [ ] Actions 页手动 Run workflow 跑第一次,确认变绿

## 2. Cloudflare Pages
- [ ] Workers & Pages -> Create -> Pages -> 选 Direct Upload,
      项目名填 {a.pages_project}(Actions 会用 wrangler 上传 public/)
- [ ] 项目 -> Custom domains -> Set up a custom domain -> {domain}
      域名已在 Cloudflare 托管时 DNS 记录会自动建;不在的话按提示
      在你的 DNS 服务商处加 CNAME 指向 {a.pages_project}.pages.dev
- [ ] 等证书状态变 Active(几分钟)

## 3. 验证(浏览器打开,都应有内容)
- [ ] {base}/            状态页,显示更新时间和频道数
- [ ] {base}/tvbox.json  JSON,含 lives
- [ ] {base}/live.txt    分组 + 频道列表
- [ ] {base}/epg.xml.gz  节目单(下载即正常)

## 4. TVBox
- [ ] 配置订阅填 {base}/tvbox.json,重启/刷新后看直播分组、
      节目单和台标是否齐全
"""
    if a.dry_run:
        print(checklist); print(f"(dry-run) base_url 将改为 {base}")
        return 0
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    (ROOT / "DEPLOY-CHECKLIST.md").write_text(checklist, encoding="utf-8")
    print(checklist)
    print(f"已写入 config/sources.json base_url={base} 和 DEPLOY-CHECKLIST.md")
    return 0

if __name__ == "__main__":
    sys.exit(main())
