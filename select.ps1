Add-Type -AssemblyName System.Windows.Forms
$picker = New-Object System.Windows.Forms.OpenFileDialog
$picker.Title = 'Choose a recording to transcribe'
$picker.Filter = 'Audio and video|*.m4a;*.mp3;*.wav;*.aac;*.flac;*.ogg;*.mp4;*.wma;*.webm;*.mov;*.mkv|All files|*.*'
if ($picker.ShowDialog() -ne 'OK') { exit }
& python.exe (Join-Path $PSScriptRoot 'repair.py') $picker.FileName --open
if ($LASTEXITCODE -ne 0) { Read-Host 'Processing stopped. Press Enter to close' }

