param(
    [Parameter(Mandatory=$true)][string]$Path,
    [ValidateSet('Open','Save')][string]$Mode = 'Open'
)
# Never uses clipboard, global keyboard input or another application's dialog.
$ErrorActionPreference='Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type @'
using System;using System.Text;using System.Collections.Generic;using System.Runtime.InteropServices;
public class ScopedPostmanDialog {
 public delegate bool EnumProc(IntPtr h,IntPtr p);
 [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc callback,IntPtr extra);
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr h,StringBuilder b,int n);
 public static List<IntPtr> ForProcesses(uint[] pids) {
  var found=new List<IntPtr>();var allowed=new HashSet<uint>(pids);
  EnumWindows((h,p)=>{uint pid;GetWindowThreadProcessId(h,out pid);var b=new StringBuilder(128);GetClassName(h,b,128);if(allowed.Contains(pid)&&b.ToString()=="#32770")found.Add(h);return true;},IntPtr.Zero);
  return found;
 }
}
'@
$project=Split-Path $PSScriptRoot -Parent
$full=[System.IO.Path]::GetFullPath($Path)
if(-not $full.StartsWith($project+[System.IO.Path]::DirectorySeparatorChar,[System.StringComparison]::OrdinalIgnoreCase)){throw 'Dialog file must be inside this project'}
if($Mode -eq 'Open' -and -not(Test-Path -LiteralPath $full -PathType Leaf)){throw 'Import file is missing'}
$ids=[uint32[]]@(Get-Process Postman -ErrorAction Stop | ForEach-Object {$_.Id})
$dialogs=@([ScopedPostmanDialog]::ForProcesses($ids))
if($dialogs.Count -ne 1){throw "Expected exactly one Postman-owned native file dialog; found $($dialogs.Count). No input sent."}
$root=[System.Windows.Automation.AutomationElement]::FromHandle($dialogs[0])
$condition=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Edit)
$field=$null
for($attempt=0;$attempt -lt 15 -and -not $field;$attempt++){
    $edits=$root.FindAll([System.Windows.Automation.TreeScope]::Descendants,$condition)
    foreach($edit in $edits){if($edit.Current.AutomationId -eq '1148' -or $edit.Current.Name -match '^File name|^\u6587\u4ef6\u540d'){$field=$edit;break}}
    if(-not $field){Start-Sleep -Milliseconds 300}
}
if(-not $field){throw 'File-name edit control not identified; no keyboard fallback permitted'}
$pattern=$field.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
$pattern.SetValue($full)
$buttons=$root.FindAll([System.Windows.Automation.TreeScope]::Descendants,(New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Button)))
$button=$null
foreach($b in $buttons){if($b.Current.AutomationId -eq '1'){$button=$b;break}}
if(-not $button){throw 'Scoped Open/Save button not identified; path set only in Postman dialog'}
$button.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
Write-Output "Postman-owned $Mode dialog completed with a project file path; no global paste used."
