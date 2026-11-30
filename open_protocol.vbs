Set shell = CreateObject("WScript.Shell")
projectFolder = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
shell.Run Chr(34) & projectFolder & "\open_student_app.bat" & Chr(34), 0, False
