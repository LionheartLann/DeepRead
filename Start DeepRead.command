#!/bin/sh
set -eu
cd "$(dirname "$0")"
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3,9))' 2>/dev/null; then
    echo "Please install Python 3.9+ from python.org. 请先安装 Python 3.9 以上版本。"
    exit 1
fi
echo "Paired readers use HTTP on port 8766. Use only on trusted Wi-Fi."
echo "配对设备使用 8766 端口明文连接，请仅在可信网络上启动。"
exec python3 -B -m server.app --open-browser --lan-reader-port 8766 "$@"
