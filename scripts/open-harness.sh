#!/bin/sh
set -eu
exec "${PYTHON:-python3}" -m the_harness.control open
