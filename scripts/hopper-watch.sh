#!/bin/bash
# hopper-watch.sh — Watches hopper/ for new PDFs and processes them one at a time.
# Each PDF gets its own claude session. Serialized: file 2 waits for file 1 to finish.
# Handles rate limits by backing off, and moves truly stuck files to manual-review/.

set -euo pipefail

# launchd has a minimal PATH — bring in homebrew, node, etc.
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

BASEDIR="/Users/jrs/OBSIDIAN/basb/BASB/brainstorm/urogyn"
HOPPER="$BASEDIR/hopper"
MANUAL_REVIEW="$BASEDIR/manual-review"
LOCKDIR="$BASEDIR/scripts/.hopper-watch.lock"
LOGFILE="$BASEDIR/outputs/ingest.log"
CLAUDE="/usr/local/bin/claude"
FSWATCH="/opt/homebrew/bin/fswatch"
MARKITDOWN="$BASEDIR/venv/bin/markitdown"

# Rate limit backoff: start at 10 min, max 2 hours
BACKOFF_FILE="$BASEDIR/scripts/.backoff_seconds"
BACKOFF_MIN=600
BACKOFF_MAX=7200

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" >> "$LOGFILE"
}

get_backoff() {
    if [ -f "$BACKOFF_FILE" ]; then
        cat "$BACKOFF_FILE"
    else
        echo "$BACKOFF_MIN"
    fi
}

set_backoff() {
    echo "$1" > "$BACKOFF_FILE"
}

reset_backoff() {
    rm -f "$BACKOFF_FILE"
}

# PID file inside lock dir lets us detect stale locks
acquire_lock() {
    if mkdir "$LOCKDIR" 2>/dev/null; then
        echo $$ > "$LOCKDIR/pid"
        return 0
    fi
    if [ -f "$LOCKDIR/pid" ]; then
        OLD_PID=$(cat "$LOCKDIR/pid" 2>/dev/null)
        if [ -n "$OLD_PID" ] && ! kill -0 "$OLD_PID" 2>/dev/null; then
            log "Clearing stale lock from PID $OLD_PID"
            rm -rf "$LOCKDIR"
            mkdir "$LOCKDIR" 2>/dev/null && echo $$ > "$LOCKDIR/pid" && return 0
        fi
    fi
    return 1
}

release_lock() {
    rm -rf "$LOCKDIR" 2>/dev/null
}

cleanup() {
    release_lock
    log "hopper-watch stopped."
}
trap cleanup EXIT INT TERM

# Recovery: find sources ingested but never compiled (e.g., session died mid-ingest)
recover_uncompiled() {
    local wiki_index="$BASEDIR/wiki/INDEX.md"
    local sources_dir="$BASEDIR/sources"

    [ -f "$wiki_index" ] || return 0
    [ -f "$sources_dir/INDEX.md" ] || return 0

    # Extract compiled slugs from wiki/INDEX.md comment
    local compiled
    compiled=$(sed -n 's/.*sources_compiled: //p' "$wiki_index" | tr ',' '\n' | sed 's/ //g;s/ *-->//' | grep -v '^$' | sort)

    # Extract all source slugs from source files (not INDEX)
    local all_sources
    all_sources=$(ls "$sources_dir"/*.md 2>/dev/null | xargs -I{} basename {} .md | grep -v INDEX | sort)

    # Find uncompiled sources
    local uncompiled
    uncompiled=$(comm -23 <(echo "$all_sources") <(echo "$compiled"))

    if [ -n "$uncompiled" ]; then
        local count
        count=$(echo "$uncompiled" | wc -l | tr -d ' ')
        log "RECOVERY: Found $count source(s) ingested but never compiled: $(echo $uncompiled | tr '\n' ' ')"

        PROMPT="Run /compile to incrementally update the wiki. There are uncompiled sources that need processing. Follow the compile skill workflow."
        cd "$BASEDIR"
        CLAUDE_OUTPUT=$($CLAUDE -p "$PROMPT" --allowedTools "Read,Write,Edit,Bash,Glob,Grep" 2>&1) || true
        echo "$CLAUDE_OUTPUT" >> "$LOGFILE"

        if echo "$CLAUDE_OUTPUT" | grep -qi "rate.limit\|too many requests\|usage limit\|token limit\|try again later\|capacity\|overloaded"; then
            log "RECOVERY: Rate limited during compile. Will retry next drain cycle."
            return 1
        fi

        log "RECOVERY: Compile session completed."
    fi
    return 0
}

# Drain the hopper: process all PDFs one at a time, one session per file
drain_hopper() {
    if ! acquire_lock; then
        log "Another drain is already running. Skipping."
        return
    fi

    # Before processing new PDFs, recover any sources that were ingested but never compiled
    recover_uncompiled || {
        log "Recovery failed (rate limit). Backing off."
        release_lock
        local wait
        wait=$(get_backoff)
        set_backoff $((wait * 2 > BACKOFF_MAX ? BACKOFF_MAX : wait * 2))
        sleep "$wait"
        drain_hopper
        return
    }

    local consecutive_failures=0

    while true; do
        # Find the next PDF recursively
        NEXT_PDF=$(find "$HOPPER" -name "*.pdf" -type f 2>/dev/null | sort | head -1)

        if [ -z "$NEXT_PDF" ]; then
            log "Hopper empty. Done."
            reset_backoff
            break
        fi

        # Wait for in-progress downloads (.crdownload = Chrome partial download)
        if [ -f "${NEXT_PDF}.crdownload" ]; then
            log "Download in progress: $(basename "$NEXT_PDF"). Waiting 30s..."
            sleep 30
            # Still downloading? Skip this cycle and re-scan
            if [ -f "${NEXT_PDF}.crdownload" ]; then
                log "Still downloading: $(basename "$NEXT_PDF"). Will retry next cycle."
                continue
            fi
        fi

        FILENAME=$(basename "$NEXT_PDF")
        REL_PATH="${NEXT_PDF#$BASEDIR/}"

        # Pre-convert PDF to markdown for faster LLM processing
        MD_FILE="${NEXT_PDF%.pdf}.md"
        MD_REL_PATH="${MD_FILE#$BASEDIR/}"
        if [ -x "$MARKITDOWN" ]; then
            log "Pre-converting: $FILENAME → markdown"
            if $MARKITDOWN "$NEXT_PDF" -o "$MD_FILE" 2>/dev/null; then
                log "Pre-conversion complete: $MD_REL_PATH"
            else
                log "Pre-conversion failed for $FILENAME, falling back to raw PDF"
                rm -f "$MD_FILE"
            fi
        fi

        log "Processing: $FILENAME ($REL_PATH)"

        if [ -f "$MD_FILE" ]; then
            PROMPT="Run /ingest on this specific PDF: $REL_PATH — Follow the ingest skill workflow. The PDF is at $REL_PATH. A pre-converted markdown version is available at $MD_REL_PATH — use it for text/table extraction (read it instead of the PDF pages), but still read pages 1-3 of the PDF for metadata and to verify table accuracy. After ingest succeeds, run /compile to incrementally update the wiki."
        else
            PROMPT="Run /ingest on this specific PDF: $REL_PATH — Follow the ingest skill workflow. The PDF is at $REL_PATH. After ingest succeeds, run /compile to incrementally update the wiki."
        fi

        # Capture claude output to check for rate limiting
        cd "$BASEDIR"
        CLAUDE_OUTPUT=$($CLAUDE -p "$PROMPT" --allowedTools "Read,Write,Edit,Bash,Glob,Grep" 2>&1) || true
        EXIT_CODE=$?

        # Append output to log
        echo "$CLAUDE_OUTPUT" >> "$LOGFILE"

        # Check for rate limit signals in output or exit code
        if echo "$CLAUDE_OUTPUT" | grep -qi "rate.limit\|too many requests\|usage limit\|token limit\|try again later\|capacity\|overloaded"; then
            WAIT=$(get_backoff)
            WAIT_MIN=$((WAIT / 60))
            log "RATE LIMITED. Backing off for ${WAIT_MIN} minutes."

            # Double the backoff for next time, up to max
            NEXT_BACKOFF=$((WAIT * 2))
            if [ "$NEXT_BACKOFF" -gt "$BACKOFF_MAX" ]; then
                NEXT_BACKOFF=$BACKOFF_MAX
            fi
            set_backoff "$NEXT_BACKOFF"

            # File stays in hopper — will retry after backoff
            release_lock
            sleep "$WAIT"

            # Try again after backoff
            drain_hopper
            return
        fi

        if [ "$EXIT_CODE" -eq 0 ]; then
            log "Completed: $FILENAME"
            consecutive_failures=0
            reset_backoff
        else
            log "ERROR processing: $FILENAME (exit code $EXIT_CODE)"
            consecutive_failures=$((consecutive_failures + 1))

            # 3 consecutive failures might indicate a broader issue (rate limit not caught above)
            if [ "$consecutive_failures" -ge 3 ]; then
                WAIT=$(get_backoff)
                WAIT_MIN=$((WAIT / 60))
                log "3 consecutive failures. Possible rate limit. Backing off for ${WAIT_MIN} minutes."
                set_backoff $((WAIT * 2 > BACKOFF_MAX ? BACKOFF_MAX : WAIT * 2))
                release_lock
                sleep "$WAIT"
                drain_hopper
                return
            fi
        fi

        # Safety: if the file is STILL in hopper after claude exited successfully,
        # move it out to prevent infinite loops
        if [ -f "$NEXT_PDF" ]; then
            mkdir -p "$MANUAL_REVIEW"
            mv "$NEXT_PDF" "$MANUAL_REVIEW/$FILENAME"
            log "STUCK: $FILENAME still in hopper after claude exited. Moved to manual-review/."
        fi

        # Clean up pre-converted markdown and empty subdirectories in hopper
        rm -f "$MD_FILE"
        find "$HOPPER" -mindepth 1 -type d -empty -delete 2>/dev/null

        # Brief pause between sessions
        sleep 5
    done

    release_lock
}

log "hopper-watch started. Monitoring $HOPPER"

# Initial drain on startup (catch anything already in the hopper)
drain_hopper

# Periodic recovery check every hour in background
(
    while true; do
        sleep 3600
        log "Periodic recovery check."
        drain_hopper
    done
) &

# Watch for new files recursively, drain on each event
$FSWATCH -r --event Created --event MovedTo "$HOPPER" | while read -r event; do
    log "Change detected: $event"
    drain_hopper
done
