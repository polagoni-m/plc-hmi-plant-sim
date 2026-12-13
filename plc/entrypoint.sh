#!/bin/bash
# Start the OpenPLC runtime core headless (no web UI):
#   1. write mbconfig.cfg so the runtime polls the plant as a remote I/O node
#   2. start the runtime; the PLC program starts scanning immediately
#   3. tell the runtime (interactive socket, port 43628) to start its
#      Modbus TCP slave for the HMI - the same command the web UI sends
set -euo pipefail

PLANT_HOST="${PLANT_HOST:-plant}"
PLANT_PORT="${PLANT_PORT:-502}"
IO_POLL_MS="${IO_POLL_MS:-10}"
IO_TIMEOUT_MS="${IO_TIMEOUT_MS:-200}"
MODBUS_PORT="${MODBUS_PORT:-502}"

cd /opt/openplc

# libmodbus' modbus_new_tcp() wants a dotted IPv4 address, not a host name
PLANT_IP=""
for _ in $(seq 1 100); do
    PLANT_IP="$(getent ahostsv4 "${PLANT_HOST}" | awk 'NR==1 {print $1}')" || true
    [ -n "${PLANT_IP}" ] && break
    sleep 0.2
done
if [ -z "${PLANT_IP}" ]; then
    echo "entrypoint: cannot resolve plant host '${PLANT_HOST}'" >&2
    exit 1
fi

sed -e "s/@PLANT_IP@/${PLANT_IP}/" \
    -e "s/@PLANT_PORT@/${PLANT_PORT}/" \
    -e "s/@POLL_MS@/${IO_POLL_MS}/" \
    -e "s/@TIMEOUT_MS@/${IO_TIMEOUT_MS}/" \
    mbconfig.cfg.in > mbconfig.cfg
echo "entrypoint: remote I/O ${PLANT_HOST} (${PLANT_IP}:${PLANT_PORT}), poll ${IO_POLL_MS} ms"

./openplc &
PLC_PID=$!
trap 'kill -TERM ${PLC_PID} 2>/dev/null; wait ${PLC_PID}' TERM INT

started=0
for _ in $(seq 1 100); do
    if exec 3<>/dev/tcp/127.0.0.1/43628 2>/dev/null; then
        printf 'start_modbus(%s)\n' "${MODBUS_PORT}" >&3
        read -r -t 2 reply <&3 || reply="(no reply)"
        exec 3>&-
        echo "entrypoint: start_modbus(${MODBUS_PORT}) -> ${reply}"
        started=1
        break
    fi
    sleep 0.1
done
if [ "${started}" -ne 1 ]; then
    echo "entrypoint: runtime interactive socket did not come up" >&2
    kill -TERM "${PLC_PID}" || true
    exit 1
fi

wait "${PLC_PID}"
