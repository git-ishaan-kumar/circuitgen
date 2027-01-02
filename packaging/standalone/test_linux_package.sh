#!/bin/sh
# Run inside a disposable test container as root.
set -eu

format=$1
artifact=$2
version=$3
desktop=${4:-0}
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

if [ "$desktop" = 1 ]; then
    case "$format" in
        deb) apt-get install -y xvfb xauth ;;
        rpm) dnf install -y xorg-x11-server-Xvfb xorg-x11-xauth ;;
    esac
fi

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
    if [ "$desktop" = 1 ]; then
        # Fedora can find the same launcher through /usr/sbin before /usr/bin.
        desktop_launcher=$(command -v circuitgen-desktop || true)
        if [ ! "$desktop_launcher" -ef /usr/bin/circuitgen-desktop ]; then
            echo "Expected PATH to resolve the installed desktop launcher, found: ${desktop_launcher:-missing}" >&2
            exit 1
        fi
        echo "Desktop launcher on PATH: $desktop_launcher"
        grep -Fx 'Exec=/usr/bin/circuitgen-desktop' /usr/share/applications/circuitgen-gui.desktop
        grep -Fx 'Terminal=false' /usr/share/applications/circuitgen-gui.desktop
        rm -f /tmp/desktop-smoke.json
        QT_QPA_PLATFORM=xcb timeout 60 xvfb-run -a circuitgen-desktop --bundle-smoke \
            /tmp/desktop-smoke.json /examples/led.json
        test -s /tmp/desktop-smoke.json
    fi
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
test ! -L /usr/bin/circuitgen-desktop
test ! -e /usr/share/applications/circuitgen-gui.desktop
test "$(cat "$CIRCUITGEN_CONFIG_DIR/sentinel")" = preserve-me
