Write-Host "Starting Backend..." -ForegroundColor Green
$backendCmd = "Set-Location 'D:\Software\CKFI\backend'; pip install -r requirements.txt --quiet; python -m uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1"
Start-Process powershell -ArgumentList @("-NoExit", "-Command", $backendCmd)
Start-Sleep -Seconds 3
Write-Host "Starting Frontend..." -ForegroundColor Green
$frontendCmd = "Set-Location 'D:\Software\CKFI\frontend'; npm install --silent; npm run dev"
Start-Process powershell -ArgumentList @("-NoExit", "-Command", $frontendCmd)
Write-Host "Backend:  http://localhost:8000"
Write-Host "Frontend: http://localhost:8080"
