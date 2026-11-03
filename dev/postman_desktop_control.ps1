param(
    [ValidateSet('Capture','ImportShortcut','Click','PastePrivateEnvironmentPath')]
    [string]$Action = 'Capture',
    [int]$X = 0,
    [int]$Y = 0,
    [string]$CaptureName = 'postman_environment.local.png'
)
# Explicit operator-requested Postman configuration only. Never types secrets,
# clicks Send/Run/Share, or changes a database. Captures stay in ignored dev/logs.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName Microsoft.VisualBasic
Add-Type @'
using System;
using System.Runtime.InteropServices;
public class PostmanDesktop {
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left,Top,Right,Bottom; }
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h,out RECT r);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h,int cmd);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr h,System.Text.StringBuilder s,int count);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h,out uint p);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern void mouse_event(uint f,uint x,uint y,uint d,UIntPtr extra);
}
'@
[PostmanDesktop]::SetProcessDPIAware() | Out-Null
$process = Get-Process -Name Postman | Where-Object {$_.MainWindowHandle -ne 0} | Select-Object -First 1
if (!$process) { throw 'Postman visible window is unavailable' }
if ([PostmanDesktop]::IsIconic($process.MainWindowHandle)) { [PostmanDesktop]::ShowWindow($process.MainWindowHandle,9) | Out-Null }
[Microsoft.VisualBasic.Interaction]::AppActivate($process.Id)
[PostmanDesktop]::SetForegroundWindow($process.MainWindowHandle) | Out-Null
Start-Sleep -Milliseconds 400
$rect = New-Object PostmanDesktop+RECT
[PostmanDesktop]::GetWindowRect($process.MainWindowHandle,[ref]$rect) | Out-Null
[uint32]$foregroundPid = 0
[PostmanDesktop]::GetWindowThreadProcessId([PostmanDesktop]::GetForegroundWindow(), [ref]$foregroundPid) | Out-Null
if ($Action -ne 'Capture' -and $foregroundPid -ne $process.Id) {
    throw 'Postman/its dialog is not foreground; refusing UI input'
}
switch ($Action) {
    'ImportShortcut' { [System.Windows.Forms.SendKeys]::SendWait('^o') }
    'Click' {
        if ($X -lt 0 -or $Y -lt 0 -or $X -ge ($rect.Right-$rect.Left) -or $Y -ge ($rect.Bottom-$rect.Top)) { throw 'Click outside Postman window' }
        [System.Windows.Forms.Cursor]::Position = New-Object System.Drawing.Point(($rect.Left+$X),($rect.Top+$Y))
        [PostmanDesktop]::mouse_event(2,0,0,0,[UIntPtr]::Zero)
        [PostmanDesktop]::mouse_event(4,0,0,0,[UIntPtr]::Zero)
    }
    'PastePrivateEnvironmentPath' {
        $project = Split-Path $PSScriptRoot -Parent
        $path = Join-Path $project '.secrets\postman\cw1_vinyl.private.postman_environment.json'
        if (!(Test-Path -LiteralPath $path)) { throw 'Private environment file missing' }
        $class = New-Object System.Text.StringBuilder 256
        [PostmanDesktop]::GetClassName([PostmanDesktop]::GetForegroundWindow(),$class,256) | Out-Null
        if ($class.ToString() -ne '#32770') { throw 'Native file dialog is not active; refusing file-path paste' }
        # Clipboard holds only a file path, never a password/token.
        [System.Windows.Forms.Clipboard]::SetText($path)
        [System.Windows.Forms.SendKeys]::SendWait('%n')
        [System.Windows.Forms.SendKeys]::SendWait('^a')
        [System.Windows.Forms.SendKeys]::SendWait('^v')
    }
}
Start-Sleep -Milliseconds 900
$directory = Join-Path $PSScriptRoot 'logs'
New-Item -ItemType Directory -Path $directory -Force | Out-Null
if ([System.IO.Path]::GetFileName($CaptureName) -ne $CaptureName) { throw 'Capture filename must not contain directories' }
$bitmap = New-Object System.Drawing.Bitmap(($rect.Right-$rect.Left),($rect.Bottom-$rect.Top))
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
try {
    $graphics.CopyFromScreen($rect.Left,$rect.Top,0,0,$bitmap.Size)
    $bitmap.Save((Join-Path $directory $CaptureName),[System.Drawing.Imaging.ImageFormat]::Png)
    Write-Output ('Postman capture: dev/logs/' + $CaptureName)
} finally { $graphics.Dispose(); $bitmap.Dispose() }
