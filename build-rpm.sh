#!/bin/sh
# Build dist/app-hub-<version>-1.noarch.rpm (needs rpmbuild: dnf install rpm-build / apt install rpm).
set -eu
cd "$(dirname "$0")"
. ./stage-files.sh
VERSION=$(app_hub_version)
BUILD=$(mktemp -d)
trap 'rm -rf "$BUILD"' EXIT
stage_files "$BUILD/stage"
chmod -R u+rwX,go+rX,go-w "$BUILD/stage"
mkdir -p dist
rpmbuild -bb rpm/app-hub.spec \
    --define "_topdir $BUILD/rpmbuild" --define "stage $BUILD/stage" \
    --define "app_version $VERSION" --define "_rpmdir $BUILD/out"
find "$BUILD/out" -name '*.rpm' -exec cp {} dist/ \;
ls dist/*.rpm
