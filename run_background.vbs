Set shell = CreateObject("WScript.Shell")
projectFolder = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
pythonExe = shell.ExpandEnvironmentStrings("%LOCALAPPDATA%") & "\Programs\Python\Python312\pythonw.exe"

If Not CreateObject("Scripting.FileSystemObject").FileExists(pythonExe) Then
    pythonExe = "pythonw.exe"
End If

Set processes = GetObject("winmgmts:\\.\root\cimv2").ExecQuery("SELECT * FROM Win32_Process WHERE Name = 'pythonw.exe' OR Name = 'python.exe'")
For Each process In processes
    If InStr(1, process.CommandLine, "app.py", vbTextCompare) > 0 Then
        WScript.Quit
    End If
Next

shell.CurrentDirectory = projectFolder
shell.Run Chr(34) & pythonExe & Chr(34) & " app.py", 0, False
