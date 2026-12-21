#!/bin/sh
set -eu
cd "$(dirname "$0")"
swiftc vision.swift -o vision
