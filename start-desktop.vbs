' Hidden desktop launcher for ACS. No console flash.
Option Explicit
Dim sh, fso, root, cmd
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
root = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = root
cmd = "cmd.exe /c """ & root & "\start-desktop.cmd"""
' 0 = hidden window, False = do not wait (launcher waits for HTTP itself)
sh.Run cmd, 0, False
