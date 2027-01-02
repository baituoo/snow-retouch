<p align="center">
  <img src="assets/readme/logo.png" alt="像素雪糕 Logo" width="88" height="88">
</p>

<h1 align="center">像素雪糕 · Snow Retouch</h1>

> **仅供学习参考，不作为商用使用。**
>
> 本项目公开源码，供个人学习与研究。请勿将源码、预设或构建产物用于商业服务、销售或分发。第三方代码、模型和素材各自适用其原有许可。项目仅用于技术研究，不代表像素蛋糕官方。

像素雪糕是一款 Windows x64 本地人像修图实验程序。可以从一张照片出发，观察人像精修、全局调色和局部蒙版怎样共同影响最终画面。界面用 React 编写，C# 通过 WebView2 承载编辑器，Python 负责图像处理和本地推理。

![像素雪糕学习版的人像精修界面，右侧显示预设列表和人像调节面板](assets/readme/editor.jpg)

*Windows 学习版实机截图。演示样片由 AI 生成，已应用「湖畔晴风」预设。*

**仓库提供源码与数值配方。** 只看界面代码、构建前端或测试直方图，无需照片和模型。运行完整桌面功能还需在本机准备 Python 运行库、WebView2 组件及匹配的模型文件。仓库不包含安装包、人物样片或原版软件。

## 可以从哪里开始

| 想了解的功能 | 在程序里试一试 | 源码入口 |
| --- | --- | --- |
| 祛痘与肤质 | 展开「祛斑祛痘」，分别调节祛痘、祛斑和质感保留。将主项归零查看从属控件的状态 | [瑕疵修复](app/blemishes.py) · [肤质处理](app/complexion.py) · [人像合成](app/portrait.py) |
| 人像与背景分区 | 按 `Ctrl + W` 打开局部，比较主体、背景和自定义蒙版。缩小脸型后检查选区边缘 | [选区](app/selections.py) · [局部编辑](frontend/Local.jsx) |
| 预设与调色 | 应用「奶油肌」或「旅拍-湖蓝微光」，查看人像、白平衡、影调、曲线和 HSL。用重置菜单单独清除某类效果 | [预设逻辑](frontend/presetLogic.js) · [参数转换](app/pixparams.py) · [调色](app/color.py) |
| 原片对照 | 在单视图长按照片，松开恢复。视图菜单支持滑动对比、对比视图和参考视图 | [编辑画布](frontend/Stage.jsx) · [对比视图](frontend/Comparison.jsx) |
| 桌面交互 | 拖到屏幕边缘测试窗口贴靠，触摸屏双指缩放，`Ctrl + 0` 恢复合适大小 | [窗口](app/SnapFrame.cs) · [触摸](frontend/photoTouch.js) |

## 从干净的源码目录构建

### 1. 编译前端

在仓库根目录打开 PowerShell。本项目使用 npm 锁文件，本机验证环境为 Node.js 24。以下步骤无需安装桌面运行库。

```powershell
npm.cmd ci
npm.cmd run build
node tests\histogram.cjs
```

产物位于 `app/ui/`。编辑器通过 [WebView2 消息桥](frontend/bridge.js) 调用 [本地工作进程](app/worker.py)。直接在浏览器打开 `app/index.html` 无法完成照片导入和渲染。

### 2. 准备桌面依赖

本机构建使用 PowerShell 7、.NET Framework 4.x 的 x64 C# 编译器和 Microsoft Edge WebView2 运行时。请使用有权使用的本地依赖，并保持以下相对路径。

| 位置 | 本机需要准备的内容 |
| --- | --- |
| `runtime/python.exe` | Python 3.11 x64。本项目使用 3.11.9 嵌入式发行版。将 [requirements.txt](requirements.txt) 中的依赖安装到 `runtime/Lib/site-packages/` |
| `runtime/` | 同一版本的 `Microsoft.Web.WebView2.Core.dll`、`Microsoft.Web.WebView2.WinForms.dll` 和 x64 `WebView2Loader.dll`。本机使用 1.0.3537.50 |
| `models/` | 人脸、人体、手部和分割模型 `face.task`、`pose.task`、`hand.task`、`segment.tflite`、`yunet.onnx`、`matte.onnx` |
| `models/` | 肤质与瑕疵模型 `skin.onnx`、`spots.onnx`，以及选区模型 `pet.tflite`、`point.tflite`、`landscape.onnx`、`garment.onnx` |

使用嵌入式 Python 时，核对 `runtime/python311._pth`。本机使用以下内容，让工作进程能找到依赖和 `app/` 中的模块。

```text
python311.zip
.
Lib/site-packages
../app

import site
```

同名模型的输入、输出和预处理需要与 [vision.py](app/vision.py) 和 [selections.py](app/selections.py) 匹配。可查阅 [选区模型来源说明](licenses/Selections.txt)、[肤质模型转换脚本](tools/convert.py) 和 [服装分割转换脚本](tools/pack_garments.py)。转换工具另需开发依赖及对应源模型。`npm ci` 和前端构建不会下载这些模型。

### 3. 生成并运行桌面程序

```powershell
pwsh -NoProfile -File .\tools\build.ps1
.\像素雪糕.exe
```

启动后新建项目，导入自己有权使用的照片。显卡兼容性排查可运行 `.\像素雪糕.exe --cpu`。编辑时用 `Shift + S` 开关预设栏，用 `Ctrl + Z` 撤销，按 `Shift + E` 导出副本。

## 验证和数据边界

准备好上面的 Python 环境后，可先运行不依赖人物样片的测试。

```powershell
.\runtime\python.exe -B -X utf8 tests\test_catalog.py Catalog
.\runtime\python.exe -B -X utf8 tests\test_presets.py Files
node tests\presets.cjs
```

- **测试资料**　完整的渲染、桌面交互和打包检查依赖本机样片或对照资料。`tools/package.py` 还需要本机的 `docs/` 和 `samples/`。这些资料未随仓库发布。
- **预设来源**　11 组、50 套推荐预设的数值、AI 调色汇总统计及部分相机和滤镜拟合系数用于本地对照学习。部分来自对已有软件配置和画面的观察。仓库没有收录原版模型权重、原版程序或资源包。雪糕使用独立的处理实现，参数相同也可能产生不同效果。
- **个人数据**　项目数据库、缩略图、历史记录、预设缓存和 WebView2 配置存放在 `%LOCALAPPDATA%\SnowRetouch\`。项目记录原片路径。可选的本机预设来源只在本地配置，勿提交工作区、账户数据、备份或缓存。
- **提交前检查**　[.gitignore](.gitignore) 按目录和文件类型限制提交范围。先用 `git status --short`、`git diff --cached --stat` 和 `git diff --cached` 复核实际内容。避免强制添加照片、模型、打包产物、日志或含图片的 HTML 报告。

## 使用范围

**仅供学习参考，不作为商用使用。** 本仓库未授予项目整体的开源或商用许可。[licenses/](licenses/) 保留第三方许可与署名信息。请在取得相应授权后再使用相关依赖、模型或素材。
