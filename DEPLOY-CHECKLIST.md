# 部署清单(GitHub + Cloudflare Pages)

域名: iptv.466665.xyz
仓库: https://github.com/B0T-stan/tvbox-live-muse
Pages 项目: tvbox-live
最终 TVBox 地址: https://iptv.466665.xyz/tvbox.json

## 1. GitHub 仓库
- [ ] 把本项目推到仓库 main 分支
- [ ] Settings -> Secrets and variables -> Actions -> Variables 添加:
      BASE_URL = https://iptv.466665.xyz
      CF_PAGES_PROJECT = tvbox-live
- [ ] 同一页 Secrets 添加(值不要发到聊天里):
      CLOUDFLARE_API_TOKEN   (Cloudflare -> My Profile -> API Tokens,
                              模板选 Edit Cloudflare Workers,或自建给
                              Account / Cloudflare Pages / Edit 权限)
      CLOUDFLARE_ACCOUNT_ID  (Cloudflare 控制台右侧栏)
- [ ] Actions 页手动 Run workflow 跑第一次,确认变绿

## 2. Cloudflare Pages
- [ ] Workers & Pages -> Create -> Pages -> 选 Direct Upload,
      项目名填 tvbox-live(Actions 会用 wrangler 上传 public/)
- [ ] 项目 -> Custom domains -> Set up a custom domain -> iptv.466665.xyz
      域名已在 Cloudflare 托管时 DNS 记录会自动建;不在的话按提示
      在你的 DNS 服务商处加 CNAME 指向 tvbox-live.pages.dev
- [ ] 等证书状态变 Active(几分钟)

## 3. 验证(浏览器打开,都应有内容)
- [ ] https://iptv.466665.xyz/            状态页,显示更新时间和频道数
- [ ] https://iptv.466665.xyz/tvbox.json  JSON,含 lives
- [ ] https://iptv.466665.xyz/live.txt    分组 + 频道列表
- [ ] https://iptv.466665.xyz/epg.xml.gz  节目单(下载即正常)

## 4. TVBox
- [ ] 配置订阅填 https://iptv.466665.xyz/tvbox.json,重启/刷新后看直播分组、
      节目单和台标是否齐全
