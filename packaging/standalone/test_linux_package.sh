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
    test "$(command -v circuit)" = /usr/bin/circuit
    test "$(circuit --version)" = "CircuitGen $version"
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
test "$(cat "$CIRCUITGEN_CONFIG_DIR/sentinel")" = preserve-me
