; Build from a clean, audited payload. The editor stores user data outside it.
Unicode true
RequestExecutionLevel user
ManifestDPIAware true
SetCompressor /SOLID lzma
SetCompressorDictSize 32
SetDatablockOptimize on
CRCCheck force
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "x64.nsh"
!ifdef STUDY
!define PRODUCT "像素雪糕 · 学习版"
!define EDITION_ID "SnowRetouchStudy"
!else
!define PRODUCT "像素雪糕"
!define EDITION_ID "SnowRetouch"
!endif
!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${EDITION_ID}"
!define EXE "像素雪糕.exe"
!define MUI_ICON "${PAYLOAD}\app\snow.ico"
!define MUI_UNICON "${PAYLOAD}\app\snow.ico"
!define MUI_ABORTWARNING
Name "${PRODUCT}"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\${EDITION_ID}"
BrandingText "Snow Retouch   ·   Windows x64"
VIProductVersion "${VERSION}"
VIAddVersionKey /LANG=2052 "ProductName" "${PRODUCT}"
VIAddVersionKey /LANG=2052 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=2052 "FileDescription" "${PRODUCT} Windows x64 安装程序"
VIAddVersionKey /LANG=2052 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=2052 "LegalCopyright" "Snow Retouch contributors"
ShowInstDetails nevershow
ShowUninstDetails nevershow
Var Portable
Var HadPrevious
Var Handle
!define MUI_WELCOMEPAGE_TITLE "安装${PRODUCT}"
!define MUI_WELCOMEPAGE_TEXT "本地人像精修与调色   ·   ${VERSION}$\r$\n$\r$\n仅供学习参考，不作为商用使用。$\r$\n$\r$\n安装到当前用户的应用目录，并添加开始菜单快捷方式。升级前请先退出像素雪糕。$\r$\n$\r$\n需要 Windows x64 和 Microsoft Edge WebView2 运行时。安装包不含示例照片，请导入你自己的照片。"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "安装完成"
!define MUI_FINISHPAGE_TEXT "从开始菜单打开像素雪糕，点击「照片导入」开始修图。$\r$\n$\r$\n项目和编辑记录保存在本机。卸载时会保留项目、原片和导出文件。"
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "启动像素雪糕"
!define MUI_FINISHPAGE_RUN_FUNCTION StartEditor
!define MUI_FINISHPAGE_SHOWREADME
!define MUI_FINISHPAGE_SHOWREADME_TEXT "创建桌面快捷方式"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION AddShortcut
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"

Function .onInit
  SetShellVarContext current
  ${IfNot} ${RunningX64}
    MessageBox MB_OK|MB_ICONSTOP "像素雪糕需要 64 位 Windows。" /SD IDOK
    SetErrorLevel 1
    Abort
  ${EndIf}
  System::Call 'kernel32::CreateMutexW(p 0,i 0,w "Local\SnowRetouchInstaller")p.r0?e'
  Pop $1
  StrCpy $Handle $0
  ${If} $1 = 183
    MessageBox MB_OK|MB_ICONSTOP "另一个安装程序正在运行。" /SD IDOK
    SetErrorLevel 2
    Abort
  ${EndIf}
  StrCpy $Portable 0
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/PORTABLE" $1
  ${IfNot} ${Errors}
    ; Portable extraction is intentionally silent and requires an empty,
    ; explicit destination. It does not register or launch the application.
    ${IfNot} ${Silent}
    ${OrIf} $INSTDIR == "$LOCALAPPDATA\Programs\${EDITION_ID}"
    ${OrIf} ${FileExists} "$INSTDIR\*.*"
      SetErrorLevel 3
      Abort
    ${EndIf}
    StrCpy $Portable 1
  ${Else}
    ; Do not accept an arbitrary /D path in installed mode.
    StrCpy $INSTDIR "$LOCALAPPDATA\Programs\${EDITION_ID}"
  ${EndIf}
  ClearErrors
FunctionEnd

Function StartEditor
  SetOutPath "$INSTDIR\Files"
  Exec '"$INSTDIR\Files\${EXE}"'
FunctionEnd

Function AddShortcut
  IfFileExists "$DESKTOP\${PRODUCT}.lnk" finished
  SetOutPath "$INSTDIR\Files"
  ClearErrors
  CreateShortcut "$DESKTOP\${PRODUCT}.lnk" "$INSTDIR\Files\${EXE}"
  IfErrors finished
  WriteRegDWORD HKCU "${UNKEY}" "DesktopShortcut" 1
  finished:
FunctionEnd

; The generated macro deletes only exact, relative package filenames,
; followed by non-recursive RmDir calls. Never remove arbitrary user files.
!include "${REMOVAL}"
Section "像素雪糕"
  StrCpy $HadPrevious 0
  ${If} ${FileExists} "$INSTDIR\Incoming\*.*"
  ${OrIf} ${FileExists} "$INSTDIR\Previous\*.*"
    Goto occupied
  ${EndIf}
  ${If} ${FileExists} "$INSTDIR\Files\*.*"
    ${IfNot} ${FileExists} "$INSTDIR\Files\SnowRetouch.sha256"
      Goto occupied
    ${EndIf}
    StrCpy $HadPrevious 1
  ${EndIf}
  SetDetailsPrint textonly
  DetailPrint "正在安装本地编辑器和图像处理模型…"
  SetDetailsPrint none
  ClearErrors
  SetOutPath "$INSTDIR\Incoming"
  IfErrors extractFailed
  File /r "${PAYLOAD}\*"
  IfErrors extractFailed
  SetOutPath "$INSTDIR"
  ${If} $HadPrevious = 1
    ClearErrors
    Rename "$INSTDIR\Files" "$INSTDIR\Previous"
    IfErrors busy
  ${EndIf}
  ClearErrors
  Rename "$INSTDIR\Incoming" "$INSTDIR\Files"
  ${If} ${Errors}
    ${If} $HadPrevious = 1
      Rename "$INSTDIR\Previous" "$INSTDIR\Files"
    ${EndIf}
    Goto extractFailed
  ${EndIf}
  ${If} $Portable = 1
    Goto done
  ${EndIf}
  ClearErrors
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  IfErrors registrationFailed
  SetOutPath "$INSTDIR\Files"
  IfFileExists "$SMPROGRAMS\${PRODUCT}.lnk" skipStart
  CreateShortcut "$SMPROGRAMS\${PRODUCT}.lnk" "$INSTDIR\Files\${EXE}"
  WriteRegDWORD HKCU "${UNKEY}" "StartShortcut" 1
  skipStart:
  WriteRegStr HKCU "${UNKEY}" "DisplayName" "${PRODUCT}"
  WriteRegStr HKCU "${UNKEY}" "Publisher" "Snow Retouch"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNKEY}" "DisplayIcon" "$INSTDIR\Files\${EXE},0"
  WriteRegStr HKCU "${UNKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${UNKEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegStr HKCU "${UNKEY}" "URLInfoAbout" "https://github.com/baituoo/snow-retouch"
  WriteRegDWORD HKCU "${UNKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNKEY}" "NoRepair" 1
  WriteRegDWORD HKCU "${UNKEY}" "EstimatedSize" ${KIB}
  IfErrors registrationFailed
  ${If} $HadPrevious = 1
    !insertmacro CleanFiles "Previous"
  ${EndIf}
  Goto done
  registrationFailed:
    MessageBox MB_OK|MB_ICONSTOP "无法登记安装信息。请检查当前用户的写入权限。" /SD IDOK
    SetErrorLevel 6
    Abort
  busy:
    MessageBox MB_OK|MB_ICONSTOP "请先关闭正在运行的像素雪糕，再重新安装。" /SD IDOK
    Goto failed
  occupied:
    MessageBox MB_OK|MB_ICONSTOP "安装目录中仍有未完成的安装或其他文件。为保留这些文件，本次安装已停止。" /SD IDOK
    SetErrorLevel 4
    Abort
  extractFailed:
    MessageBox MB_OK|MB_ICONSTOP "文件写入失败。请检查磁盘空间和目录权限。" /SD IDOK
  failed:
    SetOutPath "$TEMP"
    !insertmacro CleanFiles "Incoming"
    SetErrorLevel 5
    Abort
  done:
    SetDetailsPrint textonly
    DetailPrint "安装完成"
    SetErrorLevel 0
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  ReadRegStr $0 HKCU "${UNKEY}" "InstallLocation"
  ${If} $INSTDIR != "$LOCALAPPDATA\Programs\${EDITION_ID}"
  ${OrIf} $INSTDIR != $0
  ${OrIfNot} ${FileExists} "$INSTDIR\Files\SnowRetouch.sha256"
    SetErrorLevel 7
    Abort
  ${EndIf}
  SetOutPath "$TEMP"
  ClearErrors
  Rename "$INSTDIR\Files" "$INSTDIR\Removing"
  ${If} ${Errors}
    MessageBox MB_OK|MB_ICONSTOP "请先关闭像素雪糕，再重新卸载。" /SD IDOK
    SetErrorLevel 8
    Abort
  ${EndIf}
  SetDetailsPrint none
  !insertmacro CleanFiles "Removing"
  ReadRegDWORD $0 HKCU "${UNKEY}" "StartShortcut"
  ${If} $0 = 1
    Delete "$SMPROGRAMS\${PRODUCT}.lnk"
  ${EndIf}
  ReadRegDWORD $0 HKCU "${UNKEY}" "DesktopShortcut"
  ${If} $0 = 1
    Delete "$DESKTOP\${PRODUCT}.lnk"
  ${EndIf}
  DeleteRegKey HKCU "${UNKEY}"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  SetErrorLevel 0
SectionEnd
