@echo off
rem Installs this add-in for the current Windows user. No admin rights needed. Close Revit first.
rem It copies the add-in folder to %AppData%\Autodesk\Revit\Addins\<year>\ and writes the manifest
rem (.addin) there with the full path of the DLL. To remove the add-in, delete that folder and that file.
setlocal
set /p YEAR=<"%~dp0revit-year.txt"
set "NAME=DbStarter"
set "DEST=%AppData%\Autodesk\Revit\Addins\%YEAR%"

if not exist "%~dp0%NAME%\%NAME%.dll" (
  echo Cannot find %NAME%\%NAME%.dll next to this file. Unzip the whole folder first.
  goto :end
)
if not exist "%DEST%" mkdir "%DEST%"
xcopy /E /I /Y /Q "%~dp0%NAME%" "%DEST%\%NAME%" >nul
if errorlevel 1 (
  echo Could not copy the files. If Revit %YEAR% is open, close it and run this again.
  goto :end
)
rem Files from a downloaded zip are marked as "from the internet" and Revit may refuse to load them.
powershell -NoProfile -Command "Get-ChildItem -LiteralPath '%DEST%\%NAME%' -Recurse | Unblock-File"
powershell -NoProfile -Command "$t = [IO.File]::ReadAllText('%~dp0%NAME%.addin'); [IO.File]::WriteAllText('%DEST%\%NAME%.addin', $t.Replace('ASSEMBLY_PATH', '%DEST%\%NAME%\%NAME%.dll'), (New-Object Text.UTF8Encoding $false))"
if not exist "%DEST%\%NAME%.addin" (
  echo The manifest could not be written to %DEST%.
  goto :end
)
echo Installed %NAME% for Revit %YEAR%:
echo   %DEST%\%NAME%.addin
echo Start Revit %YEAR%. Choose "Always Load" when Revit asks about the unsigned add-in.

:end
if /i not "%~1"=="/quiet" pause
endlocal
