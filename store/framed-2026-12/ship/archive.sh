#!/bin/zsh
# Archive Lid Up (Release) and upload it to App Store Connect with the team API key
# (no Apple ID in Xcode needed). Builds only through devlock.
#   zsh store/framed-2026-12/ship/archive.sh
set -euo pipefail
cd "${0:A:h}/../../.."
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
KEY_ID=8SH8MT4JYL; ISSUER=911dc1d3-fd9f-459e-8b56-71c2b865f33e; KEY=$HOME/.appstore/AuthKey_$KEY_ID.p8
AUTH=(-allowProvisioningUpdates -authenticationKeyPath "$KEY" -authenticationKeyID $KEY_ID -authenticationKeyIssuerID $ISSUER)
OUT=${LIDUP_BUILD_DIR:-build/ship}; rm -rf "$OUT"; mkdir -p "$OUT"
cat > "$OUT/ExportOptions.plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>method</key><string>app-store-connect</string>
<key>destination</key><string>upload</string>
<key>teamID</key><string>542W8Z2VM3</string>
<key>signingStyle</key><string>automatic</string>
<key>manageAppVersionAndBuildNumber</key><false/>
<key>uploadSymbols</key><true/>
</dict></plist>
PL
~/.claude/bin/devlock run xcodebuild archive -project LidUpAnimation.xcodeproj -scheme LidUpAnimation -configuration Release \
  -destination 'generic/platform=macOS' -archivePath "$OUT/LidUp.xcarchive" "${AUTH[@]}"
~/.claude/bin/devlock run xcodebuild -exportArchive -archivePath "$OUT/LidUp.xcarchive" -exportPath "$OUT/export" \
  -exportOptionsPlist "$OUT/ExportOptions.plist" "${AUTH[@]}"
