"""Generate a portable audit using only the two bundled, non-identifying dictionaries."""
from collections import Counter
from pathlib import Path
import json

ROOT=Path(__file__).resolve().parent.parent
TAG={1:"人像",2:"色彩",3:"AI 色彩",4:"组合"}
CH={"rgb":"RGB","lum":"亮度","r":"红","g":"绿","b":"蓝"}


def load(name):
    return json.loads((ROOT/"app"/(name+".json")).read_text("utf8"))


def table():
    groups=load("preset_catalog")
    fixed=load("preset_fixed")
    items=[item for rows in groups.values() for item in rows]
    missing=[x["name"] for x in items if x["name"] not in fixed]
    counts=Counter(x["tag"] for x in items)
    ai=sum(bool(x.get("ai")) for x in items)
    n=lambda key:sum(bool(r["params"].get(key)) for r in fixed.values())
    filters=[name for name,r in fixed.items() if r["params"].get("style")]
    assert {k:(fixed[k]["params"]["style"],fixed[k]["params"]["strength"]) for k in filters}=={
        "婚礼跟拍":("ft19",80),"写真-清冷古风":("ft43",50)}
    assert not missing and len(fixed)==len(items)==50
    recipes=json.loads((ROOT/"frontend/recipes.json").read_text("utf8"))
    names={k:title for series in recipes["looks"].values() for k,title,*rest in series}
    styles=load("look_catalog")
    all_styles=[v for rows in styles.values() for v in rows]
    ai_styles=sum("lookNo" in r for r in all_styles)
    cameras=sum("cameraNo" in r for r in all_styles)
    assert (ai_styles,cameras,len(names))==(17,13,92)
    exceptions="，".join(f"「{k}」使用{names[fixed[k]['params']['style']]} {fixed[k]['params']['strength']}%" for k in sorted(filters))
    lines=[f"""# 像素雪糕 · 推荐预设核对表

参考 Windows 版像素蛋糕 10.0.5.0。推荐列表的 **{len(groups)} 组、{len(items)} 套**均已匹配本机配置文件，其中包括 {len(groups['胶片'])} 套胶片和 {len(groups['旅拍'])} 套旅拍。表中统计的是文件内可识别的设置。相同的数值仍可能因 AI 基础、选区或渲染算法不同而产生不同的画面。

[观看新版操作演示](新版预设演示.mp4) · [预设详情](新版参数.png) · [局部调整](新版局部预设.png) · [人像实测](人像实测.md)

## 查看参数

在「推荐」双击一个可用预设。编辑后或重开项目时，点预设栏的调节按钮，再点「上次应用」可直接[查看已有调整](新版对照.png)。点「人像」核对分组，点「全图调色」查看白平衡、影调、曲线和 HSL，点「局部蒙版」选择具体区域。编辑面板上，曲线和 HSL 的小黄点标记了当前有调整的通道。

- **预设目标**显示当前原片在完整应用预设时的目标值，含已解析的 AI 基础调色。
- **本图当前**显示应用范围、强度和保留选项共同作用后的数值。打开详情面板本身不会再次调色。
- **文件调节值**在有 AI 偏移的套系中显示调色文件本身的设定。相对值从中性状态换算，不含这张照片的 AI 基础值。

## 分类和来源

- 名称按本机推荐目录及可见的原版列表排列。39 个名称的类型来自本地推荐表，新增 11 个名称按原版「组合预设」筛选结果归类。目录共有人像 {counts[1]} 套、色彩 {counts[2]} 套、组合 {counts[4]} 套。「AI色彩预设」独立分类在这次观察中为空。
- **AI 标记**来自推荐记录的风格关联字段，有 {ai} 条，**AI 基础风格**来自套系文件中的实际调色参数，已读取 {n('aiLook')} 套。两列含义不同，新增条目没有查到推荐表标记时保留为空。
- 预设数值来自本地参数文件。能对应到当前原片的操作记录时，优先采用已核对的应用值。程序按预设类型和明确的风格编号筛选，防止把此前操作中留存的滤镜误算到新套系里。未读取原版进程内存。
- 版本不同的预设文件可能省略某些控件。在原版连续操作中，「旅拍-西域沙漠」之后的五套旧格式旅拍会沿用祛汗珠与脚部祛青筋设置。雪糕保留当前照片在这两项上的值，新照片不会凭空得到前一次操作的设置。同样的逻辑用于「新生儿-爱婴上门」的祛木偶纹和衣物祛瑕疵。
- 富士 NC、富士 NN、理光正片、理光负片、全能 400 的 3.9.2 格式文件均省略「提胸」与「颅顶调整（头顶）」。富士 NC 的历史记录显示这两项会随上一步变化。雪糕对五套同格式预设保留本图已有值，包括单人和分组设置。新照片从无效果开始时不会带入其他操作的数值。若文件明确写入值，仍按文件处理。
- {n('cameraLook')} 套带相机风格。手动选滤镜请到「AI 色彩 → 滤镜」。只有 {len(filters)} 套有明确的滤镜号，{exceptions}。仅人像应用时保留已有调色和手选滤镜。
- 现有文件中，全图包含点曲线 {n('curves')} 套、参数曲线 {n('paramCurve')} 套、HSL {n('hsl')} 套、可选颜色 {n('selective')} 套。各项可以同时存在。下表的曲线和 HSL 按文件全图层统计，AI 计算及局部蒙版还可带来其他调整。

## 数值举例

| 预设 | 核对内容 |
| --- | --- |
| 胶片人像-富士NC | 相机风格 02，程度 100%，颗粒 60，暗角 −45，中点 30，无滤镜。文件色温 +7、色调 −1。开启自动白平衡和自动曝光时，湖边样片显示 0、−1、+0.65 EV |
| 胶片人像-徕卡M9 | 相机风格 06，程度 100%，暗角 −50，中点 30。文件色温 +9、色调 +3，开启自动白平衡时随照片重算，无滤镜 |
| 胶片-蓝冰 | 高光 −20，橙色 HSL 为 0 / +10 / +10，蓝通道点曲线为 (0,0)、(120,134)、(180,187)、(255,255) |
| 旅拍-湖蓝微光 | 文件曝光偏移 +0.10 EV。湖边同图缓存核对得到曝光 +0.50 EV、对比度 −1、高光 −12、阴影 −8。换图后基础调色会变化 |
| 旅拍-湖蓝微光 | RGB 曲线从 (6,0) 起。人物、背景、皮肤、水面、天空、衣服、嘴唇共 7 个区域，水面曝光 −0.15 EV |
| 旅拍-湖蓝微光 | 男组祛胡须 30，祛胡青和祛胡渣各 80。长辈女组发色为栗棕，程度 60。儿童组身体祛瑕疵 0 |
| 旅拍-华灯古韵 | 噪点消除 22，细节保留 70，女性全脸丰盈 25、额头 20、眼窝 5、眼头调整开 |
| 湖蓝微光、华灯古韵、苗寨银辉、草原旷野、西域沙漠 | 女性组左右亮眼均 40，眼白左 80 右 100，眼瞳左 45 右 80，高光均 40 |
| 全家福-自然 | 男性眼镜祛反光 100 |
| 孕妇-自然通用、孕妇-身型美化 | 长腿 17，细分大腿 80、小腿 80 |
| 油画-浓郁 | RGB、红、绿、蓝四条曲线，8 个 HSL 通道，颗粒 30 |
| 油画-夏日 | RGB 曲线、5 个 HSL 通道 |
| 新生儿 | 仅儿童分组含参数，身体祛瑕疵 70，婴幼儿项 80。用 Shift + A 指定分组 |

## 一览表

「基础」列中的 AI 数字表示风格编号，后面的百分数表示程度。CS 表示相机风格。HSL 列记录有调节的颜色通道数。横线表示未在该套系的对应字段读到有效设定。

| 分组 | 名称 | 类型 | 基础 | 曲线 | HSL | 滤镜 |
| --- | --- | --- | --- | --- | --- | --- |"""]
    for name,series in groups.items():
        for item in series:
            title=item["name"]
            mark=TAG[item["tag"]]+(" · AI" if item.get("ai") else "")
            prefix=f"| {name} | {title} | {mark} |"
            if title not in fixed:
                lines.append(prefix+" 待读取 | — | — | — |")
                continue
            r=fixed[title]
            assert r["tag"]==item["tag"]
            p=r["params"]
            base="—"
            if r.get("lookNo"):base=f"AI {r['lookNo']:02} · {r['lookAmount']}%"
            elif r.get("cameraNo"):base=f"CS {r['cameraNo']:02} · {r['lookAmount']}%"
            curves=[label for code,label in CH.items() if code in p.get("curves",{})]
            if p.get("paramCurve"):curves.append("参数")
            ft=f"{names[p['style']]} {p['strength']}%" if p.get("style") else "—"
            lines.append(prefix+f" {base} | {'、'.join(curves) or '—'} | {len(p.get('hsl',{})) or '—'} | {ft} |")
    lines.append(f"""
## AI 色彩目录

「色彩风格」有 {ai_styles} 个 AI 风格和 {cameras} 个相机模拟，下表按菜单列出编号。另有 {len(names)} 种独立滤镜，同一滤镜出现在多个分类时只计一次。

| 分组 | 选项 | 编号 |
| --- | --- | --- |""")
    for group,rows in styles.items():
        for row in rows:
            code=f"CS {row['cameraNo']:02}" if row.get("cameraNo") else f"AI {row['lookNo']:02}"
            lines.append(f"| {group} | {row['name']} | {code} |")
    lines.append("""
## 如何理解差异

- [同图预设实测](同图预设结果.md)将三个样片的全图、面部、身体和背景分别统计。原版参考来自编辑区预览。各套系的调节值与预览效果分开核对。
- 13 种相机风格的曲线、暗角、颗粒和自动选项会联动。富士 NC 程度降低时会降低联动颗粒，暗角保留原值。成像响应由色卡拟合。自动测光参考人脸亮度和高光余量。
- 已关联原版来源时，雪糕仅在同一原片且检测框明确对应时沿用已有成年人物分组。按 **Shift + A** 检查或手动指定。独立运行默认使用通用值。

- 「原片缓存」会核对原片路径、文件大小和修改时间。可用时合并相应的 AI 基础值、风格程度和相对调节量。其他照片可能得到不同的白平衡、曝光、曲线和 HSL。
- 「随图估算」参考本机样本。「离线估算」使用汇总统计和照片本身的亮度、白平衡估算全图及主体、背景的基础值。不足以估算时采用样本中值，面板也支持手动选择固定中值或本机样本。
- 保存与同步默认复制当前数值。勾选「按目标照片重算 AI 色彩」时，未手调的基础值随目标照片改变，已有手调值、预设混合比例和 AI 程度保留。可查看[设置截图](新版同步.png)。
- 「婚纱-浅色内景」和「婚纱-深色内景」的旧文件给出衣物祛褶皱 50，原版应用记录写入上衣 50 和下装 50，另有衣服边缘平整 80。[衣物调整](新版衣物.png)可分别更改各组子项。
- 相机色彩响应、滤镜、发色、磨皮和体型等由雪糕本地算法模拟。选区编号、顺序、组合与数值从文件读取，具体语义和边界由本地识别重建。多人重叠、遮挡、局部光照和细小人物都会影响结果。
- 需要同时保留底图和参数时请备份原片与雪糕项目。导出生成单独的成片。随附包只含固定设置、合并统计和软件自带示例，不含个人项目库、原片、操作记录或逐张照片的 AI 表。""")
    return "\n".join(lines)+"\n"


if __name__=="__main__":
    report=table()
    (ROOT/"docs/预设核对.md").write_text(report,"utf8")
    print("Preset audit written",len(report),"characters")
