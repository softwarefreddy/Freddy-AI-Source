Unicode true
Name "Freddy AI Source Candidate"
OutFile "dist\Freddy AI Source Candidate.exe"
InstallDir "$LOCALAPPDATA\Programs\Freddy AI Source Candidate"
RequestExecutionLevel user
Page directory
Page instfiles
UninstPage uninstConfirm
UninstPage instfiles
Section "Install"
  IfFileExists "$INSTDIR\*.*" 0 clean
  IfFileExists "$INSTDIR\freddy-source-candidate.marker" clean 0
  MessageBox MB_OK|MB_ICONSTOP "Select an empty folder. Existing unrelated installations will not be overwritten."
  Abort
  clean:
  SetOutPath "$INSTDIR"
  FileOpen $0 "$INSTDIR\freddy-source-candidate.marker" w
  FileWrite $0 "Freddy AI Source Candidate"
  FileClose $0
  File "setup_runtime.py"
  File "requirements-win64.lock"
  File "build-requirements-win64.lock"
  SetOutPath "$INSTDIR\app"
  File /r "app\*"
  SetOutPath "$INSTDIR\wheelhouse"
  File /r "wheelhouse\*"
  SetOutPath "$INSTDIR"
  ExecWait 'py.exe -3.12 "$INSTDIR\setup_runtime.py"' $0
  StrCmp $0 0 installed
  MessageBox MB_OK|MB_ICONSTOP "Runtime setup failed. Install official Python 3.12 x64 with the Python Launcher, then rerun this setup. No legacy installer or driver has run."
  Abort
  installed:
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateDirectory "$SMPROGRAMS\Freddy AI Source Candidate"
  CreateShortCut "$SMPROGRAMS\Freddy AI Source Candidate\Freddy AI.lnk" "$INSTDIR\runtime\Scripts\pythonw.exe" '"$INSTDIR\app\local_desktop.py"' "$INSTDIR\app\Freddy.ico"
  CreateShortCut "$SMPROGRAMS\Freddy AI Source Candidate\Uninstall.lnk" "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\FreddyAISourceCandidate" "DisplayName" "Freddy AI Source Candidate"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\FreddyAISourceCandidate" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd
Section "Uninstall"
  IfFileExists "$INSTDIR\freddy-source-candidate.marker" 0 finish
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\wheelhouse"
  Delete "$INSTDIR\setup_runtime.py"
  Delete "$INSTDIR\requirements-win64.lock"
  Delete "$INSTDIR\build-requirements-win64.lock"
  Delete "$INSTDIR\ollama-path.txt"
  Delete "$INSTDIR\freddy-source-candidate.marker"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir /r "$SMPROGRAMS\Freddy AI Source Candidate"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\FreddyAISourceCandidate"
  RMDir "$INSTDIR"
  finish:
SectionEnd
