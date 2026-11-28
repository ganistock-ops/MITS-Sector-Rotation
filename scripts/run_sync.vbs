Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\ganis\Desktop\MITS-Sector Rotation"
WshShell.Run """C:\Users\ganis\AppData\Local\Programs\Python\Python311\pythonw.exe"" ""C:\Users\ganis\Desktop\MITS-Sector Rotation\scripts\sync_eod_data.py""", 0, False
