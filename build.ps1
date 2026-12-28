# Source candidate, intended for an audited Windows x64 build host.
param([Parameter(Mandatory=$true)][string]$Python,
      [Parameter(Mandatory=$true)][string]$MakeNsis)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
if (!(Test-Path requirements-win64.lock)) { throw 'Verified Windows dependency lock is required.' }
if ((& $Python -c 'import sys,struct; print(".".join(map(str,sys.version_info[:3]))+","+str(struct.calcsize("P")*8))') -ne '3.12.10,64') { throw 'Require CPython 3.12.10 x64' }
if ($LASTEXITCODE -ne 0) { throw 'Python verification failed' }
$NsisVersion = & $MakeNsis /VERSION
if ($LASTEXITCODE -ne 0 -or "$NsisVersion".Trim() -ne 'v3.10') { throw 'Require official NSIS 3.10 (verified build environment)' }
Get-FileHash -Algorithm SHA256 -LiteralPath $Python,$MakeNsis
if (!(Test-Path build-requirements-win64.lock)) { throw 'Verified build dependency lock is required.' }
if (Test-Path wheelhouse) { throw 'Remove the old wheelhouse or use a fresh source checkout.' }
New-Item -ItemType Directory -Force wheelhouse,dist | Out-Null
& $Python -m venv .build-runtime
if ($LASTEXITCODE -ne 0) { throw 'Build venv failed' }
$Builder=Join-Path $PSScriptRoot '.build-runtime\Scripts\python.exe'
& $Builder -m pip --isolated download --index-url https://pypi.org/simple --require-hashes --only-binary=:all: --dest wheelhouse -r build-requirements-win64.lock
if ($LASTEXITCODE -ne 0) { throw 'Build dependencies failed' }
& $Builder -m pip install --no-index --find-links wheelhouse --require-hashes -r build-requirements-win64.lock
if ($LASTEXITCODE -ne 0) { throw 'Cannot install build dependencies' }
& $Builder -m pip --isolated download --index-url https://pypi.org/simple --require-hashes --no-build-isolation --only-binary=:all: --no-binary=proxy-tools,srt --dest wheelhouse -r requirements-win64.lock
if ($LASTEXITCODE -ne 0) { throw 'Dependency verification failed' }
& $MakeNsis /V3 installer.nsi
if ($LASTEXITCODE -ne 0) { throw 'NSIS failed' }
Get-FileHash -Algorithm SHA256 'dist/Freddy AI Source Candidate.exe'
