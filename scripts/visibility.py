"""Metadata and themed reading lists derived from the published snapshot."""

import datetime as dt
import html
import json
import os
import re

BRAND = "大肥鱼社会化计划"
SIZE = 36
HOME = BRAND + " · Dafeiyu Socialization Project"
SECTIONS = {
    "stats": "查看每天新增的养成项目、七个维度的收录变化与 GitHub 星标增长榜，下载带日期的历史数据。",
    "guides": "第一次养大肥鱼，从设定称呼、建立共同记忆到开启主动聊天，按步骤选择合适的插件。",
    "taxonomy": "从人格、记忆、情感、学习、自主、社会和表达七个维度，理解养成项目能给互动带来哪些变化。",
    "updates": "按时间查看大肥鱼社会化计划的每次发布，回顾新收录的项目、功能改进和日常维护。",
    "submit": "推荐与大肥鱼、鲸鱼娘或 DeepSeek Harness 陪伴有关的开源项目，也可以提交纠错或移除申请。",
}
TOPICS = {
    "plugins": (
        "all",
        "大肥鱼插件大全",
        "在 DeepSeek Harness 里养鱼，先看项目支持的版本和安装方式。这里按星标列出图鉴中归为插件的项目。",
        "挑选时区分能直接安装的插件和需要搭配其他组件的扩展。打开项目原文，先确认自己的 DSH 版本、所需依赖和启用方式。",
        "?type=plugin&sort=stars",
    ),
    "start": (
        "book",
        "大肥鱼养成入门",
        "先从一个小目标开始，比如换个窗口后，她还记得你的昵称。这里挑出入门教程和人设模板，方便从一段对话试起。",
        "先设置称呼和语气，聊一件明天能继续的话题。换一个会话再问，看看她能否接上。最后再试主动消息，方便分辨每一步带来的变化。",
        "guides/",
    ),
    "memory": (
        "memory",
        "大肥鱼长期记忆插件与项目",
        "想让她记得你的喜好，还是能接着上周的故事往下聊？从项目记录的内容和唤起记忆的方式来选。",
        "可以用虚构的饮品偏好做个小测试。聊完换一个会话，再请她推荐饮品。改口后观察她能否更新旧印象，也看看记忆能否查看和删除。",
        "?category=memory",
    ),
    "chat": (
        "social",
        "怎么让大肥鱼主动找我聊天",
        "有些问候按时间发出，有些源于她刚看完的视频或想起的一段对话。选项目时，先弄清她为什么会来找你。",
        "从私聊开始，观察触发条件、最短发信间隔和静默时段。若你更喜欢偶尔收到一条有来由的分享，可以优先看由事件或心情触发的项目。",
        "?q=主动找我聊天",
    ),
    "life": (
        "agency",
        "大肥鱼自主生活与刷 B 站",
        "她独自刷到一个视频，可能写进日记，也可能隔天发给你。这里收集让角色自己安排活动、浏览内容和记录生活的项目。",
        "想让她浏览视频，可以先看项目是否支持只读模式。喜欢观察长期变化，可以看日记会不会影响她第二天的安排，以及哪些操作会对外发布。",
        "?category=agency",
    ),
    "desktop": (
        "expression",
        "鲸鱼娘桌宠与桌面陪伴",
        "想让鲸鱼娘住在屏幕一角，可以从桌面互动、语音回应和表情动作入手，先分清独立窗口与网页挂件。",
        "先核对操作系统和运行环境。想在工作时偶尔互动，看看是否有点击响应、免打扰或隐藏选项。想聊得更久，再查对话记忆如何保存。",
        "?q=桌面宠物",
    ),
    "messaging": (
        "identity",
        "大肥鱼 QQ 与微信互动",
        "把伙伴带到私聊或群聊前，先看她如何称呼不同的人，以及能否分清每个会话的记忆。",
        "打开详情核对具体支持的平台和接入方式。先在测试会话里用不同昵称聊天，再检查是否混用记忆、能否限制发言频率和关闭主动外发。",
        "?q=群聊",
    ),
    "hot": (
        "star",
        "最近热门的大肥鱼项目",
        "按近七天 GitHub 星标净增量看社区关注的变化。同样的增量下，总星标较多的项目排在前面。",
        "记录不足七天时从最早快照算起。尚无可比较快照的项目暂不参加排名。挑项目时也可以对照说明和实际使用场景。",
        "?sort=hot",
    ),
    "new": (
        "tide",
        "本周新收录的大肥鱼项目",
        "回看最近七个自然日首次进入图鉴的仓库，按收录时间从新到旧排列。这里使用图鉴首次收录时间，与仓库创建时间无关。",
        "同一项目更新星标、说明或重新审核时保留首次收录时间。集中补查期间也会收录早已发布的项目。",
        "?sort=added",
    ),
}


def first_seen(x):
    return x.get("first_listed_at") or x["last_checked_at"]


def collections_for(projects, day):
    cutoff = (dt.date.fromisoformat(day[:10]) - dt.timedelta(days=6)).isoformat()
    groups = {k: [] for k in TOPICS}
    for x in sorted(projects, key=lambda x: -(x.get("stars") or 0)):
        scene = x["admission"]["scene"]
        text = scene + " " + x["description_zh"]
        kind = x["resource_type"]
        if kind in ("plugin", "guide", "template"):
            groups["plugins" if kind == "plugin" else "start"].append(x)
        if "memory" in x["dimensions"] and re.search(
            "长期|长时|跨会话|跨对话|偏好|喜好|共同经历|下次|记住", text
        ):
            groups["memory"].append(x)
        if re.search(
            "主动.{0,8}(?:发消息|找你|搭话|发起对话|开口|发起聊天|私信|问候|联系|聊天|说话|对话|消息|来信|发来|打招呼)",
            text,
        ):
            groups["chat"].append(x)
        if "agency" in x["dimensions"] and re.search(
            "刷|日记|作息|安排|B ?站|bilibili", text, re.I
        ):
            groups["life"].append(x)
        if re.search("桌宠|桌面.{0,6}(伙伴|陪伴|精灵|宠物|挂件|鲸鱼娘)|桌面上", text):
            groups["desktop"].append(x)
        if re.search("QQ|微信|wechat", text, re.I):
            groups["messaging"].append(x)
        if x.get("star_delta_7d") is not None:
            groups["hot"].append(x)
        if cutoff <= first_seen(x)[:10] <= day[:10]:
            groups["new"].append(x)
    groups["hot"].sort(key=lambda x: -x["star_delta_7d"])
    groups["new"].sort(key=first_seen, reverse=True)
    return groups


def feature(x, cats):
    scene = x["admission"]["scene"]
    tags = [
        tag
        for pattern, tag in [
            ("刷.{0,2}B ?站|浏览B站", "自主刷 B 站"),
            ("主动.{0,6}(?:发来|搭话|私信|问候|聊天|对话|联系|发起|消息)", "主动聊天"),
            ("日记", "生活日记"),
            ("桌宠|桌面宠物", "桌宠互动"),
            ("群聊|群友", "群聊互动"),
            ("偏好|喜好", "记住喜好"),
            ("跨会话|长期记忆", "长期记忆"),
            ("语音", "语音互动"),
            ("好感度|亲密度", "关系养成"),
            ("人设|人格", "角色设定"),
            ("表情", "表情互动"),
        ]
        if re.search(pattern, scene, re.I)
    ]
    return "与".join(tags[:2]) or cats[x["primary_category"]]["title"]


def metadata(base, rel, title, desc, project=None, links=()):
    esc = lambda x: html.escape(x, quote=True)
    url = base + "/" + rel.removesuffix("index.html")
    full = title if rel == "index.html" else title + " · " + BRAND
    image = base + "/assets/share.jpg?v=friendship"
    tags = [
        f"<title>{esc(full)}</title>",
        f'<meta name="description" content="{esc(desc)}">',
    ]
    if not base:
        return "".join(tags)
    tags.extend(
        [
            f'<link rel="canonical" href="{esc(url)}">',
            f'<link rel="sitemap" type="application/xml" href="{esc(base)}/sitemap.xml">',
        ]
    )
    if rel == "index.html":
        for key, attr in (
            ("GOOGLE_SITE_VERIFICATION", "google-site-verification"),
            ("BING_SITE_VERIFICATION", "msvalidate.01"),
            ("BAIDU_SITE_VERIFICATION", "baidu-site-verification"),
        ):
            value = os.getenv(key, "").strip()
            if value:
                if not re.fullmatch(r"[\w.=-]{5,256}", value, re.ASCII):
                    raise ValueError("Invalid " + key)
                tags.append(f'<meta name="{attr}" content="{value}">')
    for k, v in {
        "og:type": "website",
        "og:locale": "zh_CN",
        "og:site_name": BRAND,
        "og:url": url,
        "og:title": full,
        "og:description": desc,
        "og:image": image,
        "og:image:type": "image/jpeg",
        "og:image:width": "1200",
        "og:image:height": "630",
        "og:image:alt": "大肥鱼社会化计划，从小鲸鱼到学会交朋友的鲸鱼娘",
        "twitter:card": "summary_large_image",
        "twitter:title": full,
        "twitter:description": desc,
        "twitter:image": image,
    }.items():
        attr = "name" if k.startswith("twitter") else "property"
        tags.append(f'<meta {attr}="{k}" content="{esc(v)}">')
    site = {
        "@type": "WebSite",
        "name": BRAND,
        "alternateName": "Dafeiyu Socialization Project",
        "url": base + "/",
    }
    page = {
        "@context": "https://schema.org",
        "@type": "CollectionPage" if links else "WebPage",
        "url": url,
        "name": full,
        "description": desc,
        "isPartOf": site,
        "inLanguage": "zh-CN",
        "image": image,
    }
    if project:
        page["mainEntity"] = {
            "@type": "SoftwareSourceCode",
            "name": project["repo"],
            "codeRepository": project["source_url"],
            "description": project["admission"]["scene"],
        }
    if links:
        page["mainEntity"] = {
            "@type": "ItemList",
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": i,
                    "name": name,
                    "url": base + "/" + target.removesuffix("index.html"),
                }
                for i, (name, target) in enumerate(links, 1)
            ],
        }
    if rel != "index.html":
        path = [("资源图鉴", base + "/")]
        if rel.startswith("topics/") and rel != "topics/index.html":
            path.append(("养成专题", base + "/topics/"))
        path.append((title, url))
        page["breadcrumb"] = {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": i, "name": n, "item": u}
                for i, (n, u) in enumerate(path, 1)
            ],
        }
    data = json.dumps(page, ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    tags.append(f'<script type="application/ld+json">{data}</script>')
    return "\n".join(tags)
