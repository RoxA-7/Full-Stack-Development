# Reuse the installed MongoDB. Never delete data, reset a database, or start a second instance.
$ErrorActionPreference = 'Stop'
$exe = 'D:\Desktop\我的文件\课程资料\全栈开发\.dev\mongodb-win32-x86_64-windows-8.0.32\bin\mongod.exe'
$dbpath = 'D:\Desktop\我的文件\课程资料\全栈开发\.dev\mongodata'
$logpath = 'D:\Desktop\我的文件\课程资料\全栈开发\.dev\mongolog\mongod.log'
$project = Split-Path $PSScriptRoot -Parent
$listener = Get-NetTCPConnection -LocalPort 27017 -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    Write-Output 'Port 27017 already has a listener; no process was started.'
    return
}
if (Get-Process -Name mongod -ErrorAction SilentlyContinue) {
    throw 'mongod exists but is not listening. Refusing to launch a second instance.'
}
if (-not (Test-Path -LiteralPath $exe) -or -not (Test-Path -LiteralPath $dbpath)) {
    throw 'Existing executable or data directory not found. No reinstall or new data directory attempted.'
}
$logs = Join-Path $project 'dev\logs'
New-Item -ItemType Directory -Path $logs -Force | Out-Null
$arguments = @('--dbpath', ('"' + $dbpath + '"'), '--logpath', ('"' + $logpath + '"'), '--logappend', '--bind_ip', '127.0.0.1', '--port', '27017')
# Redirect both streams so the tool does not wait on the long-lived server's handles.
$proc = Start-Process -FilePath $exe -ArgumentList $arguments -NoNewWindow -PassThru `
    -RedirectStandardOutput (Join-Path $logs 'mongod-launch.stdout.log') `
    -RedirectStandardError (Join-Path $logs 'mongod-launch.stderr.log')
Write-Output ('Launched existing mongod binary, PID ' + $proc.Id)
for ($attempt = 0; $attempt -lt 30; $attempt++) {
    Start-Sleep -Milliseconds 500
    $proc.Refresh()
    if ($proc.HasExited) {
        throw ('mongod exited with code ' + $proc.ExitCode + '. Inspect dev\logs and the existing mongod.log; no files were deleted.')
    }
    if (Get-NetTCPConnection -LocalPort 27017 -State Listen -ErrorAction SilentlyContinue) {
        Write-Output 'MongoDB is listening on 127.0.0.1:27017.'
        return
    }
}
throw 'Startup was requested but port 27017 did not become ready. No process was killed or restarted automatically.'
