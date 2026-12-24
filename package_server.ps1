$ErrorActionPreference = 'Stop'
$sourceDir = $PSScriptRoot
$outputPath = Join-Path (Split-Path -Parent $sourceDir) 'RentalDesk-Server-Next-Install.zip'
$items = @(
    'README.md','app.py','requirements.txt','contract_template.md','run_server.py','backup_db.py',
    'restore_db.py','install_server.ps1','restore_backup.ps1','service_manager.ps1','update_server.ps1',
    'server_manager.py','server_admin.py','demo_data.py','RentalDesk-panel.cmd','docs','open_server_manager.ps1','rentaldesk','templates','static'
) | ForEach-Object { Join-Path $sourceDir $_ }
foreach ($item in $items) {
    if (-not (Test-Path -LiteralPath $item)) { throw "Не знайдено файл пакета: $item" }
}
Remove-Item -LiteralPath (Join-Path $sourceDir 'rentaldesk\__pycache__') -Recurse -Force -ErrorAction SilentlyContinue
Compress-Archive -Path $items -DestinationPath $outputPath -Force
Write-Host "Пакет для перенесення на сервер створено: $outputPath" -ForegroundColor Green
