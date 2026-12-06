# Envia as chaves preenchidas no ficheiro .env para os "secrets" do GitHub Actions.
# As chaves nunca são mostradas no ecrã nem guardadas no repositório.
# Uso (PowerShell):  powershell -ExecutionPolicy Bypass -File .\definir-segredos.ps1
$ErrorActionPreference = "Stop"
$env:GH_CONFIG_DIR = "$env:USERPROFILE\.config\gh"
$gh = "$env:USERPROFILE\.local\gh\bin\gh.exe"
$repo = "DecoDemolidor/previsoes-futebol"
$envFile = Join-Path $PSScriptRoot ".env"
$n = 0
foreach ($linha in Get-Content $envFile) {
    if ($linha -match '^\s*([A-Z_]+)\s*=\s*(.+?)\s*$') {
        $nome = $Matches[1]
        $valor = $Matches[2].Trim('"').Trim("'")
        if ($valor) {
            $valor | & $gh secret set $nome -R $repo
            Write-Host "Secret $nome definido no GitHub."
            $n++
        }
    }
}
if ($n -eq 0) { Write-Host "Nenhuma chave preenchida no .env." }
