$ErrorActionPreference = 'Stop'
python "$PSScriptRoot/package.py" @args
exit $LASTEXITCODE
