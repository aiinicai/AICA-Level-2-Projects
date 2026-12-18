' Starts Fixed Asset Register with no command window
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
py = base & "\.venv\Scripts\pythonw.exe"
If Not fso.FileExists(py) Then
  MsgBox "Please run INSTALL.bat first.", 48, "Fixed Asset Register"
  WScript.Quit
End If
extra = ""
If WScript.Arguments.Count > 0 Then extra = " " & WScript.Arguments(0)
sh.CurrentDirectory = base
sh.Run """" & py & """ """ & base & "\run.py""" & extra, 0, False
