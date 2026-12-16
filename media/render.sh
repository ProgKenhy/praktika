#!/bin/bash
set -eu
mkdir -p "$PWD/profile"
for sheet in sheet*.html; do
  firefox -no-remote -profile "$PWD/profile" --headless --window-size 1920,10240 --screenshot "$PWD/${sheet%.html}.png" "file://$PWD/$sheet"
done
i=0
while read -r name; do
  magick "sheet$((i/4)).png" -crop "1920x2560+0+$((i%4*2560))" +repage "$name.png"
  i=$((i+1))
done < frames.txt
rsvg-convert -w 1800 hill.svg > hill.png
magick hill.png -gravity center -crop 1310x1260+0+0 +repage cover.png
