$ErrorActionPreference = 'Stop'
$classes = Join-Path $PSScriptRoot '.build'
New-Item -ItemType Directory -Force -Path $classes | Out-Null
& javac -encoding UTF-8 -d $classes (Join-Path $PSScriptRoot 'demo/TimerState.java') (Join-Path $PSScriptRoot 'demo/PresenceDtos.java') (Join-Path $PSScriptRoot 'demo/PresencePolicyCheck.java')
if ($LASTEXITCODE -ne 0) { throw 'Compilation failed' }
& java -cp $classes PresencePolicyCheck
if ($LASTEXITCODE -ne 0) { throw 'Checks failed' }
