param([string]$TokenFile = "$PSScriptRoot\local\static-runner.token")
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$token=(Get-Content -LiteralPath $TokenFile -Raw).Trim()
if($token -notmatch '^glrt-'){throw 'Expected project runner authentication token'}
docker compose --profile runners up -d static-runner
if($LASTEXITCODE -ne 0){throw 'Runner container startup failed'}
docker compose --profile runners exec -T static-runner gitlab-runner register --non-interactive --url https://gitlab.lab.test --token $token --tls-ca-file /etc/gitlab-runner/certs/gitlab.lab.test.crt --executor docker --docker-image python:3.12-alpine --docker-network-mode ict-lab5-platform --docker-privileged --docker-volumes /cache --docker-volumes "ict-lab5-runner-certs:/etc/gitlab-runner/certs:ro" --docker-volumes "ict-lab5-runner-certs:/etc/docker/certs.d:ro"
if($LASTEXITCODE -ne 0){throw 'Registration failed'}
Remove-Variable token
docker compose --profile runners restart static-runner
docker compose --profile runners exec -T static-runner gitlab-runner verify
