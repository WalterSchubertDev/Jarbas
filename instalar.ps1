$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (!(Test-Path .venv/Scripts/python.exe)) {
    python -m venv .venv
    if ($LASTEXITCODE) { throw "Não foi possível criar o ambiente Python." }
}
$python = ".venv/Scripts/python.exe"
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE) { throw "Erro ao instalar bibliotecas." }
if (!(Test-Path models)) { New-Item -ItemType Directory models }
$vad = 'models/silero_vad.onnx'
$vadHash = '1A153A22F4509E292A94E67D6F9B85E8DEB25B4988682B7E174C65279D8788E3'
if (!(Test-Path $vad) -or (Get-FileHash $vad).Hash -ne $vadHash) {
    Invoke-WebRequest -Uri 'https://raw.githubusercontent.com/snakers4/silero-vad/v6.2/src/silero_vad/data/silero_vad.onnx' -OutFile $vad
    if ((Get-FileHash $vad).Hash -ne $vadHash) {
        throw "Confira o download do detector de fala Silero."
    }
}
if (!(Test-Path models/pt_BR-faber-medium.onnx) -or !(Test-Path models/pt_BR-faber-medium.onnx.json)) {
    & $python -m piper_tts.download_voices --download-dir models pt_BR-faber-medium
    if ($LASTEXITCODE) { throw "Erro ao baixar a voz." }
}
if (!(Test-Path models/vosk-model-small-pt-0.3)) {
    Invoke-WebRequest https://alphacephei.com/vosk/models/vosk-model-small-pt-0.3.zip -OutFile models/pt.zip
    if ((Get-FileHash models/pt.zip).Hash -ne '6E1CE909032E1AFA7A88E68A3D628ECAFFF302BDF195BEFAB308826C395E93B7') {
        throw "Confira o download do modelo Vosk."
    }
    Expand-Archive models/pt.zip models
    Remove-Item -LiteralPath models/pt.zip
}
if (!(Test-Path .env)) { Copy-Item .env.example .env }
