' Start the panel with pythonw.exe (no console window) and no blocking pause.
'
' Why not wb-ui.cmd: that script ends with "pause" for interactive use. Started
' hidden it would leave an invisible cmd.exe waiting for a keypress forever.
' Here we ask wb-python.ps1 for the windowed interpreter (-Windowed) and run
' wb-ui.py directly, so nothing is left behind when the panel exits.
Option Explicit
Dim fso, shell, scriptDir, runtimeScript, exe, py, app

Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
runtimeScript = scriptDir & "\wb-python.ps1"
app = scriptDir & "\wb-ui.py"

If Not fso.FileExists(runtimeScript) Then WScript.Quit 1
If Not fso.FileExists(app) Then WScript.Quit 1

' Exec keeps the PowerShell window hidden; it exits as soon as it printed a path.
Set exe = shell.Exec("powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File """ & runtimeScript & """ -Windowed")
Do While exe.Status = 0
  WScript.Sleep 100
Loop

py = Trim(exe.StdOut.ReadAll())
If py = "" Then WScript.Quit 1
If Not fso.FileExists(py) Then WScript.Quit 1

shell.CurrentDirectory = scriptDir
' 0 = hidden window, False = do not wait for the panel to finish.
shell.Run """" & py & """ """ & app & """", 0, False
