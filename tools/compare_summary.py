"""Emit the numeric-only report shipped with the portable build."""
from pathlib import Path
import json
from statistics import mean

ROOT=Path(__file__).resolve().parents[1]
metrics=json.loads((ROOT/"build/preset-match/compare-metrics.json").read_text("utf8"))
groups=metrics["groups"]
rows=[(g["title"],r) for g in groups for r in g["rows"] if not (r["reset"] or r["plain"])]
separate=[r for g in groups for r in g["rows"] if r["reset"]]
keys=("old","new","offline")
def scores(area,metric,source=rows):
    return [mean(r["metrics"][area][v][metric] for _,r in source) for v in keys]

def numbers(v):
    return " | ".join(f"{x:.2f}" for x in v)

def values(r,k,q="mae"):
    return [r["metrics"][k][v][q] for v in keys]

def docs():
    assert len(rows)==11 and len(separate)==4
    original,changed,independent=scores("all","mae")
    lines=[f"""# 同一张照片，同一个预设

对照像素蛋糕 10.0.5.0 的编辑区预览。测试选用湖边、庭院双人、棚拍三张样片，逐一重置后应用同名预设。**{len(rows)} 组完整对照**的全图平均变化误差从旧版的 {original:.2f} 降到新版的 {changed:.2f}。新版完全独立运行时为 {independent:.2f}。

## 数字怎么读

每个数字表示 8 位 RGB 通道的平均绝对误差，单位是 0 到 255 的色阶，越小越接近。全图和每个分区分别统计。以下每一组都用相同的照片文件，比较前已核对 SHA-256。

- 旧版为像素雪糕 {metrics['baseline']}，新版为 {metrics['version']}。
- 本机核对采用同一原片上可用的参数记录和已生成的 AI 调色表。匹配明确时沿用已有成年人物分组。相机自动曝光及白平衡由雪糕测光。
- 独立运行采用在干净工作目录中由内置预设生成的参数，不读取原版工程及人物分组。AI 风格用样本汇总、脸部亮度与前后景关系估算。手动指定人物组后，效果还会变化。

## 各分区平均误差

| 区域 | 旧版 | 新版本机核对 | 新版独立运行 |
| --- | ---: | ---: | ---: |"""]
    for key in ("all","skin","body","clothes","hair","background"):
        lines.append(f"| {metrics['labels'][key]} | {numbers(scores(key,'mae'))} |")
    lines.extend([f"| 成片直接差值，轻微平滑 | {numbers(scores('all','direct'))} |",
                  f"| 成片直接差值，未平滑 | {numbers(scores('all','raw'))} |"])
    prior_file=ROOT/"build/preset-match/compare-metrics-1832.json"
    if prior_file.exists() and metrics["version"]!="2027.01.01.1832":
        prior=json.loads(prior_file.read_bytes())
        def table(data):
            return {(g["id"],r["id"]):r for g in data["groups"] for r in g["rows"]
                    if not (r["plain"] or r["reset"])}
        before,now=table(prior),table(metrics)
        assert set(before)==set(now)
        assert [(g["sha256"],g["inset"]) for g in prior["groups"]]==[(g["sha256"],g["inset"]) for g in groups]
        a,b=prior["version"].split(".")[-1],metrics["version"].split(".")[-1]
        def pair(field,*,case=None,where="new"):
            def get(data):
                sample=[data[case]] if case else list(data.values())
                return mean(r["metrics"][field][where]["mae"] for r in sample)
            return get(before),get(now)
        def change(field,**kwargs):
            x,y=pair(field,**kwargs)
            return f"{x:.2f} → {y:.2f}"
        lines.append(f"""
## 与 {a} 版核对

用相同样片分别检查本机核对和独立运行。两套各有 11 个完整预设、4 个只保留一类效果的组合和 3 张无效果底图。本版重新执行了预设选择。湖边富士 NC 不再引入历史记录中其他操作留下的提胸和颅顶调整值。

| 本机核对的面部皮肤 | {a} | {b} |
| --- | ---: | ---: |""")
        for photo,name,label in (("main","cream","湖边"),("main","nc","湖边"),("court","nc","庭院"),("studio","nc","棚拍")):
            key=(photo,name)
            lines.append(f"| {label} · {now[key]['title']} | {numbers(pair('skin',case=key))} |")
        lines.append(f"| 11 组平均 | {numbers(pair('skin'))} |")
        lines.append(f"""
「奶油肌」的[祛痘与磨皮](人像实测.md)沿用雪糕本地模型。富士 NC 另用湖边与庭院两张只保留调色的照片，校准正曝光下的中间调暖色。棚拍未用于这次暖色校准。相机模拟的修正会影响相同颜色的其他物体，未添加滤镜。仍有部分区域误差略升。庭院富士 NC 的背景为 {change("background",case=("court","nc"))}，独立运行时的面部为 {change("skin",case=("court","nc"),where="offline")}。11 组衣物平均误差为 {change("clothes")}。""")
    lines.append("""
## 完整预设逐项对照

右侧两列取新版本机核对的分区变化误差。每组从无效果底图开始。表中只列实际比较过的预设和样片组合。

| 样片 | 预设 | 旧版全图 | 新版全图 | 独立全图 | 新版面部 | 新版背景 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |""")
    for title,r in rows:
        m=r["metrics"]
        lines.append(f"| {title} | {r['title']} | {numbers(values(r,'all'))} | {m['skin']['new']['mae']:.2f} | {m['background']['new']['mae']:.2f} |")
    lines.append("""
## 拆开人像与颜色

湖边样片用分类重置分别保留人像或调色。庭院双人最后一行单独选用富士 NC 相机模拟。

| 样片 | 操作 | 旧版 | 新版本机核对 | 新版独立运行 |
| --- | --- | ---: | ---: | ---: |""")
    for g in groups:
        for r in g["rows"]:
            if r["reset"]:
                lines.append(f"| {g['title']} | {r['title']} | {numbers(values(r,'all'))} |")
    lines.append("""
## 复核方法

1. 先在「示例照片」选湖边样片，点「无效果」，再选「旅拍-湖蓝微光」。分别看红衣、右侧反光水面、额头和颈部。按住照片可看原片。
2. 进入调色的「局部」，检查主体、背景、皮肤、水面、天空、衣服和嘴唇。只重置人像时，调色和这些局部参数保留。
3. 再从「无效果」应用「胶片人像-富士NC」。看颗粒、暗角和自动白平衡。换到棚拍时按 **Shift + A** 核对人物分组，尤其注意颈部肤色。
4. 显示设置、缩放比例、原图格式和程序版本都会影响外观。手动调整或旧项目中已有的预设值会被保留，复核前请从无效果重新应用。

## 误差和限制

- 先将两边的预览对齐到相同尺寸，剔除界面遮挡区域。湖边及庭院取 1251 × 838，棚拍取 671 × 838。原版参考保留预览水印。分区用同一套固定分割蒙版中置信度高于 90% 的部分。
- 对每个颜色通道先减去对应程序的无效果底图，再求两边变化的绝对差。主表使用标准差为 1.5 像素的高斯平滑来减轻缩放和颗粒干扰。直接差值不减底图，未平滑一行保留采样、颗粒与边缘的影响。每个组合权重相同。
- 这些样片也参与了调校，结果只能说明这批画面的差异。仅比较编辑预览，未比较原版付费导出。形变、细小瑕疵、肤质和发丝等仍会出现不同。棚拍的较暗肤色和肩颈是剩余误差较明显的区域。
- 50 套推荐预设的参数覆盖见[预设核对表](预设核对.md)。上表没有把其余未逐一对照的画面算进实测。原版截图和项目记录不随软件打包。""")
    return "\n".join(lines)+"\n"

if __name__=="__main__":
    (ROOT/"docs/同图预设结果.md").write_text(docs(),"utf8")
    print("Compared",len(rows),"complete and",len(separate),"isolated changes.")

