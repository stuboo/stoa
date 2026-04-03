#!/bin/bash
# wiki-lint.sh — Daily wiki health check via /lint skill.
# Scheduled by com.urogyn.wiki-lint.plist to run at 3:00 AM Chicago time.

set -euo pipefail

BASEDIR="/Users/jrs/OBSIDIAN/basb/BASB/brainstorm/urogyn"
LOCKFILE="$BASEDIR/scripts/.wiki-lint.lock"
LOGFILE="$BASEDIR/outputs/lint.log"
CLAUDE="/usr/local/bin/claude"

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" >> "$LOGFILE"
}

# Prevent overlapping runs
exec 9>"$LOCKFILE"
if ! flock -n 9; then
    log "Another lint instance is already running. Skipping."
    exit 0
fi

log "Daily lint started"
cd "$BASEDIR"
if $CLAUDE -p "Run /lint on the wiki." --allowedTools "Read,Write,Edit,Bash,Glob,Grep" >> "$LOGFILE" 2>&1; then
    log "Daily lint finished"
else
    log "Daily lint failed (exit code $?)"
fi

flock -u 9
