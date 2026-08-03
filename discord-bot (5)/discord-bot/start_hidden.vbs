' ============================================================
'  START THE BOT WITH NO CONSOLE WINDOW  (Windows)
'  Double-click this file. Nothing appears - that is correct.
'  The bot runs in the background; output goes to logs\bot.log
'  Stop it with stop.bat
' ============================================================

Option Explicit

Dim shell, fso, here, pyw, cmd, envFile
Set shell = CreateObject("WScript.Shell")
Set fso   = CreateObject("Scripting.FileSystemObject")

' Always work from this script's own folder
here = fso.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = here

' --- make sure .env exists ---
envFile = fso.BuildPath(here, ".env")
If Not fso.FileExists(envFile) Then
    If fso.FileExists(fso.BuildPath(here, ".env.example")) Then
        fso.CopyFile fso.BuildPath(here, ".env.example"), envFile
        MsgBox "A .env file was just created." & vbCrLf & vbCrLf & _
               "Open it in Notepad, paste your DISCORD_TOKEN and OWNER_ID, " & _
               "save it, then double-click start_hidden.vbs again.", _
               vbExclamation, "Setup needed"
        shell.Run "notepad.exe """ & envFile & """", 1, False
    Else
        MsgBox "Missing .env.example - is the folder complete?", vbCritical, "Error"
    End If
    WScript.Quit
End If

' --- already running? ---
If IsRunning() Then
    If MsgBox("The bot appears to be running already." & vbCrLf & vbCrLf & _
              "Start another copy anyway?", vbYesNo + vbQuestion, _
              "Already running") = vbNo Then WScript.Quit
End If

' --- pick pythonw.exe (the windowless python) ---
pyw = FindPythonW()
If pyw = "" Then
    MsgBox "Could not find pythonw.exe." & vbCrLf & vbCrLf & _
           "Install Python from python.org and tick " & _
           """Add Python to PATH"" during setup.", vbCritical, "Python not found"
    WScript.Quit
End If

' --- launch completely hidden: 0 = no window, False = don't wait ---
cmd = """" & pyw & """ """ & fso.BuildPath(here, "bot.py") & """"
shell.Run cmd, 0, False

MsgBox "Bot started in the background." & vbCrLf & vbCrLf & _
       "No window will appear - that's normal." & vbCrLf & _
       "Watch logs\bot.log to see what it's doing." & vbCrLf & _
       "Run stop.bat to shut it down.", vbInformation, "Bot running"


' ---------- helpers ----------

Function FindPythonW()
    Dim candidates, c, out, exec
    FindPythonW = ""

    ' 1. pythonw on PATH
    On Error Resume Next
    Set exec = shell.Exec("cmd /c where pythonw.exe")
    If Err.Number = 0 Then
        out = exec.StdOut.ReadAll
        If InStr(out, ":\") > 0 Then
            FindPythonW = Trim(Split(out, vbCrLf)(0))
            Exit Function
        End If
    End If
    Err.Clear
    On Error GoTo 0

    ' 2. common install locations
    candidates = Array( _
        shell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Python313\pythonw.exe"), _
        shell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"), _
        shell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe"), _
        shell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Python310\pythonw.exe"), _
        "C:\Python313\pythonw.exe", "C:\Python312\pythonw.exe", "C:\Python311\pythonw.exe")

    For Each c In candidates
        If fso.FileExists(c) Then
            FindPythonW = c
            Exit Function
        End If
    Next
End Function

Function IsRunning()
    Dim wmi, procs, p
    IsRunning = False
    On Error Resume Next
    Set wmi = GetObject("winmgmts:\\.\root\cimv2")
    Set procs = wmi.ExecQuery( _
        "SELECT CommandLine FROM Win32_Process WHERE Name='pythonw.exe' OR Name='python.exe'")
    For Each p In procs
        If InStr(LCase(p.CommandLine & ""), "bot.py") > 0 Then IsRunning = True
    Next
    On Error GoTo 0
End Function
