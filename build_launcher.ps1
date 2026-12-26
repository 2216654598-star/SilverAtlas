$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /codepage:65001 /target:winexe /platform:x64 /optimize+ /win32icon:assets/app.ico /out:白银图鉴.exe Launcher.cs
if ($LASTEXITCODE -ne 0) { throw '启动器编译失败' }
