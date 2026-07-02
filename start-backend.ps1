# Code Knowledge Fabric Engine — Backend Start Script

Write-Host "Starting Code Knowledge Fabric Engine Backend..." -ForegroundColor Cyan
Write-Host ""

if (-not $env:OPENAI_API_KEY) {
    Write-Host "Warning: OPENAI_API_KEY not set. Configure it in backend/.env" -ForegroundColor Yellow
    Write-Host ""
}

Set-Location backend
pip install -r requirements.txt --quiet
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1
