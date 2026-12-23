#!/usr/bin/env python3
"""Build a self-hosted TVBox live source: live.txt / live.m3u / tvbox.json.

Pipeline: fetch upstream playlists (m3u or TVBox txt) -> normalize channel
names -> classify & sort (CCTV by number) -> dedupe -> optional probe/score
-> sync EPG (XMLTV + per-day DIYP JSON for TVBox) and logos -> publish.

Stdlib only. Run: python3 src/build.py [--no-probe] [--base-url URL]
Only add upstream sources you have the right to use.
"""
import argparse, concurrent.futures, gzip, html, io, json, re, sys, time
import urllib.parse, urllib.request, xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")
UA = "Mozilla/5.0 (compatible; tvbox-live-source/1.0)"
ROOT = Path(__file__).resolve().parent.parent

# 分类:央视 + 卫视 + 各省份(地方台) + 其他地区(非大陆) + 其他频道
PROVINCES = ["北京", "天津", "河北", "山西", "内蒙古", "辽宁", "吉林", "黑龙江",
             "上海", "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南",
             "湖北", "湖南", "广东", "广西", "海南", "重庆", "四川", "贵州",
             "云南", "西藏", "陕西", "甘肃", "青海", "宁夏", "新疆"]
CATEGORIES = ["央视频道", "卫视频道"] + PROVINCES + ["其他地区", "其他频道"]
WEISHI_ORDER = ["湖南卫视", "浙江卫视", "江苏卫视", "东方卫视", "北京卫视",
                "广东卫视", "深圳卫视", "安徽卫视", "山东卫视", "河南卫视",
                "四川卫视", "湖北卫视", "天津卫视", "重庆卫视", "黑龙江卫视",
                "辽宁卫视", "吉林卫视", "河北卫视", "山西卫视", "陕西卫视",
                "江西卫视", "东南卫视", "贵州卫视", "云南卫视", "广西卫视",
                "旅游卫视", "海南卫视", "内蒙古卫视", "宁夏卫视", "青海卫视",
                "甘肃卫视", "新疆卫视", "西藏卫视", "兵团卫视", "延边卫视",
                "厦门卫视", "三沙卫视", "安多卫视", "康巴卫视"]
ALIASES = {"福建东南卫视": "东南卫视", "凤凰中文": "凤凰卫视中文台",
           "凤凰资讯": "凤凰卫视资讯台", "凤凰香港": "凤凰卫视香港台",
           "央视新闻": "CCTV13", "央视财经": "CCTV2", "央视体育": "CCTV5",
           "央视少儿": "CCTV14", "央视电视剧": "CCTV8", "央视综艺": "CCTV3",
           "央视电影": "CCTV6", "央视纪录": "CCTV9", "央视科教": "CCTV10"}
CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7,
          "八": 8, "九": 9, "十": 10, "十一": 11, "十二": 12, "十三": 13,
          "十四": 14, "十五": 15, "十六": 16, "十七": 17}
# 市 -> 所属省份(地方台按省份归类;卫视单独成组,不进省份)
PLACE_TO_PROVINCE = {}
for _prov, _cities in {
    "河北": "石家庄 唐山 秦皇岛 邯郸 邢台 保定 张家口 承德 沧州 廊坊 衡水",
    "山西": "太原 大同 阳泉 长治 晋城 朔州 晋中 运城 忻州 临汾 吕梁",
    "内蒙古": "呼和浩特 包头 乌海 赤峰 通辽 鄂尔多斯 呼伦贝尔 巴彦淖尔 乌兰察布",
    "辽宁": "沈阳 大连 鞍山 抚顺 本溪 丹东 锦州 营口 阜新 辽阳 盘锦 铁岭 朝阳 葫芦岛",
    "吉林": "长春 吉林市 四平 辽源 通化 白山 松原 白城 延边 延吉",
    "黑龙江": "哈尔滨 齐齐哈尔 鸡西 鹤岗 双鸭山 大庆 伊春 佳木斯 七台河 牡丹江 黑河 绥化",
    "江苏": "南京 无锡 徐州 常州 苏州 南通 连云港 淮安 盐城 扬州 镇江 泰州 宿迁",
    "浙江": "杭州 宁波 温州 嘉兴 湖州 绍兴 金华 衢州 舟山 台州 丽水",
    "安徽": "合肥 芜湖 蚌埠 淮南 马鞍山 淮北 铜陵 安庆 黄山 滁州 阜阳 宿州 六安 亳州 池州 宣城",
    "福建": "福州 厦门 莆田 三明 泉州 漳州 南平 龙岩 宁德",
    "江西": "南昌 景德镇 萍乡 九江 新余 鹰潭 赣州 吉安 宜春 抚州 上饶",
    "山东": "济南 青岛 淄博 枣庄 东营 烟台 潍坊 济宁 泰安 威海 日照 临沂 德州 聊城 滨州 菏泽",
    "河南": "郑州 开封 洛阳 平顶山 安阳 鹤壁 新乡 焦作 濮阳 许昌 漯河 三门峡 南阳 商丘 信阳 周口 驻马店",
    "湖北": "武汉 黄石 十堰 宜昌 襄阳 鄂州 荆门 孝感 荆州 黄冈 咸宁 随州",
    "湖南": "长沙 株洲 湘潭 衡阳 邵阳 岳阳 常德 张家界 益阳 郴州 永州 怀化 娄底",
    "广东": "广州 深圳 珠海 汕头 佛山 韶关 湛江 肇庆 江门 茂名 惠州 梅州 汕尾 河源 阳江 清远 东莞 中山 潮州 揭阳 云浮",
    "广西": "南宁 柳州 桂林 梧州 北海 防城港 钦州 贵港 玉林 百色 贺州 河池 来宾 崇左",
    "海南": "海口 三亚 三沙 儋州",
    "四川": "成都 自贡 攀枝花 泸州 德阳 绵阳 广元 遂宁 内江 乐山 南充 眉山 宜宾 广安 达州 雅安 巴中 资阳",
    "贵州": "贵阳 六盘水 遵义 安顺 毕节 铜仁",
    "云南": "昆明 曲靖 玉溪 保山 昭通 丽江 普洱 临沧",
    "西藏": "拉萨 日喀则 昌都 林芝 山南 那曲 康巴 安多",
    "陕西": "西安 铜川 宝鸡 咸阳 渭南 延安 汉中 榆林 安康 商洛",
    "甘肃": "兰州 嘉峪关 金昌 白银 天水 武威 张掖 平凉 酒泉 庆阳 定西 陇南",
    "青海": "西宁 海东",
    "宁夏": "银川 石嘴山 吴忠 固原 中卫",
    "新疆": "乌鲁木齐 克拉玛依 吐鲁番 哈密 兵团",
}.items():
    PLACE_TO_PROVINCE[_prov] = _prov
    for _city in _cities.split():
        PLACE_TO_PROVINCE[_city] = _prov
for _prov in PROVINCES:
    PLACE_TO_PROVINCE.setdefault(_prov, _prov)

# iptv-org 等上游常用英文台名:卫视改中文名(对齐 EPG/台标),地方台按拼音前缀归省份
EN_SATELLITE = {
    "AnhuiTV": "安徽卫视", "BeijingSatelliteTV": "北京卫视",
    "BingtuanSatelliteTV": "兵团卫视", "ChongqingTV": "重庆卫视",
    "DragonTV": "东方卫视", "GansuTV": "甘肃卫视",
    "GuangdongSatelliteTV": "广东卫视", "GuangxiSatelliteTV": "广西卫视",
    "GuizhouTV": "贵州卫视", "HainanTV": "海南卫视", "HebeiTV": "河北卫视",
    "HeilongjiangTV": "黑龙江卫视", "HenanTV": "河南卫视",
    "HubeiTV": "湖北卫视", "HunanTV": "湖南卫视",
    "JiangsuSatelliteTV": "江苏卫视", "JiangxiTV": "江西卫视",
    "JilinSatelliteTV": "吉林卫视", "LiaoningTV": "辽宁卫视",
    "NeiMonggolTV": "内蒙古卫视", "NingxiaSatelliteChannel": "宁夏卫视",
    "QinghaiTV": "青海卫视", "ShandongSatelliteTV": "山东卫视",
    "ShaanxiTV": "陕西卫视", "ShanxiTV": "山西卫视",
    "ShenzhenSatelliteTV": "深圳卫视", "SichuanSatelliteTV": "四川卫视",
    "SoutheastTV": "东南卫视", "TianjinTV": "天津卫视",
    "XinjiangTV1": "新疆卫视", "XizangTVChinese": "西藏卫视",
    "YanbianSatelliteTV": "延边卫视", "YunnanSatelliteTV": "云南卫视",
    "ZhejiangSatelliteTV": "浙江卫视",
}
EN_PLACE_TO_PROVINCE = {
    "Beijing": "北京", "Tianjin": "天津", "Hebei": "河北", "Shanxi": "山西",
    "NeiMonggol": "内蒙古", "InnerMongolia": "内蒙古", "Liaoning": "辽宁",
    "Jilin": "吉林", "Heilongjiang": "黑龙江", "Shanghai": "上海",
    "Jiangsu": "江苏", "Zhejiang": "浙江", "Anhui": "安徽", "Fujian": "福建",
    "Jiangxi": "江西", "Shandong": "山东", "Henan": "河南", "Hubei": "湖北",
    "Hunan": "湖南", "Guangdong": "广东", "Guangxi": "广西", "Hainan": "海南",
    "Chongqing": "重庆", "Sichuan": "四川", "Guizhou": "贵州", "Yunnan": "云南",
    "Xizang": "西藏", "Tibet": "西藏", "Shaanxi": "陕西", "Gansu": "甘肃",
    "Qinghai": "青海", "Ningxia": "宁夏", "Xinjiang": "新疆",
    "Changsha": "湖南", "Hangzhou": "浙江", "Guangzhou": "广东",
    "Shenzhen": "广东", "Harbin": "黑龙江", "Nanchang": "江西",
    "Qingdao": "山东", "Xiamen": "福建", "Xian": "陕西", "Xi'an": "陕西",
    "Dongguan": "广东", "Chaozhou": "广东", "Lanzhou": "甘肃",
    "Yanbian": "吉林", "Kangba": "西藏", "Bingtuan": "新疆",
}


@dataclass
class Stream:
    name: str            # canonical channel name
    url: str
    source: str = ""
    priority: int = 50
    group_hint: str = ""
    score: float = 0.0
    probe_ok: bool | None = None
    latency: float | None = None
    height: int = 0


def normalize_channel(raw: str) -> str:
    name = re.sub(r"[\[\(（【].*?[\]\)）】]", "", raw or "").strip()
    name = re.sub(r"\s+", "", name)
    name = re.sub(r"(高清|超清|蓝光|标清|HD|FHD|UHD|4K|8K|1080P?|720P?)$",
                  "", name, flags=re.I)
    m = re.match(r"(?:央视|中央电视台)(十[一二三四五六七]?|[一二三四五六七八九十])套?", name)
    if m:
        return f"CCTV{CN_NUM[m.group(1)]}"
    m = re.match(r"CCTV[-_ ]?(\d{1,2})(\+)?", name, re.I)
    if m:
        return f"CCTV{int(m.group(1))}{'+' if m.group(2) else ''}"
    m = re.match(r"CCTV[-_ ]?(4K|8K)", name, re.I)
    if m:
        return "CCTV" + m.group(1).upper()
    m = re.match(r"CETV[-_ ]?(\d)", name, re.I)
    if m:
        return f"CETV{m.group(1)}"
    if name.upper().startswith("CGTN"):
        return "CGTN" + re.sub(r"(?i)^CGTN[-_ ]?", "", name)
    return EN_SATELLITE.get(name, ALIASES.get(name, name))


def classify(name: str, hint: str = "") -> str:
    """央视 + 卫视 + 省份(地方台) + 其他地区(非大陆) + 其他频道。"""
    if re.match(r"(CCTV|CETV|CGTN)", name):
        return "央视频道"
    if any(k in name for k in ("凤凰", "TVB", "翡翠", "明珠", "澳视", "澳门",
                                "台视", "中视", "华视", "民视", "东森", "三立",
                                "TVBS", "非凡", "年代", "香港", "台湾", "国际")):
        return "其他地区"
    if name.endswith("卫视"):
        return "卫视频道"
    for place in sorted(PLACE_TO_PROVINCE, key=len, reverse=True):
        if place in name:
            return PLACE_TO_PROVINCE[place]
    for place in sorted(EN_PLACE_TO_PROVINCE, key=len, reverse=True):
        if name.startswith(place):
            return EN_PLACE_TO_PROVINCE[place]
    if any(k in (hint or "") for k in ("港澳台", "香港", "台湾", "国际", "海外")):
        return "其他地区"
    return "其他频道"


def sort_key(name: str):
    cat = CATEGORIES.index(classify(name))
    m = re.match(r"CCTV(\d{1,2})(\+)?$", name)
    if m:
        return (cat, int(m.group(1)) * 2 + (1 if m.group(2) else 0), name)
    if name in ("CCTV4K", "CCTV8K"):
        return (cat, 90 + (name == "CCTV8K"), name)
    m = re.match(r"CETV(\d)$", name)
    if m:
        return (cat, 100 + int(m.group(1)), name)
    if name.startswith("CGTN"):
        return (cat, 200, name)
    if name in WEISHI_ORDER:
        return (cat, WEISHI_ORDER.index(name), name)
    return (cat, 500, name)


def fetch(url: str, timeout=30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
        if r.headers.get("Content-Encoding") == "gzip" or data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        return data


def parse_m3u(text, source, priority):
    out, pending = [], None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#EXTINF"):
            attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', line))
            pending = (line.rsplit(",", 1)[-1].strip(),
                       attrs.get("group-title", ""))
        elif line and not line.startswith("#") and pending:
            name, group = pending
            for url in line.split("#"):
                url = url.split("$")[0].strip()
                if url:
                    out.append(Stream(normalize_channel(name), url, source,
                                      priority, group))
            pending = None
    return out


def parse_txt(text, source, priority):
    out, group = [], ""
    for line in text.splitlines():
        line = line.strip()
        if not line or "," not in line:
            continue
        name, rest = line.split(",", 1)
        if rest.strip() == "#genre#":
            group = name.strip()
            continue
        for url in rest.split("#"):
            url = url.split("$")[0].strip()
            if url:
                out.append(Stream(normalize_channel(name), url, source,
                                  priority, group))
    return out


def parse_playlist(text, source, priority, kind="auto"):
    if kind == "m3u" or (kind == "auto" and "#EXTINF" in text):
        return parse_m3u(text, source, priority)
    return parse_txt(text, source, priority)


def base_score(s: Stream) -> float:
    score = float(s.priority)
    host = urllib.parse.urlparse(s.url).hostname or ""
    if s.url.startswith("https://"):
        score += 20
    if host.endswith(".cn"):
        score += 8
    if "cdn" in host:
        score += 5
    if re.search(r"1080|fhd", s.url, re.I):
        score += 10
    if "[" in s.url:                      # IPv6 literal
        score -= 5
    return score


def probe(s: Stream, timeout: float):
    """Soft probe: measure latency + HLS resolution. Never raises."""
    t0 = time.time()
    try:
        req = urllib.request.Request(s.url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(65536)
            s.latency = time.time() - t0
            s.probe_ok = r.status == 200 and len(body) > 0
            text = body.decode("utf-8", "ignore")
            heights = [int(h) for _, h in
                       re.findall(r"RESOLUTION=(\d+)x(\d+)", text)]
            if heights:
                s.height = max(heights)
            if ".m3u8" in s.url and "#EXTM3U" not in text:
                s.probe_ok = False
    except Exception:
        s.probe_ok, s.latency = False, time.time() - t0
    s.score = base_score(s)
    if s.probe_ok:
        s.score += 60 + max(0.0, 30 - (s.latency or 9) * 5)
        s.score += 40 if s.height >= 1080 else 25 if s.height >= 720 else 0
    return s


def merge(streams, cfg):
    blacklist = cfg.get("blacklist_keywords", [])
    channels: dict[str, dict[str, Stream]] = {}
    for s in streams:
        if not s.name or any(k in s.name for k in blacklist):
            continue
        if not re.match(r"https?://", s.url):  # TVBox 对 rtmp/rtsp 支持差,直接丢弃
            continue
        if cfg.get("drop_ipv6") and "[" in s.url:
            continue
        slot = channels.setdefault(s.name, {})
        if s.url not in slot or s.priority > slot[s.url].priority:
            slot[s.url] = s
    max_lines = cfg.get("max_lines_per_channel", 4)
    result = {}
    for name, slot in channels.items():
        ranked = sorted(slot.values(), key=lambda x: -x.score)
        kept, per_host = [], {}
        for s in ranked:
            host = urllib.parse.urlparse(s.url).hostname or ""
            if per_host.get(host, 0) >= 2:     # avoid same-CDN duplicates
                continue
            kept.append(s)
            per_host[host] = per_host.get(host, 0) + 1
            if len(kept) >= max_lines:
                break
        if kept:
            result[name] = kept
    return dict(sorted(result.items(), key=lambda kv: sort_key(kv[0])))


def sync_epg(cfg, channels, out: Path, report):
    """Save XMLTV (gz) + split into TVBox DIYP JSON: epg/{date}/{name}.json"""
    for src in cfg.get("epg_sources", []):
        if not src.get("enabled"):
            continue
        try:
            data = fetch(src["url"], timeout=60)
            root = ET.fromstring(data)
        except Exception as e:
            report.append(f"EPG {src['name']} 失败: {e}")
            continue
        (out / "epg.xml.gz").write_bytes(gzip.compress(data))
        id2name = {}
        for ch in root.iter("channel"):
            for dn in ch.iter("display-name"):
                if dn.text:
                    id2name[ch.get("id")] = normalize_channel(dn.text)
                    break
        today = datetime.now(TZ).date()
        wanted = {(today + timedelta(days=d)).isoformat() for d in range(3)}
        per = {}
        for prog in root.iter("programme"):
            name = id2name.get(prog.get("channel"))
            if name not in channels:
                continue
            try:
                start = datetime.strptime(prog.get("start")[:14], "%Y%m%d%H%M%S")
                stop = datetime.strptime(prog.get("stop")[:14], "%Y%m%d%H%M%S")
            except Exception:
                continue
            day = start.date().isoformat()
            if day not in wanted:
                continue
            title = prog.findtext("title") or ""
            per.setdefault((day, name), []).append({
                "start": start.strftime("%H:%M"), "end": stop.strftime("%H:%M"),
                "title": title, "desc": prog.findtext("desc") or ""})
        for (day, name), items in per.items():
            d = out / "epg" / day
            d.mkdir(parents=True, exist_ok=True)
            items.sort(key=lambda x: x["start"])
            (d / f"{name}.json").write_text(json.dumps(
                {"channel_name": name, "date": day, "epg_data": items},
                ensure_ascii=False), encoding="utf-8")
        report.append(f"EPG {src['name']} 同步成功,覆盖 {len({n for _, n in per})} 个频道")
        return True
    return False


def sync_logos(cfg, channels, out: Path, report):
    template = cfg["logo"]["upstream_template"]
    logo_dir = out / "logo"
    logo_dir.mkdir(exist_ok=True)

    def one(name):
        try:
            data = fetch(template.format(name=urllib.parse.quote(name)), 15)
            if data[:4] == b"\x89PNG" or data[:3] == b"\xff\xd8\xff" or \
                    data[:4] == b"RIFF":
                (logo_dir / f"{name}.png").write_bytes(data)
                return True
        except Exception:
            pass
        return False

    with concurrent.futures.ThreadPoolExecutor(16) as ex:
        ok = sum(ex.map(one, channels))
    report.append(f"台标同步 {ok}/{len(channels)}")


def logo_url(cfg, base, name, for_tvbox=False):
    if cfg["logo"].get("sync_to_self") or cfg["logo"].get("mode") == "self":
        return f"{base}/logo/" + ("{name}.png" if for_tvbox
                                  else urllib.parse.quote(name) + ".png")
    template = cfg["logo"]["upstream_template"]
    return template if for_tvbox else template.format(
        name=urllib.parse.quote(name))


def publish(cfg, channels, out: Path, report, probe_stats):
    base = cfg["base_url"].rstrip("/")
    out.mkdir(parents=True, exist_ok=True)
    by_cat = {}
    for name, streams in channels.items():
        by_cat.setdefault(classify(name), []).append((name, streams))

    txt, m3u = [], [f'#EXTM3U x-tvg-url="{base}/epg.xml.gz"']
    for cat in CATEGORIES:
        if cat not in by_cat:
            continue
        txt.append(f"{cat},#genre#")
        for name, streams in by_cat[cat]:
            for s in streams:
                txt.append(f"{name},{s.url}")
                m3u.append(f'#EXTINF:-1 tvg-id="{name}" tvg-name="{name}" '
                           f'tvg-logo="{logo_url(cfg, base, name)}" '
                           f'group-title="{cat}",{name}')
                m3u.append(s.url)
    (out / "live.txt").write_text("\n".join(txt) + "\n", encoding="utf-8")
    (out / "live.m3u").write_text("\n".join(m3u) + "\n", encoding="utf-8")

    def tvbox(playlist):
        return {"sites": [], "parses": [], "lives": [{
            "name": cfg.get("site_name", "我的电视直播"), "type": 0,
            "url": f"{base}/{playlist}", "playerType": 1,
            "ua": "okhttp/3.15", "timeout": 20,
            "epg": base + "/epg/{date}/{name}.json",
            "logo": logo_url(cfg, base, "", for_tvbox=True)}]}

    (out / "tvbox.json").write_text(json.dumps(tvbox("live.txt"),
                                    ensure_ascii=False, indent=2), "utf-8")
    (out / "tvbox-m3u.json").write_text(json.dumps(tvbox("live.m3u"),
                                        ensure_ascii=False, indent=2), "utf-8")
    now = datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S %Z")
    status = {"updated_at": now, "base_url": base,
              "channels": len(channels),
              "lines": sum(len(v) for v in channels.values()),
              "categories": {c: len(by_cat[c]) for c in CATEGORIES if c in by_cat},
              "probe": probe_stats, "report": report,
              "urls": {"tvbox": f"{base}/tvbox.json", "live_txt": f"{base}/live.txt",
                       "live_m3u": f"{base}/live.m3u", "epg": f"{base}/epg.xml.gz"}}
    (out / "status.json").write_text(json.dumps(status, ensure_ascii=False,
                                     indent=2), encoding="utf-8")
    (out / "channels.json").write_text(json.dumps(
        {n: [s.url for s in v] for n, v in channels.items()},
        ensure_ascii=False, indent=2), encoding="utf-8")
    rows = "".join(f"<li>{html.escape(c)}:{len(by_cat[c])} 个频道</li>"
                   for c in CATEGORIES if c in by_cat)
    links = "".join(f'<p>{k}<br><code>{html.escape(v)}</code> '
                    f'<button onclick="navigator.clipboard.writeText(\'{v}\')">复制</button></p>'
                    for k, v in status["urls"].items())
    (out / "index.html").write_text(
        f"<!doctype html><meta charset=utf-8><title>{html.escape(cfg.get('site_name','直播源'))}</title>"
        f"<h1>{html.escape(cfg.get('site_name','直播源'))}</h1>"
        f"<p>更新于 {now},共 {len(channels)} 个频道 / {status['lines']} 条线路。"
        f"把下面的 tvbox 地址填进 TVBox 配置订阅即可。</p>{links}<ul>{rows}</ul>",
        encoding="utf-8")
    return status


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "config/sources.json"))
    ap.add_argument("--out", default=str(ROOT / "public"))
    ap.add_argument("--base-url")
    ap.add_argument("--no-probe", action="store_true")
    ap.add_argument("--probe-mode", choices=["soft", "balanced", "strict"])
    ap.add_argument("--sync-logos", action="store_true")
    ap.add_argument("--fixture", help="offline playlist file for testing")
    args = ap.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    if args.base_url:
        cfg["base_url"] = args.base_url
    if args.sync_logos:
        cfg["logo"]["sync_to_self"] = True
    out, report, streams = Path(args.out), [], []

    if args.fixture:
        text = Path(args.fixture).read_text(encoding="utf-8")
        streams = parse_playlist(text, "fixture", 80)
        report.append(f"fixture 载入 {len(streams)} 条")
    else:
        for src in cfg["sources"]:
            if not src.get("enabled"):
                continue
            try:
                text = fetch(src["url"]).decode("utf-8", "ignore")
                got = parse_playlist(text, src["name"], src.get("priority", 50),
                                     src.get("type", "auto"))
                streams += got
                report.append(f"上游 {src['name']}: {len(got)} 条")
            except Exception as e:
                report.append(f"上游 {src['name']} 失败: {e}")

    if not streams:
        print("没有拿到任何线路,保留旧版输出不覆盖。", file=sys.stderr)
        print("\n".join(report), file=sys.stderr)
        return 2

    probe_cfg = cfg.get("probe", {})
    do_probe = probe_cfg.get("enabled", True) and not args.no_probe \
        and not args.fixture
    probe_stats = {"enabled": bool(do_probe)}
    if do_probe:
        # dedupe before probing to save time
        uniq = {s.url: s for s in streams}
        with concurrent.futures.ThreadPoolExecutor(
                probe_cfg.get("concurrency", 24)) as ex:
            list(ex.map(lambda s: probe(s, probe_cfg.get("timeout_seconds", 6)),
                        uniq.values()))
        mode = args.probe_mode or probe_cfg.get("mode", "soft")
        ok = sum(1 for s in uniq.values() if s.probe_ok)
        probe_stats.update({"mode": mode, "checked": len(uniq), "ok": ok})
        if mode == "strict":
            streams = [s for s in streams if s.probe_ok]
        elif mode == "balanced":
            ok_names = {s.name for s in streams if s.probe_ok}
            streams = [s for s in streams
                       if s.probe_ok or s.name not in ok_names]
    else:
        for s in streams:
            s.score = base_score(s)

    channels = merge(streams, cfg)
    if not channels:
        print("过滤后没有频道,保留旧版输出不覆盖。", file=sys.stderr)
        return 2

    if not args.fixture:
        sync_epg(cfg, channels, out, report)
        if cfg["logo"].get("sync_to_self"):
            sync_logos(cfg, channels, out, report)
    status = publish(cfg, channels, out, report, probe_stats)
    print(json.dumps(status, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
