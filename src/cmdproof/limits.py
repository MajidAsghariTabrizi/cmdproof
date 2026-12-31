"""Input size limits shared by every CmdProof surface."""

from __future__ import annotations

MAX_COMMAND_LENGTH = 8192
MAX_ARGV_ITEMS = 256
MAX_ARG_LENGTH = 4096
MAX_SCAN_FILE_BYTES = 1024 * 1024  # 1 MiB
MAX_SCAN_FILES = 5000
MAX_HELP_PROBE_BYTES = 512 * 1024  # 512 KiB
HELP_PROBE_TIMEOUT_SECONDS = 5.0
