$ErrorActionPreference = 'Stop'
$appRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$version = (Get-Content -LiteralPath (Join-Path $appRoot 'videoplayer\__init__.py') |
    Select-String '^__version__ = "(.+)"$').Matches.Groups[1].Value
if (-not $version) { throw 'Version not found' }
$staging = Join-Path $appRoot 'build\release'
$dist = Join-Path $appRoot 'dist'
$archive = Join-Path $dist "NASVideoPlayer-$version.zip"
$resolvedRoot = [IO.Path]::GetFullPath($appRoot)
$resolvedStaging = [IO.Path]::GetFullPath($staging)
if (-not $resolvedStaging.StartsWith($resolvedRoot + [IO.Path]::DirectorySeparatorChar,
    [StringComparison]::OrdinalIgnoreCase)) { throw 'Staging path escaped Application' }
if (Test-Path -LiteralPath $staging) { Remove-Item -LiteralPath $staging -Recurse -Force }
New-Item -ItemType Directory -Path $staging -Force | Out-Null
New-Item -ItemType Directory -Path $dist -Force | Out-Null
foreach ($name in @('main.py','requirements.txt','README.md','CHANGELOG.md','run.ps1')) {
    Copy-Item -LiteralPath (Join-Path $appRoot $name) -Destination $staging
}
New-Item -ItemType Directory -Path (Join-Path $staging 'videoplayer') | Out-Null
Get-ChildItem -LiteralPath (Join-Path $appRoot 'videoplayer') -File -Filter '*.py' |
    ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $staging 'videoplayer') }
New-Item -ItemType Directory -Path (Join-Path $staging 'docs') | Out-Null
foreach ($name in @('TEST_CONTROL_API.md','ENGINE_EVALUATION.md','RELEASE.md',
    'SYSTEM_TEST_DELIVERY.md')) {
    Copy-Item -LiteralPath (Join-Path $appRoot "docs\$name") -Destination (Join-Path $staging 'docs')
}
[IO.File]::WriteAllText((Join-Path $staging 'VERSION'), "$version`n",
    [Text.UTF8Encoding]::new($false))
$commitId = git -C $appRoot rev-parse HEAD 2>$null
if ($LASTEXITCODE -ne 0) { $commitId = $null }
$dirty = [bool](git -C $appRoot status --porcelain)
$buildInfo = [ordered]@{
    application_version = $version
    git_commit_id = $commitId
    working_tree_dirty = $dirty
}
[IO.File]::WriteAllText((Join-Path $staging 'BUILD_INFO.json'),
    ($buildInfo | ConvertTo-Json -Compress) + "`n", [Text.UTF8Encoding]::new($false))
$displayCommit = if ($commitId) { $commitId } else { 'N/A (no commit)' }
$deliveryBuild = [string]::Join("`n", @(
    '', '## 11. 本次 Release 建置識別', '',
    "- Application Git Commit ID: $displayCommit",
    "- 工作樹含未提交修改：$($dirty.ToString().ToLowerInvariant())", ''
))
[IO.File]::AppendAllText((Join-Path $staging 'docs\SYSTEM_TEST_DELIVERY.md'),
    $deliveryBuild + "`n", [Text.UTF8Encoding]::new($false))
if (Test-Path -LiteralPath $archive) { Remove-Item -LiteralPath $archive -Force }
Compress-Archive -Path (Join-Path $staging '*') -DestinationPath $archive
$hash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
[IO.File]::WriteAllText("$archive.sha256", "$hash  $(Split-Path -Leaf $archive)`n",
    [Text.UTF8Encoding]::new($false))
Write-Output $archive
Write-Output "SHA256: $hash"
