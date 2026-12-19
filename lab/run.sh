set -x
sw_vers; uname -m
defaults write com.apple.symbolichotkeys AppleSymbolicHotKeys -dict-add 52 '<dict><key>enabled</key><true/><key>value</key><dict><key>type</key><string>standard</string><key>parameters</key><array><integer>65535</integer><integer>107</integer><integer>8388608</integer></array></dict></dict>'
/System/Library/PrivateFrameworks/SystemAdministration.framework/Resources/activateSettings -u; sleep 2
defaults read com.apple.symbolichotkeys | head -60
export PYTHONPATH=.
P="uv run --no-sync python"
$P lab/keys.py
brew install --cask blackhole-2ch 2>&1 | tail -3; sudo killall coreaudiod; sleep 3
$P lab/audio.py
say -o speech.wav --file-format=WAVE --data-format=LEI16@16000 'The quick brown fox jumps over the lazy dog, and then it runs all the way home again.'
$P lab/bench.py speech.wav
true
