@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
if not exist "%CSC%" (
  echo Microsoft .NET Framework C# compiler missing.
  popd
  exit /b 1
)
set "REFS=/r:System.dll /r:System.Core.dll /r:System.Xml.dll /r:System.Runtime.Serialization.dll"
"%CSC%" /nologo /codepage:65001 /platform:anycpu /target:winexe /optimize+ /win32icon:Bitcoin2.ico /resource:Bitcoin2.ico,Bitcoin2.ico %REFS% /r:System.Drawing.dll /r:System.Windows.Forms.dll /out:Bitcoin2.exe Devnet.cs Desktop.cs
if errorlevel 1 goto fail
"%CSC%" /nologo /codepage:65001 /platform:anycpu /target:exe %REFS% /out:Bitcoin2.Tests.exe Devnet.cs Tests.cs
if errorlevel 1 goto fail
Bitcoin2.Tests.exe
if errorlevel 1 goto fail
echo Built Bitcoin2.exe and passed offline checks.
popd
exit /b 0
:fail
popd
exit /b 1
