#!/usr/bin/env bash
# `make dev`: the backend and the Vite dev server together; Ctrl-C stops both.
#
# Arguments are passed to `diction-diary serve` (e.g. --dev-fakes --config PATH).
#
# Why this is not just `server & vite & wait`: a non-interactive shell starts
# background jobs with SIGINT ignored, and Robyn stops only on SIGINT (it
# ignores SIGTERM). So each child is started with job control on (`set -m`),
# which leaves SIGINT at its default and puts the child in its own process
# group, and the trap below forwards SIGINT to both groups explicitly. stdin is
# /dev/null because a background process group must not read the terminal.
#
# The port: `serve` has no --port flag, so the backend listens on the `port`
# from its config file. Vite's /api proxy (web/vite.config.ts) must point at the
# same port, so this reads the `port = N` line of the --config file in the
# arguments, or of ./config.toml when there is no --config, and exports it as
# DD_PORT. Without such a line DD_PORT stays unset and both sides use 8765.
set -u
cd "$(dirname "$0")/.."

config=config.toml
prev=
for arg in "$@"; do
	case "$arg" in
	--config=*) config=${arg#--config=} ;;
	*) [ "$prev" = --config ] && config=$arg ;;
	esac
	prev=$arg
done
port=$(sed -nE 's/^[[:space:]]*port[[:space:]]*=[[:space:]]*([0-9]+).*/\1/p' "$config" 2>/dev/null | head -n 1)
if [ -n "$port" ]; then
	export DD_PORT=$port
else
	unset DD_PORT
fi

GRACE_TICKS=20 # x 0.25 s: how long to wait for a clean stop before SIGKILL

set -m
uv run diction-diary serve "$@" </dev/null &
server=$!
pnpm --dir web dev </dev/null &
vite=$!
set +m

alive() { kill -0 -- "-$1" 2>/dev/null; }

stop() {
	trap '' INT TERM
	for pgid in "$server" "$vite"; do
		kill -INT -- "-$pgid" 2>/dev/null
	done
	for _ in $(seq "$GRACE_TICKS"); do
		alive "$server" || alive "$vite" || return 0
		sleep 0.25
	done
	for pgid in "$server" "$vite"; do
		if alive "$pgid"; then
			echo "dev: process group $pgid did not stop on SIGINT; killing it" >&2
			kill -KILL -- "-$pgid" 2>/dev/null
		fi
	done
}

trap 'stop; exit 130' INT TERM

# Run until Ctrl-C, or until either process exits on its own (then stop the other).
while alive "$server" && alive "$vite"; do
	sleep 1
done
echo "dev: a process exited; stopping the other" >&2
stop
exit 1
