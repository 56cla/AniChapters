param([string]$PresenceFile)
$ErrorActionPreference="Stop"
Set-Location (Resolve-Path "$PSScriptRoot/../..")
if($PresenceFile){$env:ANICHAPTERS_PRESENCE_FILE=(Resolve-Path -LiteralPath $PresenceFile).Path}
else{Remove-Item Env:ANICHAPTERS_PRESENCE_FILE -ErrorAction SilentlyContinue}
python -m PyInstaller --noconfirm packaging/windows/windows.spec
if($LASTEXITCODE){throw "Desktop build failed"}
$exe=(Resolve-Path dist/AniChapters/AniChapters.exe).Path
$test=Start-Process -FilePath $exe -ArgumentList '--self-test' -WindowStyle Hidden -Wait -PassThru
if($test.ExitCode){throw "Desktop check failed"}
python packaging/windows/package_setup.py
if($LASTEXITCODE){throw "Setup build failed"}
