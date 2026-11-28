param([ValidateRange(1024,65535)][int]$Porta = 8000)
$ErrorActionPreference = 'Stop'
$raizDoProjeto = Split-Path $PSScriptRoot -Parent
$arquivoConfigDocker = Join-Path $raizDoProjeto '.env.docker'

if (Test-Path -LiteralPath $arquivoConfigDocker) {
    Write-Output '.env.docker ja existe; os valores foram preservados.'
    exit 0
}

# Valores conhecidos para facilitar a demonstracao local.
$senhaPostgresRaizes = 'raizes123'
$segredoAcessoRaizes = 'raizes-nordeste-chave-demonstracao-123'
$senhaClientesDemo = 'Raizes1234'
$configuracaoDocker = "POSTGRES_PASSWORD=$senhaPostgresRaizes`nJWT_SECRET=$segredoAcessoRaizes`nDEMO_PASSWORD=$senhaClientesDemo`nAPI_PORT=$Porta`nAPI_WORKERS=4`nBACKUP_INTERVAL_SECONDS=86400`nBACKUP_KEEP=7`n"
[IO.File]::WriteAllText($arquivoConfigDocker, $configuracaoDocker, (New-Object Text.UTF8Encoding($false)))
Write-Output '.env.docker criado. As configuracoes locais anteriores foram preservadas.'
Write-Output "Senha dos usuarios de demonstracao: $senhaClientesDemo"
Write-Output "Swagger: http://127.0.0.1:$Porta/docs"
