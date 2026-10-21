#!/bin/sh
# Downloads the router tools into scratch/tools if missing. Nothing is installed system-wide.
set -e
cd "$(dirname "$0")/../../scratch"
mkdir -p tools
cd tools
JAR=freerouting-2.5.0.jar
JAR_SHA=f6f51bb02245e8e717f9359bd260cc9c5c0b1bc0acc8b7cb2cd5b8ffeb5de3c7
if [ ! -f "$JAR" ]; then
  echo "downloading $JAR"
  curl -fL -o "$JAR" "https://github.com/freerouting/freerouting/releases/download/v2.5.0/$JAR"
fi
echo "$JAR_SHA  $JAR" | shasum -a 256 -c -
if [ ! -x jdk25/Contents/Home/bin/java ]; then
  [ "$(uname -m)" = "arm64" ] || { echo "setup_tools.sh fetches the macOS arm64 JDK; install a JDK 25 into scratch/tools/jdk25 by hand"; exit 1; }
  echo "downloading Temurin JDK 25 (macOS arm64)"
  curl -fL -o jdk25.tar.gz "https://api.adoptium.net/v3/binary/latest/25/ga/mac/aarch64/jdk/hotspot/normal/eclipse"
  mkdir -p jdk25
  tar -xzf jdk25.tar.gz -C jdk25 --strip-components=1
  rm jdk25.tar.gz
fi
jdk25/Contents/Home/bin/java -version 2>&1 | head -1
mkdir -p fr25data
