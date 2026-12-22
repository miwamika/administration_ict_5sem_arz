param([string]$TokenFile = "$PSScriptRoot\local\dynamic-runner.token")
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$kind=Join-Path $PSScriptRoot 'local\tools\kind.exe'
$helm=Join-Path $PSScriptRoot 'local\tools\windows-amd64\helm.exe'
$env:KUBECONFIG=Join-Path $PSScriptRoot 'local\kind-kubeconfig.yaml'
$node='kindest/node:v1.36.1@sha256:3489c7674813ba5d8b1a9977baea8a6e553784dab7b84759d1014dbd78f7ebd5'
if(-not ((& $kind get clusters) -contains 'ict-lab5')){
    & $kind create cluster --name ict-lab5 --image $node --kubeconfig $env:KUBECONFIG --wait 300s
    if($LASTEXITCODE -ne 0){throw 'kind startup failed'}
}
$ctx='kind-ict-lab5'
$edge=(docker compose ps -q edge).Trim()
if(-not $edge){throw 'Start nginx edge first'}
$info=(docker inspect $edge | ConvertFrom-Json)[0]
if(-not $info.NetworkSettings.Networks.kind){
    docker network connect kind $edge
    if($LASTEXITCODE -ne 0){throw 'Cannot connect edge to kind network'}
    $info=(docker inspect $edge | ConvertFrom-Json)[0]
}
$ip=$info.NetworkSettings.Networks.kind.IPAddress
if(-not $ip){throw 'Missing edge IP'}
kubectl --context $ctx create namespace runners --dry-run=client -o yaml | kubectl --context $ctx apply -f -
kubectl --context $ctx -n runners create secret generic gitlab-cert --from-file="gitlab.lab.test.crt=$PSScriptRoot\local\certs\lab.crt" --dry-run=client -o yaml | kubectl --context $ctx apply -f -
kubectl --context $ctx -n runners create secret generic runner-token --from-file="runner-token=$TokenFile" --from-literal=runner-registration-token= --dry-run=client -o yaml | kubectl --context $ctx apply -f -
$values=@"
gitlabUrl: https://gitlab.lab.test
certsSecretName: gitlab-cert
concurrent: 2
rbac:
  create: true
runners:
  secret: runner-token
  config: |
    [[runners]]
      [runners.kubernetes]
        namespace = "runners"
        image = "python:3.12-alpine"
        [[runners.kubernetes.host_aliases]]
          ip = "$ip"
          hostnames = ["gitlab.lab.test"]
hostAliases:
  - ip: "$ip"
    hostnames:
      - gitlab.lab.test
"@
$path=Join-Path $PSScriptRoot 'local\dynamic-values.yml'
[IO.File]::WriteAllText($path,$values,[Text.UTF8Encoding]::new($false))
& $helm repo add gitlab https://charts.gitlab.io/ --force-update
& $helm upgrade --install ict-runner gitlab/gitlab-runner --kube-context $ctx --namespace runners --values $path --version 0.82.0
if($LASTEXITCODE -ne 0){throw 'Runner helm installation failed'}
kubectl --context $ctx -n runners get pods
