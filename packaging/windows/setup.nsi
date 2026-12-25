Unicode True
!include "MUI2.nsh"
!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\AniChapters"
Name "AniChapters v7.0"
OutFile "AniChapters-Setup-7.0-x64.exe"
InstallDir "$LOCALAPPDATA\Programs\AniChapters"
InstallDirRegKey HKCU "${UNKEY}" "InstallLocation"
RequestExecutionLevel user
SetCompressor /SOLID lzma
VIProductVersion "7.0.0.0"
VIAddVersionKey "ProductName" "AniChapters"
VIAddVersionKey "FileDescription" "AniChapters Setup"
VIAddVersionKey "FileVersion" "7.0"
VIAddVersionKey "LegalCopyright" "AniChapters contributors"
ManifestDPIAware true
!if /FileExists "assets\icons\app_icon.ico"
!define MUI_ICON "assets\icons\app_icon.ico"
!define MUI_UNICON "assets\icons\app_icon.ico"
!endif
!define MUI_ABORTWARNING
!define MUI_WELCOMEFINISHPAGE_BITMAP "assets\installer\installer.bmp"
!define MUI_WELCOMEFINISHPAGE_BITMAP_STRETCH FitControl
!define MUI_COMPONENTSPAGE_SMALLDESC
!define MUI_FINISHPAGE_RUN "$INSTDIR\AniChapters.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Launch AniChapters"
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!define MUI_FINISHPAGE_TITLE "AniChapters is ready"
!define MUI_FINISHPAGE_TEXT "Setup has finished. Select Launch AniChapters to open the app now."
Var IconFile
!define MUI_WELCOMEPAGE_TITLE "Welcome to AniChapters"
!define MUI_WELCOMEPAGE_TEXT "Create and review episode chapters on Windows.$\r$\n$\r$\nClose AniChapters before updating. Setup preserves your videos and settings.$\r$\n$\r$\nFFmpeg and MKVToolNix are separate tools for video processing and chapter merging.$\r$\n$\r$\nTitles are searched on AnimeThemes. The app checks GitHub for updates and shares a temporary session ID for usage counts. Disable counting in Settings."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_LINK "View releases on GitHub"
!define MUI_FINISHPAGE_LINK_LOCATION "https://github.com/56cla/AniChapters/releases"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
Function .onInit
System::Call 'kernel32::CreateMutexW(p 0, i 0, w "Local\AniChapters.Setup") p .r0 ?e'
Pop $1
StrCmp $1 183 0 +2
Abort
FunctionEnd

Section "AniChapters" SECMAIN
IfFileExists "$INSTDIR\AniChapters.exe" 0 ready
check_running:
ClearErrors
FileOpen $2 "$INSTDIR\AniChapters.exe" a
IfErrors busy
FileClose $2
Goto ready
busy:
MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Close AniChapters before updating." /SD IDCANCEL IDRETRY check_running
Abort
ready:
SectionIn RO
SetOutPath "$INSTDIR"
File /r "dist\AniChapters\*"
WriteUninstaller "$INSTDIR\Uninstall.exe"
StrCpy $IconFile "$INSTDIR\AniChapters-original.ico"
File /oname=AniChapters-original.ico "assets\icons\app_icon.ico"
Delete "$INSTDIR\AniChapters-blue.ico"
Delete "$INSTDIR\blue-icon.enabled"
WriteRegStr HKCU "${UNKEY}" "DisplayName" "AniChapters"
WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "7.0"
WriteRegStr HKCU "${UNKEY}" "DisplayIcon" "$INSTDIR\AniChapters.exe"
WriteRegStr HKCU "${UNKEY}" "InstallLocation" "$INSTDIR"
WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
WriteRegDWORD HKCU "${UNKEY}" "NoModify" 1
WriteRegDWORD HKCU "${UNKEY}" "NoRepair" 1
SectionEnd
Section "Start menu shortcut" SECSTART
CreateShortcut "$SMPROGRAMS\AniChapters.lnk" "$INSTDIR\AniChapters.exe" "" "$IconFile" 0
SectionEnd
Section "Desktop shortcut" SECDESK
CreateShortcut "$DESKTOP\AniChapters.lnk" "$INSTDIR\AniChapters.exe" "" "$IconFile" 0
SectionEnd
Section -Finish
SectionGetFlags ${SECSTART} $0
IntOp $0 $0 & 1
StrCmp $0 1 +2
Delete "$SMPROGRAMS\AniChapters.lnk"
SectionGetFlags ${SECDESK} $0
IntOp $0 $0 & 1
StrCmp $0 1 +2
Delete "$DESKTOP\AniChapters.lnk"
WriteRegStr HKCU "${UNKEY}" "DisplayIcon" "$IconFile"
System::Call 'shell32::SHChangeNotify(i 0x8000000, i 0, p 0, p 0)'
SectionEnd
!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
!insertmacro MUI_DESCRIPTION_TEXT ${SECMAIN} "Install or update AniChapters for this Windows account."
!insertmacro MUI_DESCRIPTION_TEXT ${SECSTART} "Find AniChapters in the Windows Start menu."
!insertmacro MUI_DESCRIPTION_TEXT ${SECDESK} "Open AniChapters from your desktop."
!insertmacro MUI_FUNCTION_DESCRIPTION_END
Section "Uninstall"
DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "AniChapters"
Delete "$INSTDIR\blue-icon.enabled"
Delete "$INSTDIR\AniChapters-original.ico"
Delete "$INSTDIR\AniChapters-blue.ico"
Delete "$SMPROGRAMS\AniChapters.lnk"
Delete "$DESKTOP\AniChapters.lnk"
Delete "$INSTDIR\AniChapters.exe"
!include "remove_files.nsh"
Delete "$INSTDIR\Uninstall.exe"
RMDir "$INSTDIR"
DeleteRegKey HKCU "${UNKEY}"
SectionEnd
