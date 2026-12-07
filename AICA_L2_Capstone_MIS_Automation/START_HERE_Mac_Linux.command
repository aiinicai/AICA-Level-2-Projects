#!/usr/bin/env bash
cd "$(dirname "$0")/4_Executable_Files" || exit 1
exec bash ./START_DASHBOARD_Mac_Linux.command "$@"
