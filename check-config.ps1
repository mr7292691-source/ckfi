# Code Knowledge Fabric Engine Configuration Checker

Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  Code Knowledge Fabric Engine Configuration Checker" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

$allGood = $true

# Check backend directory
Write-Host "[1/5] Checking backend directory..." -ForegroundColor Yellow
if (Test-Path "backend") {
    Write-Host "  OK - Backend directory found" -ForegroundColor Green
} else {
    Write-Host "  ERROR - Backend directory not found" -ForegroundColor Red
    $allGood = $false
}

# Check .env file
Write-Host "[2/5] Checking .env file..." -ForegroundColor Yellow
if (Test-Path "backend\.env") {
    Write-Host "  OK - .env file found" -ForegroundColor Green
    
    $envContent = Get-Content "backend\.env" -Raw
    
    # Check Azure OpenAI
    Write-Host "[3/5] Checking Azure OpenAI..." -ForegroundColor Yellow
    if ($envContent -match "AZURE_OPENAI_ENDPOINT=(.+)") {
        $endpoint = $matches[1].Trim()
        if ($endpoint) {
            Write-Host "  OK - Endpoint: $endpoint" -ForegroundColor Green
        }
    } else {
        Write-Host "  WARNING - No Azure endpoint found" -ForegroundColor Yellow
    }
    
    if ($envContent -match "AZURE_OPENAI_API_KEY=(.+)") {
        $key = $matches[1].Trim()
        if ($key) {
            $masked = $key.Substring(0, 10) + "..."
            Write-Host "  OK - API Key: $masked" -ForegroundColor Green
        }
    } else {
        Write-Host "  WARNING - No Azure API key found" -ForegroundColor Yellow
    }
    
} else {
    Write-Host "  ERROR - .env file not found" -ForegroundColor Red
    $allGood = $false
}

# Check Python
Write-Host "[4/5] Checking Python..." -ForegroundColor Yellow
try {
    $pyVer = python --version 2>&1
    Write-Host "  OK - $pyVer" -ForegroundColor Green
} catch {
    Write-Host "  ERROR - Python not found" -ForegroundColor Red
    $allGood = $false
}

# Check Node.js
Write-Host "[5/5] Checking Node.js..." -ForegroundColor Yellow
try {
    $nodeVer = node --version 2>&1
    Write-Host "  OK - Node.js $nodeVer" -ForegroundColor Green
} catch {
    Write-Host "  ERROR - Node.js not found" -ForegroundColor Red
    $allGood = $false
}

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan

if ($allGood) {
    Write-Host "  ALL CHECKS PASSED!" -ForegroundColor Green
    Write-Host ""
    Write-Host "Ready to start! Run:" -ForegroundColor White
    Write-Host "  .\start.ps1" -ForegroundColor Cyan
} else {
    Write-Host "  Some checks failed" -ForegroundColor Red
    Write-Host "  Please fix the issues above" -ForegroundColor Yellow
}

Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""
