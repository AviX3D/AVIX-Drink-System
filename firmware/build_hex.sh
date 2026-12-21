#!/usr/bin/env bash
# Compile AVIX_Drink_V2.ino pour la Nano (ATmega328P, 16 MHz) et écrit firmware/AVIX_Drink.hex,
# le fichier embarqué dans l'appli Windows et dans le plugin SimHub AviX.
# À relancer après toute modification du .ino (et changer le numéro de version dans la bannière).
#
#   Linux / WSL : sudo apt install gcc-avr avr-libc arduino-core-avr
#   NEOPIXEL=/chemin/Adafruit_NeoPixel ./build_hex.sh
#   (alternative : Arduino IDE > Croquis > Exporter les binaires compilés, puis renommer le .hex SANS bootloader)
set -euo pipefail
cd "$(dirname "$0")"
CORE=${ARDUINO_AVR:-/usr/share/arduino/hardware/arduino/avr}
NP=${NEOPIXEL:?indiquer NEOPIXEL=chemin/Adafruit_NeoPixel}
OUT=$(mktemp -d)
F="-mmcu=atmega328p -DF_CPU=16000000L -DARDUINO=10819 -DARDUINO_ARCH_AVR -DARDUINO_AVR_NANO -Os -flto -ffunction-sections -fdata-sections -I$CORE/cores/arduino -I$CORE/variants/eightanaloginputs -I$CORE/variants/standard -I$CORE/libraries/EEPROM/src -I$NP"
CXX="-std=gnu++11 -fpermissive -fno-exceptions -fno-threadsafe-statics"
{ echo '#include <Arduino.h>'; cat AVIX_Drink_V2/AVIX_Drink_V2.ino; } > "$OUT/sketch.cpp"
avr-g++ $F $CXX -Wall -Wextra -Wno-unused-parameter -c "$OUT/sketch.cpp" -o "$OUT/sketch.o"
avr-g++ $F $CXX -w -c "$NP/Adafruit_NeoPixel.cpp" -o "$OUT/np.o"
for f in "$CORE"/cores/arduino/*.c; do avr-gcc $F -std=gnu11 -w -c "$f" -o "$OUT/$(basename "$f").o"; done
for f in "$CORE"/cores/arduino/*.cpp; do avr-g++ $F $CXX -w -c "$f" -o "$OUT/$(basename "$f").o"; done
for f in "$CORE"/cores/arduino/*.S; do avr-gcc $F -x assembler-with-cpp -w -c "$f" -o "$OUT/$(basename "$f").o"; done
avr-gcc -mmcu=atmega328p -Os -flto -fuse-linker-plugin -Wl,--gc-sections "$OUT"/*.o -o "$OUT/fw.elf" -lm
avr-objcopy -O ihex -R .eeprom "$OUT/fw.elf" AVIX_Drink.hex
avr-size "$OUT/fw.elf" | tail -1
grep -o 'AVIX DRINK SYSTEM V[0-9.]*' AVIX_Drink_V2/AVIX_Drink_V2.ino | head -1
rm -rf "$OUT"
echo "Écrit : firmware/AVIX_Drink.hex"
