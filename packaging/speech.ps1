# Speaks words into a 16 kHz mono WAV file with the Windows voice, for the self-test.
param([Parameter(Mandatory)] [string] $Path, [Parameter(Mandatory)] [string] $Words)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 'Sixteen', 'Mono')
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voice.SetOutputToWaveFile($Path, $format)
$voice.Speak($Words)
$voice.Dispose()
