#!/bin/sh
# ROBOT PLAYBACK: writes only /tmp/codex_audio; starts/stops its own ogg123.
# Original mediad remains unchanged and can interrupt our ogg123 for alerts.
set -u
ROOT=/tmp/codex_audio
ACTION=${1:-}
ID=${2:-}
case "$ID" in ''|*[!a-f0-9]*) exit 64;; esac
[ "${#ID}" = 32 ] || exit 64
[ -d "$ROOT" ] && [ ! -L "$ROOT" ] || exit 65
FILE="$ROOT/$ID.ogg"
PIDFILE="$ROOT/$ID.pid"
CANCEL="$ROOT/$ID.cancel"
LEASE="$ROOT/$ID.lease"
lease_ok() {
    [ -f "$LEASE" ] || return 1
    read -r stamp < "$LEASE"
    case "$stamp" in ''|*[!0-9]*) return 1;; esac
    now=$(cut -d . -f 1 /proc/uptime)
    age=$((now - stamp))
    [ "$age" -ge 0 ] && [ "$age" -le 12 ]
}
owned_stop() {
    [ -f "$PIDFILE" ] || return 0
    read -r pid born < "$PIDFILE"
    case "$pid:$born" in *[!0-9:]*|:*) return 1;; esac
    [ -r "/proc/$pid/stat" ] || return 0
    now=$(awk '{print $22}' "/proc/$pid/stat")
    [ "$now" = "$born" ] || return 0
    [ "$(readlink "/proc/$pid/exe")" = /usr/bin/ogg123 ] || return 0
    tr '\000' '\n' < "/proc/$pid/cmdline" | grep -Fxq "$FILE" || return 0
    kill -TERM "$pid" 2>/dev/null || true
}
case "$ACTION" in
lease)
    cut -d . -f 1 /proc/uptime > "$LEASE.new"
    mv "$LEASE.new" "$LEASE"
    exit 0
    ;;
stop)
    : > "$CANCEL"
    owned_stop
    exit 0
    ;;
run)
    exec 9>"$ROOT/play.lock"
    flock -n 9 || { echo BUSY; exit 75; }
    [ -f "$FILE" ] && [ ! -L "$FILE" ] || exit 66
    child=''
    cleanup() {
        owned_stop
        [ -z "$child" ] || wait "$child" 2>/dev/null || true
        rm -f "$PIDFILE" "$FILE" "$CANCEL" "$LEASE" "$LEASE.new"
    }
    trap 'exit 143' HUP INT TERM PIPE
    trap cleanup EXIT
    echo WAITING
    # Two quiet observations; do not interrupt a vendor announcement already running.
    quiet=0
    count=0
    while [ "$quiet" -lt 2 ]; do
        [ ! -f "$CANCEL" ] || { echo STOPPED; exit 0; }
        lease_ok || { echo CONNECTION_LOST; exit 0; }
        count=$((count + 1))
        [ "$count" -le 60 ] || { echo BUSY; exit 75; }
        if pidof ogg123 >/dev/null 2>&1 || pidof mediad_script.sh >/dev/null 2>&1; then
            quiet=0
        else
            quiet=$((quiet + 1))
        fi
        sleep 1
    done
    [ ! -f "$CANCEL" ] || { echo STOPPED; exit 0; }
    ogg123 -q "$FILE" 9>&- >/dev/null 2>&1 &
    child=$!
    born=$(awk '{print $22}' "/proc/$child/stat" 2>/dev/null || true)
    [ -n "$born" ] && printf '%s %s\n' "$child" "$born" > "$PIDFILE"
    echo PLAYING
    interrupted=0
    expired=0
    tick=0
    while kill -0 "$child" 2>/dev/null; do
        if pidof mediad_script.sh >/dev/null 2>&1; then
            interrupted=1
            owned_stop
            break
        fi
        tick=$((tick + 1))
        if [ "$tick" -ge 10 ]; then
            tick=0
            if ! lease_ok; then expired=1; owned_stop; break; fi
        fi
        sleep 0.1
    done
    wait "$child"
    result=$?
    if [ -f "$CANCEL" ]; then echo STOPPED
    elif [ "$expired" -eq 1 ]; then echo CONNECTION_LOST
    elif [ "$result" -eq 0 ]; then echo FINISHED
    elif [ "$result" -eq 137 ] || [ "$interrupted" -eq 1 ]; then echo INTERRUPTED
    else echo FAILED
    fi
    exit 0
    ;;
*) exit 64;;
esac
