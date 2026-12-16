' CRK Wraith silent launcher — double-click: no console window, no popups.
' Uses the venv's pythonw when the venv exists; otherwise runs start.ps1 in a hidden
' PowerShell window once so the venv and dependencies are created headless.
Option Explicit
Dim shell, fso, root, venvPythonw, args, i, cmd
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
root = fso.GetParentFolderName(WScript.ScriptFullName)
venvPythonw = fso.BuildPath(root, ".venv\Scripts\pythonw.exe")
args = ""
For i = 0 To WScript.Arguments.Count - 1
    args = args & " """ & WScript.Arguments(i) & """"
Next
shell.CurrentDirectory = root
If fso.FileExists(venvPythonw) Then
    cmd = """" & venvPythonw & """ -m crkwraith" & args
Else
    cmd = "powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ _
        & fso.BuildPath(root, "start.ps1") & """" & args
End If
shell.Run cmd, 0, False
