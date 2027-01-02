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

## 下载 Windows 学习版

在 [GitHub Releases](https://github.com/baituoo/snow-retouch/releases/latest) 的 **Assets** 中下载文件名以 `Windows-x64-Setup.exe` 结尾的安装程序。安装程序已包含图像处理所需的 Python 运行库和推理模型。需要 Windows 10 或 11 x64、[Microsoft Edge WebView2 运行时](https://developer.microsoft.com/microsoft-edge/webview2/) 和 [Visual C++ x64 运行库](https://aka.ms/vs/17/release/vc_redist.x64.exe)。安装到当前 Windows 用户，无需管理员权限。

安装程序未签名。下载后可在 PowerShell 中运行 `Get-FileHash .\SnowRetouch-*-Windows-x64-Setup.exe -Algorithm SHA256`，与同一版本的 `.sha256` 文件核对。从开始菜单打开「像素雪糕 · 学习版」，点击「照片导入」或把照片拖到主页。首次启动时项目库为空。

学习版内置 **11 类、50 套雪糕原创练习配方**，含 6 套随照片测光的胶片配方。手动滤镜在「AI 色彩」中单独选择。此版使用独立调色与人像处理实现，未打包本机校准表、第三方预设库、原版程序或人物样片。各版本的预设、选区和肤质效果可能有所不同。

## 可以从哪里开始

| 想了解的功能 | 在程序里试一试 | 源码入口 |
| --- | --- | --- |
| 实时瘦脸 | 打开「人像 → 面部重塑」，拖动「瘦脸」观察轮廓。松手后显示高清结果，按 Esc 可取消拖动。WebGL 2 不可用时自动回退到本地预览 | [实时预览](frontend/ShapePreview.jsx) · [位移计算](app/shape_motion.py) · [WebGL 渲染](frontend/shapeGL.js) |
| 裁剪 | 按 C 进入裁剪。四边和四角都能拖动，选择「自由尺寸」可单独调整一条边。按 Enter 确认，按 Esc 取消 | [裁剪工具](frontend/CropTools.jsx) · [选区计算](frontend/cropGeometry.js) |
| 右侧功能栏 | 右键单击功能图标，选「图标和文本」或「仅图标」。这里的选择与顶部工具名称分别保存 | [功能栏](frontend/Panels.jsx) |
| 人物标签 | 打开「人像」时优先采用已指定的标签。未指定过分组时，程序会在本机估计并优先选中主要人物的分组。结果可能有误，可按 `Shift + A` 更正或选「未指定」停用该人物的建议 | [人物范围](frontend/portraitScope.js) · [本地识别](app/vision.py) |
| 背景调整 | 按 `T` 进入「图像」。打开纯色背景祛瑕疵，展开「祛瑕疵程度」分别调整背景和地面 | [图像面板](frontend/ImagePanel.jsx) · [背景处理](app/studio_background.py) |
| 证件照 | 在「证件照换背景」中试用推荐颜色、自定义渐变、本地图片和投影。选择「透明」后用 PNG、WebP 或 TIFF 导出，JPEG 使用白底 | [证件照处理](app/studio_background.py) |
| 换天空 | 从蓝天、明亮蓝天、霞光、星空中选择本地生成的天空，或在「我的」中导入图片。人景调色和水面反射可分开调节，没有识别到天空时保留原图 | [天空生成与合成](app/sky_tools.py) |
| 祛痘与肤质 | 展开「祛斑祛痘」，分别调节祛痘、祛斑和质感保留。将主项归零查看从属控件的状态 | [瑕疵修复](app/blemishes.py) · [肤质处理](app/complexion.py) · [人像合成](app/portrait.py) |
| 眼角细纹 | 在「人像 → 祛除瑕疵 → 面部祛纹」调节「祛眼周纹」。点击链条可单独调一侧，双击标题重置双眼。按住照片检查睫毛和眼尾纹理 | [眼周祛纹](app/eye_wrinkles.py) · [左右调节](frontend/FacePanel.jsx) |
| 人像与背景分区 | 按 `Ctrl + W` 打开局部，比较主体、背景和自定义蒙版。缩小脸型后检查选区边缘 | [选区](app/selections.py) · [局部编辑](frontend/Local.jsx) |
| 多人合照 | 按 `Shift + A` 预览人物分组，按住画面查看修改前的效果。点「完成」后可以一次撤销整组调整 | [人物分组](frontend/FaceGroups.jsx) · [面身肤色](app/complexion.py) |
| 跨图同步 | 在「局部」里按 `Ctrl + Shift + S`，选「仅局部」再单独勾选水面。默认叠加。整批撤销用 `Ctrl + Alt + Z` | [同步窗口](frontend/MaskTransfer.jsx) · [选区与参数](frontend/transferLogic.js) |
| 后期调色 | 按 `Ctrl + Shift + E`，在局部调整中复用原蒙版。调节曲线或 HSL 后，从重置菜单单独清除后期调色 | [后期面板](frontend/PostPanel.jsx) · [渲染顺序](app/engine.py) |
| 导出 | 按 `Shift + E`，设置长边、JPG 或 WebP 文件大小，给不同画幅设置水印并同时保存无水印副本 | [导出选项](frontend/ExportOptions.jsx) · [编码](app/photos.py) · [水印合成](app/layers.py) |
| 预设与调色 | 试用「清透肤感」「湖畔晴风」「胶片 · 麦芽」，查看人像、白平衡、影调、曲线和 HSL。用重置菜单单独清除某类效果 | [配方生成](tools/study_data.py) · [预设逻辑](frontend/presetLogic.js) · [调色](app/color.py) |
| 原片对照 | 在单视图长按照片，松开恢复。视图菜单支持滑动对比、对比视图和参考视图 | [编辑画布](frontend/Stage.jsx) · [对比视图](frontend/Comparison.jsx) |
| 桌面交互 | 拖到屏幕边缘测试窗口贴靠，触摸屏双指缩放，`Ctrl + 0` 恢复合适大小 | [窗口](app/SnapFrame.cs) · [触摸](frontend/photoTouch.js) |

「图像」中的生成式任务提供本次会话的编辑说明草稿。当前桌面版不会连接 GPT、读取 API 密钥或发送照片。部分任务可跳转到本地处理工具。[图像接口](app/image_ai.py) 中的 `edit_with_client` 供后续开发使用，需要单独提供客户端、模型、PNG 数据和当次授权。桌面消息通道只开放草稿校验。

## 从干净的源码目录构建

### 1. 编译前端

以下步骤适用于 Release 所附的学习版源码快照。解压后在根目录打开 PowerShell。本项目使用 npm 锁文件，本机验证环境为 Node.js 24。以下步骤无需安装桌面运行库。

```powershell
npm.cmd ci
npm.cmd run build
node tests\histogram.cjs
node tests\mask_transfer.cjs
node tests\study_presets.cjs
```

产物位于 `app/ui/`。编辑器通过 [WebView2 消息桥](frontend/bridge.js) 调用 [本地工作进程](app/worker.py)。直接在浏览器打开 `app/index.html` 无法完成照片导入和渲染。

### 2. 准备桌面依赖

本机构建使用 PowerShell 7、.NET Framework 4.x 的 x64 C# 编译器和 Microsoft Edge WebView2 运行时。请使用有权使用的本地依赖，并保持以下相对路径。

| 位置 | 本机需要准备的内容 |
| --- | --- |
| `runtime/python.exe` | Python 3.11 x64。本项目使用 3.11.9 嵌入式发行版。将 [requirements.txt](requirements.txt) 中的依赖安装到 `runtime/Lib/site-packages/` |
| `runtime/` | 同一版本的 `Microsoft.Web.WebView2.Core.dll`、`Microsoft.Web.WebView2.WinForms.dll` 和 x64 `WebView2Loader.dll`。本机使用 1.0.3537.50 |
| `models/` | 人脸、人体、手部和分割模型 `face.task`、`pose.task`、`hand.task`、`segment.tflite`、`yunet.onnx`、`matte.onnx` |
| `models/` | 人物标签建议模型 `groups.onnx`，来自 Intel Open Model Zoo 的 [age-gender-recognition-retail-0013](https://github.com/openvinotoolkit/open_model_zoo/tree/2023.0.0/models/intel/age-gender-recognition-retail-0013)。可用[转换脚本](tools/convert_face_groups.py)处理官方 FP16 文件。模型不可用或置信度不足时，已检测到人脸的照片会默认选中「单人」 |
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
pwsh -NoProfile -File .\tools\build.ps1 -Study
.\像素雪糕.exe
```

启动后新建项目，导入自己有权使用的照片。排查肤质模型的显卡兼容问题时可运行 `.\像素雪糕.exe --cpu`。编辑时用 `Shift + S` 开关预设栏，用 `Ctrl + Z` 撤销，按 `Shift + E` 导出副本。

### 4. 验证与打包

准备好上面的 Python 环境后，可先运行不依赖人物样片的测试。

```powershell
.\runtime\python.exe -B -X utf8 tests\test_export.py
.\runtime\python.exe -B -X utf8 tests\test_body_tone.py
node tests\image_logic.cjs
```

- **安装包构建**　[打包脚本](tools/build_installer.py) 默认从 [原创配方定义](tools/study_data.py) 重新生成数据。另需准备 `build/public-release/` 下的 NSIS 3（`nsis/Bin/makensis.exe` 和 `nsis/COPYING`）、GPL 与 LGPL 3.0 许可全文（`GPL-3.0.txt` 与 `LGPL-3.0.txt`）和 `pi_heif-1.4.0-cp311-cp311-win_amd64.whl`。依赖和模型文件须与脚本中的清单、版本和摘要一致。运行 `.\runtime\python.exe -B -X utf8 tools\build_installer.py 2027.1.2.7 --run study`，会在新的 `build/public-release/study/` 目录输出安装程序与校验文件。
- **测试资料**　完整的桌面交互和渲染回归测试依赖本机测试照片。它们不参与公开版打包。只测试前端逻辑时无需照片。
- **个人数据**　学习版将项目数据库、缩略图、预设缓存和 WebView2 配置保存在 `%LOCALAPPDATA%\SnowRetouchStudy\`。项目记录原片路径。卸载保留项目、原片和导出文件。请勿提交工作区、账户数据、备份或缓存。
- **提交前检查**　[.gitignore](.gitignore) 按目录和文件类型限制提交范围。先用 `git status --short`、`git diff --cached --stat` 和 `git diff --cached` 复核实际内容。避免强制添加照片、模型、打包产物、日志或含图片的 HTML 报告。

## 使用范围

**仅供学习参考，不作为商用使用。** 本仓库未授予项目整体的开源或商用许可。[licenses/](licenses/) 保留第三方许可与署名信息。请在取得相应授权后再使用相关依赖、模型或素材。
