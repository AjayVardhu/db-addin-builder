@echo off
rem Installs this add-in for the current Windows user. No admin rights needed. Close Revit first.
rem It copies the add-in folder to %AppData%\Autodesk\Revit\Addins\<year>\ and writes the manifest
rem (.addin) there with the full path of the DLL. To remove the add-in, delete that folder and that file.
rem Exit code 0 means installed; 1 means not installed, with the reason printed.
setlocal DisableDelayedExpansion
set "NAME=DbStarter"
set "HERE=%~dp0"
set "YEAR="
if exist "%HERE%revit-year.txt" set /p YEAR=<"%HERE%revit-year.txt"
set "RESULT=1"

if not defined YEAR goto :noyear
if not exist "%HERE%%NAME%\%NAME%.dll" goto :nodll
if not defined AppData goto :noappdata

set "DEST=%AppData%\Autodesk\Revit\Addins\%YEAR%"
set "DB_TARGET=%DEST%\%NAME%"
set "DB_DLL=%DEST%\%NAME%\%NAME%.dll"
set "DB_MANIFEST_IN=%HERE%%NAME%.addin"
set "DB_MANIFEST_OUT=%DEST%\%NAME%.addin"

if not exist "%DEST%" mkdir "%DEST%"
if exist "%DB_MANIFEST_OUT%" del "%DB_MANIFEST_OUT%"
xcopy /E /I /Y /Q "%HERE%%NAME%" "%DB_TARGET%" >nul
if errorlevel 1 goto :nocopy

rem Files from a downloaded zip are marked "from the internet" and Revit may refuse to load them.
rem The paths are handed to PowerShell as variables, so any character in a user name is safe.
powershell -NoProfile -Command "Get-ChildItem -LiteralPath $env:DB_TARGET -Recurse | Unblock-File"
powershell -NoProfile -Command "$t = [IO.File]::ReadAllText($env:DB_MANIFEST_IN); $p = [Security.SecurityElement]::Escape($env:DB_DLL); [IO.File]::WriteAllText($env:DB_MANIFEST_OUT, $t.Replace('ASSEMBLY_PATH', $p), (New-Object Text.UTF8Encoding $false))"
if not exist "%DB_MANIFEST_OUT%" goto :nomanifest

echo Installed %NAME% for Revit %YEAR%.
echo Start Revit %YEAR%. Choose "Always Load" when Revit asks about the unsigned add-in.
set "RESULT=0"
goto :end

:noyear
echo The file revit-year.txt is missing or empty. Unzip the whole folder and run this again.
goto :end
:nodll
echo Cannot find %NAME%\%NAME%.dll next to this file. Unzip the whole folder first, then run this again.
goto :end
:noappdata
echo Windows did not give a user folder (AppData). Nothing was installed.
goto :end
:nocopy
echo Could not copy the files. If Revit %YEAR% is open, close it and run this again.
goto :end
:nomanifest
echo The files were copied but the manifest could not be written. Nothing will load in Revit.
echo Your computer may restrict PowerShell. Ask IT, or write the .addin file by hand: see debugging.md.
goto :end

:end
if /i not "%~1"=="/quiet" pause
endlocal & exit /b %RESULT%
