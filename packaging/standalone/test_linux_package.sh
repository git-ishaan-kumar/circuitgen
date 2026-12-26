#!/bin/sh
# Run inside a disposable test container as root.
set -eu

format=$1
artifact=$2
version=$3
export CIRCUITGEN_CONFIG_DIR=/tmp/circuitgen-config
export DEBIAN_FRONTEND=noninteractive
mkdir -p "$CIRCUITGEN_CONFIG_DIR"
printf '%s\n' preserve-me > "$CIRCUITGEN_CONFIG_DIR/sentinel"

case "$format" in
    deb)
        apt-get update
        apt-get install -y "$artifact"
        ;;
    rpm)
        dnf install -y "$artifact"
        ;;
    *) exit 2 ;;
esac

check_installation() {
    resolved=$(command -v circuit || true)
    if [ -z "$resolved" ]; then
        echo "The circuit command is not on PATH." >&2
        exit 1
    fi
    case "$format" in
        deb) owner=$(dpkg-query -S "$resolved" | cut -d: -f1) ;;
        rpm) owner=$(rpm -qf --qf '%{NAME}' "$resolved") ;;
    esac
    if [ "$owner" != circuitgen ]; then
        echo "Expected the circuit command to belong to circuitgen, found: $resolved ($owner)" >&2
        exit 1
    fi
    if ! reported_version=$(circuit --version); then
        echo "The installed circuit command failed to report its version." >&2
        exit 1
    fi
    if [ "$reported_version" != "CircuitGen $version" ]; then
        echo "Expected CircuitGen $version, got: $reported_version" >&2
        exit 1
    fi
    circuit validate /examples/led.json
    rm -f /tmp/led.png
    circuit render /examples/led.json -o /tmp/led.png
    test -s /tmp/led.png
}

check_installation
case "$format" in
    deb)
        apt-get install -y --reinstall "$artifact"
        ;;
    rpm)
        dnf reinstall -y "$artifact"
        ;;
esac

check_installation
case "$format" in
    deb) apt-get remove -y circuitgen ;;
    rpm) dnf remove -y circuitgen ;;
esac

test ! -e /usr/bin/circuit
test ! -L /usr/bin/circuit
test ! -e /usr/sbin/circuit
test ! -L /usr/sbin/circuit
test "$(cat "$CIRCUITGEN_CONFIG_DIR/sentinel")" = preserve-me
