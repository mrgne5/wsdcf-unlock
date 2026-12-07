# build.ps1 —— 打包成单文件 exe
# 用法: powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

python -m pip install --upgrade cryptography pyinstaller | Out-Null

python -m PyInstaller --onefile --console --name wsdcf_unlock `
    --hidden-import=_cffi_backend --collect-all=cffi --collect-all=cryptography `
    --noconfirm wsdcf_unlock.py

Write-Host ""
Write-Host "built: $PSScriptRoot\dist\wsdcf_unlock.exe" -ForegroundColor Green
Get-ChildItem dist\wsdcf_unlock.exe | Select-Object Name, @{n='MB';e={[math]::Round($_.Length/1MB,1)}}
