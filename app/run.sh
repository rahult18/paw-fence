#!/bin/sh
cd "$(dirname "$0")" && swiftc -O Corgi.swift -o corgi && exec ./corgi
