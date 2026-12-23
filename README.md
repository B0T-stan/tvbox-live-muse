# 我的电视直播源(TVBox)

一套自建直播源系统:定时抓取你配置的上游播放列表,自动归一化频道名、
分类排序、去重测速、同步电子节目单(EPG)和台标,生成 TVBox 可直接
填入的订阅链接。只接入你有权使用的直播源(官方公开流、运营商授权、
自建转码等)。

## 最终给 TVBox 填的地址

部署到你的域名后(示例 `tv.example.com`):

| 用途 | 地址 |
|---|---|
| **TVBox 配置订阅(填这个)** | `https://tv.example.com/tvbox.json` |
| 直播列表 TXT | `https://tv.example.com/live.txt` |
| 直播列表 M3U(带台标/EPG) | `https://tv.example.com/live.m3u` |
| 电子节目单 XMLTV | `https://tv.example.com/epg.xml.gz` |
| 状态页 | `https://tv.example.com/` |

`tvbox.json` 里已内置 `lives` 配置:直播列表 + EPG 模板
(`epg/{date}/{name}.json`,构建时由 XMLTV 按天拆分) + 台标模板,
TVBox 填入后频道、节目单、台标一起出来。

## 频道组织

分类为:央视频道 → 卫视频道 → 各省份(北京、天津、河北…新疆,只显示有频道的省份,地方台按所属省市归入) → 其他地区(港澳台及国际等非大陆) → 其他频道。

- 央视按标号排序:CCTV1、2、3、4、5、5+、6 … 17,再 CETV、CGTN;
  `央视一套`、`CCTV-1 综合高清` 等写法自动归一成 `CCTV1`(EPG/台标靠这个对齐)。
- 卫视组内按常用收视顺序
  (顺序表在 `src/build.py` 的 `WEISHI_ORDER`,可自己改)。
- 每频道最多保留 4 条线路,按综合分排序:上游优先级 + HTTPS + 大陆域名/CDN
  + 探测延迟 + HLS 分辨率(1080p 以上加分);同一主机最多 2 条防重复。

## 测速的注意事项(大陆速度)

探测结果只代表**构建机器所在网络**。GitHub Actions 在海外,测不准大陆
速度,所以默认 `soft` 模式:探测只影响线路排序,不删台。
如果你的服务器在大陆或香港,在服务器上跑构建并用 `--probe-mode strict`,
只保留实测可播的线路,这才是"大陆清晰速度快"的可靠筛法。

## 配置

改 `config/sources.json`:

- `base_url`:你的域名,如 `https://tv.yourdomain.com`
- `sources`:上游列表(m3u 或 TVBox txt 自动识别),`priority` 越大越优先。
  默认启用 iptv-org 中国列表;把你自备的授权源填进预留的两个位置并启用。
- `epg_sources`:XMLTV 节目单源,默认 epg.pw 中国版。
- `logo`:台标模板;`sync_to_self=true` 时构建时把台标同步到自己域名下
  `public/logo/`,大陆访问更稳。
- `blacklist_keywords`:过滤广告/测试类频道名。

## 部署三选一

### A. GitHub + Cloudflare Pages(最省事,推荐起步)

1. 把本目录推到你的 GitHub 仓库(私有也可以)。
2. 仓库 Settings → Secrets and variables → Actions:
   - Variables 加 `BASE_URL=https://tv.你的域名`
   - 如需自动发 Pages:Secrets 加 `CLOUDFLARE_API_TOKEN`(Pages Edit 权限)、
     `CLOUDFLARE_ACCOUNT_ID`,Variables 加 `CF_PAGES_PROJECT=项目名`
     (先在 Cloudflare 建一个 Pages 项目)。
3. Cloudflare Pages 项目 → Custom domains 绑 `tv.你的域名`。
4. Actions 每天北京时间 03:30 自动构建、提交 `public/`、发布 Pages;
   也可在 Actions 页手动 Run workflow 立即更新。

不走 Pages 也可以:Actions 只负责构建提交,再用 Cloudflare 的 Git 集成
监听仓库自动部署 `public/` 目录。

### B. 自己的服务器(测速最准)

```bash
# 服务器时区设为 Asia/Shanghai,装 python3 + docker
cd deploy && docker compose up -d     # nginx 托管 public/(8080)
crontab -e   # 粘贴 deploy/update.cron 的一行,改路径
python3 src/build.py --probe-mode strict --sync-logos   # 先手动跑一次
```

把子域名解析到服务器,前面套你现有的 HTTPS 反代即可。

### C. 混合(长期推荐)

服务器凌晨构建+实测筛选 → 推送 GitHub 存档 → Cloudflare Pages/R2 分发
列表、EPG、台标。注意:只分发**列表文件**,不要用 Cloudflare/服务器
代理直播流本身(带宽和版权风险都大),流地址保持直连上游 CDN。

## 本地试跑

```bash
python3 -m unittest discover tests        # 离线测试
python3 src/build.py --fixture tests/fixtures/sample.m3u --out /tmp/tv-out
python3 src/build.py --no-probe           # 真抓上游但不测速
python3 src/build.py                      # 完整构建
```

构建失败(上游全挂/过滤后无频道)时不覆盖旧版 `public/`,电视端不会
因为一次失败就没台看。每次构建结果看 `public/status.json`。

## 说明

- 本项目只做列表的聚合整理与分发,不存储、不转播任何直播流。
- 上游可用性随地区、运营商变化;请只接入你有权使用的源,个人使用。
- TVBox 各分支对 `epg` 模板支持略有差异;若你的版本节目单不显示,
  改用 `tvbox-m3u.json`(M3U 内含 `x-tvg-url` 指向 `epg.xml.gz`)。
